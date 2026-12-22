#!/usr/bin/env python3
"""Run Boltz-2 model inference on synthetic features, without CCD or checkpoints.

Examples (Boltz must be importable in the current Python environment):
  python boltz_e2e.py --no-cueq
  python boltz_e2e.py --cueq
  python boltz_e2e.py --cueq --profile

The measured region starts at model.forward and ends at coordinates/confidence.
Input construction, MSA search, templates, model initialization, validation,
serialization, and profiling overhead are excluded from benchmark timings.
"""

from __future__ import annotations

import argparse
import gzip
import importlib.metadata
import json
import os
import statistics
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

# Edit these defaults here, or override them with command-line arguments.
DEFAULT_SEQUENCE_LENGTH = 512
DEFAULT_MSA_DEPTH = 16
DEFAULT_RECYCLING_STEPS = 3
DEFAULT_SAMPLING_STEPS = 50
DEFAULT_WARMUP = 6
DEFAULT_RUNS = 10


def arguments():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--cueq",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Use local Triton triangle operations when available (default: on, automatic fallback)",
    )
    parser.add_argument(
        "--profile",
        action="store_true",
        help="Capture separate CPU/CUDA model inference traces",
    )
    parser.set_defaults(device="cuda", preset="full", seed=42)
    parser.add_argument(
        "--tokens",
        "--sequence-length",
        type=int,
        default=DEFAULT_SEQUENCE_LENGTH,
        help="Sequence length in residue tokens",
    )
    parser.add_argument(
        "--msa-depth",
        type=int,
        default=DEFAULT_MSA_DEPTH,
        help="Synthetic MSA rows; no MSA search or preprocessing",
    )
    parser.add_argument(
        "--atoms-per-token",
        type=int,
        default=5,
        help="Synthetic protein atoms per residue, 3..23",
    )
    parser.add_argument(
        "--sampling-steps",
        type=int,
        default=DEFAULT_SAMPLING_STEPS,
        help="Diffusion steps, at least 2 (default: 50)",
    )
    parser.add_argument(
        "--recycling-steps",
        type=int,
        default=DEFAULT_RECYCLING_STEPS,
        help="Additional trunk recycles; 3 runs the trunk four times (default: 3)",
    )
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument(
        "--warmup",
        type=int,
        default=DEFAULT_WARMUP,
        help="Minimum warmup forwards; adaptive warmup continues until stable (0 disables)",
    )
    parser.add_argument("--warmup-max", type=int, default=30)
    parser.add_argument(
        "--warmup-rtol",
        type=float,
        default=0.05,
        help="Relative tolerance between recent warmup windows (default: 0.05)",
    )
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    parser.add_argument("--profile-runs", type=int, default=1)
    parser.add_argument("--profile-shapes", action="store_true")
    parser.add_argument("--profile-memory", action="store_true")
    parser.add_argument("--profile-stack", action="store_true")
    parser.add_argument("--dtype", choices=("bf16", "fp32"), default="bf16")
    parser.add_argument(
        "--output", type=Path, help="New output directory (must not already exist)"
    )
    args = parser.parse_args()
    for name in ("tokens", "msa_depth", "samples", "runs", "profile_runs"):
        if getattr(args, name) < 1:
            parser.error(f"--{name.replace('_', '-')} must be positive")
    if args.tokens < 2:
        parser.error("--tokens must be at least 2 for pair confidence metrics")
    if not 3 <= args.atoms_per_token <= 23:
        parser.error("--atoms-per-token must be in 3..23")
    if args.sampling_steps < 2:
        parser.error(
            "--sampling-steps must be at least 2 (Boltz's diffusion schedule divides by steps - 1)"
        )
    if args.recycling_steps < 0 or args.warmup < 0:
        parser.error("--recycling-steps and --warmup must be nonnegative")
    if args.warmup_max < max(args.warmup, 6) or not 0 < args.warmup_rtol < 1:
        parser.error(
            "--warmup-max must be at least max(warmup, 6); --warmup-rtol must be in (0, 1)"
        )
    return args


def model_config(args, const):
    """Explicit inference architecture; no hyperparameters are read from weights."""
    pairformer = dict(num_blocks=64, num_heads=16, dropout=0.0, v2=True)
    return dict(
        atom_s=128,
        atom_z=16,
        token_s=384,
        token_z=128,
        num_bins=64,
        atom_feature_dim=3 + 1 + const.num_elements + 4 * 64,
        atoms_per_window_queries=32,
        atoms_per_window_keys=128,
        training_args={},
        validation_args={},
        diffusion_loss_args={},
        validate_structure=False,
        structure_prediction_training=False,
        confidence_prediction=True,
        affinity_prediction=False,
        alpha_pae=1.0,
        use_templates=False,
        ema=False,
        use_kernels=args.cueq,
        embedder_args=dict(atom_encoder_depth=3, atom_encoder_heads=4),
        msa_args=dict(
            msa_s=64,
            msa_blocks=4,
            msa_dropout=0.0,
            z_dropout=0.0,
            use_paired_feature=True,
        ),
        pairformer_args=pairformer,
        score_model_args=dict(
            sigma_data=16,
            dim_fourier=256,
            atom_encoder_depth=3,
            atom_encoder_heads=4,
            token_transformer_depth=24,
            token_transformer_heads=8,
            atom_decoder_depth=3,
            atom_decoder_heads=4,
            conditioning_transition_layers=2,
            activation_checkpointing=False,
        ),
        diffusion_process_args=dict(
            gamma_0=0.8,
            gamma_min=1.0,
            noise_scale=1.003,
            rho=7,
            step_scale=1.5,
            sigma_min=0.0001,
            sigma_max=160.0,
            sigma_data=16.0,
            P_mean=-1.2,
            P_std=1.5,
            coordinate_augmentation=True,
            alignment_reverse_diff=True,
            synchronize_sigmas=True,
        ),
        confidence_model_args=dict(
            pairformer_args=dict(num_blocks=8, num_heads=16, dropout=0.0),
            num_dist_bins=64,
            add_s_to_z_prod=True,
            add_s_input_to_s=True,
            add_z_input_to_z=True,
            confidence_args=dict(num_plddt_bins=50, num_pde_bins=64, num_pae_bins=64),
        ),
        # Synthetic input has no restraints. No guidance, chemistry, or gradients.
        steering_args=dict(
            fk_steering=False,
            physical_guidance_update=False,
            contact_guidance_update=False,
        ),
    )


def synthetic_features(args, torch, const):
    """Construct consistent masks/indices, with atom padding to a 32-atom window."""
    import torch.nn.functional as F

    n, m, k = args.tokens, args.msa_depth, args.atoms_per_token
    real_atoms = n * k
    atoms = (real_atoms + 31) // 32 * 32
    generator = torch.Generator().manual_seed(args.seed)
    residue = torch.randint(2, 22, (1, n), generator=generator)
    res_type = F.one_hot(residue, const.num_tokens).float()
    msa = torch.randint(2, 22, (1, m, n), generator=generator)
    msa[:, 0] = residue
    atom_ids = torch.arange(atoms)
    token_ids = (atom_ids // k).clamp(max=n - 1)
    atom_mask = (atom_ids < real_atoms)[None].float()
    atom_to_token = F.one_hot(token_ids, n)[None].float() * atom_mask[..., None]
    representative = torch.arange(n) * k + 1
    token_to_rep_atom = F.one_hot(representative, atoms)[None].float()
    frames = torch.arange(n)[:, None] * k + torch.arange(3)[None]
    contact = torch.zeros(1, n, n, len(const.contact_conditioning_info))
    contact[..., const.contact_conditioning_info["UNSPECIFIED"]] = 1
    bonds = torch.zeros(1, n, n, 1)
    adjacent = torch.arange(n - 1)
    bonds[0, adjacent, adjacent + 1, 0] = 1
    bonds[0, adjacent + 1, adjacent, 0] = 1
    local_pos = torch.randn(1, atoms, 3, generator=generator) * atom_mask[..., None]
    features = dict(
        token_index=torch.arange(n)[None],
        residue_index=torch.arange(n)[None],
        asym_id=torch.zeros(1, n, dtype=torch.long),
        entity_id=torch.zeros(1, n, dtype=torch.long),
        sym_id=torch.zeros(1, n, dtype=torch.long),
        mol_type=torch.zeros(1, n, dtype=torch.long),
        cyclic_period=torch.zeros(1, n),
        modified=torch.zeros(1, n, dtype=torch.long),
        res_type=res_type,
        token_pad_mask=torch.ones(1, n),
        token_bonds=bonds,
        contact_conditioning=contact,
        contact_threshold=torch.zeros(1, n, n),
        msa=msa,
        msa_mask=torch.ones(1, m, n),
        msa_paired=torch.ones(1, m, n),
        has_deletion=torch.zeros(1, m, n),
        deletion_value=torch.zeros(1, m, n),
        profile=F.one_hot(msa, const.num_tokens).float().mean(dim=1),
        deletion_mean=torch.zeros(1, n),
        ref_pos=local_pos,
        ref_charge=torch.zeros(1, atoms),
        ref_element=F.one_hot(torch.full((1, atoms), 6), const.num_elements).float()
        * atom_mask[..., None],
        ref_atom_name_chars=F.one_hot(
            torch.randint(0, 64, (1, atoms, 4), generator=generator), 64
        ).float()
        * atom_mask[..., None, None],
        ref_space_uid=token_ids[None],
        atom_pad_mask=atom_mask,
        atom_resolved_mask=atom_mask.clone(),
        atom_to_token=atom_to_token,
        token_to_rep_atom=token_to_rep_atom,
        frames_idx=frames[None],
        coords=local_pos[:, None],
    )
    assert torch.equal(atom_to_token.sum(-1), atom_mask)
    assert (token_to_rep_atom.sum(-1) == 1).all()
    assert frames.max() < real_atoms
    return (
        {name: value.to(args.device) for name, value in features.items()},
        real_atoms,
        atoms,
    )


@contextmanager
def stage_ranges(model, torch):
    """Annotate the inference stages as a nested hierarchy for the trace.

    Four top-level stages run one after another and are not single modules, so
    they are opened as phases: trunk (input embedding, every recycle, the
    distogram), diffusion (conditioning and the whole sample call, which
    bypasses forward hooks), confidence, and affinity. Each phase closes when
    the next one opens.

    Inside them the big sub-modules are matched by class, not by attribute, so
    every instance is caught -- the confidence head has its own pairformer, and
    atom attention appears in both the input embedder and the diffusion score
    model.

    The optimized triangle kernels are wrapped at the cuequivariance_ops_torch
    entry points, which is where our code actually begins; cuequivariance_torch
    imports them inside its wrapper, so patching the module attribute catches
    every call.
    """
    from boltz.model.layers.triangular_attention.attention import TriangleAttention
    from boltz.model.layers.triangular_mult import (
        TriangleMultiplicationIncoming,
        TriangleMultiplicationOutgoing,
    )

    handles, opened = [], []
    phase = None

    def finish_phase(_module=None, _inputs=None, _output=None):
        nonlocal phase
        if phase is not None:
            phase.__exit__(None, None, None)
            phase = None

    def start_phase(name):
        def hook(_module, _inputs):
            nonlocal phase
            finish_phase()
            phase = torch.profiler.record_function(f"boltz2.{name}")
            phase.__enter__()

        return hook

    def enter(name):
        def hook(_module, _inputs):
            region = torch.profiler.record_function(f"boltz2.{name}")
            region.__enter__()
            opened.append(region)

        return hook

    def leave(_module, _inputs, _output):
        opened.pop().__exit__(None, None, None)

    # Sub-module classes, matched against every module in the tree. The first
    # matching entry wins, so more specific classes come first.
    def module_classes():
        import importlib

        groups = {
            "atom_attention": [
                ("boltz.model.modules.encoders", "AtomAttentionEncoder"),
                ("boltz.model.modules.encoders", "AtomAttentionDecoder"),
                ("boltz.model.modules.encodersv2", "AtomAttentionEncoder"),
                ("boltz.model.modules.encodersv2", "AtomAttentionDecoder"),
            ],
            "template": [
                ("boltz.model.modules.trunkv2", "TemplateModule"),
                ("boltz.model.modules.trunkv2", "TemplateV2Module"),
                ("boltz.model.modules.trunk", "TemplateModule"),
                ("boltz.model.modules.trunk", "TemplateV2Module"),
            ],
            "msa": [
                ("boltz.model.modules.trunk", "MSAModule"),
                ("boltz.model.modules.trunkv2", "MSAModule"),
            ],
            "pairformer": [
                ("boltz.model.layers.pairformer", "PairformerModule"),
                ("boltz.model.layers.pairformer", "PairformerNoSeqModule"),
                ("boltz.model.modules.trunk", "PairformerModule"),
                ("boltz.model.modules.trunkv2", "PairformerModule"),
            ],
        }
        resolved = []
        for label, entries in groups.items():
            classes = []
            for module_name, class_name in entries:
                try:
                    classes.append(
                        getattr(importlib.import_module(module_name), class_name)
                    )
                except (ImportError, AttributeError):
                    continue
            if classes:
                resolved.append((label, tuple(classes)))
        return resolved

    labelled = module_classes()

    structure = model.structure_module
    original_sample = structure.sample
    had_sample_override = "sample" in structure.__dict__

    @wraps(original_sample)
    def sample(*args, **kwargs):
        with torch.profiler.record_function("boltz2.diffusion_sample"):
            return original_sample(*args, **kwargs)

    # Wrap our own kernels so they appear as their own region inside the
    # Boltz layer that calls them.
    # Only present when mcEquivariance is installed. Without it Boltz runs its
    # native PyTorch path, which has no kernels of ours to annotate, so the
    # rest of the hierarchy is still produced.
    try:
        import cuequivariance_ops_torch as mceq
    except ImportError:
        mceq = None

    original_ops = (
        {
            name: getattr(mceq, name)
            for name in ("triangle_attention", "triangle_multiplicative_update")
            if hasattr(mceq, name)
        }
        if mceq is not None
        else {}
    )

    def wrap_op(name, function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            with torch.profiler.record_function(f"boltz2.kernel.{name}"):
                return function(*args, **kwargs)

        return wrapper

    try:
        handles.append(model.register_forward_pre_hook(start_phase("trunk")))
        handles.append(model.register_forward_hook(finish_phase, always_call=True))
        handles.append(
            model.diffusion_conditioning.register_forward_pre_hook(
                start_phase("diffusion")
            )
        )
        for name, attribute in (
            ("confidence", "confidence_module"),
            ("affinity", "affinity_module"),
            ("affinity", "affinity_module1"),
            ("affinity", "affinity_module2"),
        ):
            if (module := getattr(model, attribute, None)) is not None:
                handles.append(module.register_forward_pre_hook(start_phase(name)))
        structure.sample = sample
        for name, function in original_ops.items():
            setattr(mceq, name, wrap_op(name, function))

        annotated = []
        for module in model.modules():
            if isinstance(module, TriangleAttention):
                annotated.append(("triangle_attention", module))
            elif isinstance(
                module, (TriangleMultiplicationIncoming, TriangleMultiplicationOutgoing)
            ):
                annotated.append(("triangle_multiplication", module))
            else:
                for label, classes in labelled:
                    if isinstance(module, classes):
                        annotated.append((label, module))
                        break
        for name, module in annotated:
            handles.append(module.register_forward_pre_hook(enter(name)))
            handles.append(module.register_forward_hook(leave, always_call=True))
        yield
    finally:
        for handle in handles:
            handle.remove()
        while opened:
            opened.pop().__exit__(None, None, None)
        finish_phase()
        for name, function in original_ops.items():
            setattr(mceq, name, function)
        if had_sample_override:
            structure.sample = original_sample
        else:
            del structure.sample


def validate_outputs(out, args, atoms, torch):
    expected = {
        "sample_atom_coords": (args.samples, atoms, 3),
        "plddt": (args.samples, args.tokens),
        "pde": (args.samples, args.tokens, args.tokens),
        "pae": (args.samples, args.tokens, args.tokens),
    }
    for name, shape in expected.items():
        if name not in out or tuple(out[name].shape) != shape:
            raise RuntimeError(
                f"Unexpected {name} output: expected {shape}, got {getattr(out.get(name), 'shape', None)}"
            )

    def check(value, path):
        if isinstance(value, torch.Tensor) and value.is_floating_point():
            if not torch.isfinite(value).all().item():
                raise RuntimeError(f"Non-finite model output: {path}")
        elif isinstance(value, dict):
            for key, child in value.items():
                check(child, f"{path}.{key}")

    check(out, "output")
    for name in ("ptm", "iptm", "complex_plddt"):
        if name not in out:
            raise RuntimeError(f"Missing confidence output {name}")
    return {
        key: list(value.shape)
        for key, value in out.items()
        if isinstance(value, torch.Tensor)
    }


def _modules_from_trace(trace_path):
    """Per-annotation CUDA time, read back out of the exported trace.

    Each CUDA kernel carries the correlation id of the runtime launch that
    issued it. Matching that launch to the innermost ``boltz2.*`` range open on
    the same thread gives exclusive time per annotation; inclusive time adds
    the ranges nested inside it. This is what the trace viewer shows, and it
    does not suffer the mis-attribution that ``key_averages`` applies to nested
    ``record_function`` ranges.

    Returns the rows sorted by inclusive time, and the attributed total.
    """
    with gzip.open(trace_path, "rt", encoding="utf-8") as stream:
        events = json.load(stream)["traceEvents"]

    spans = [event for event in events if event.get("ph") == "X"]
    kernel_us = {}
    launches = {}
    annotations = []
    for event in spans:
        category = event.get("cat")
        correlation = event.get("args", {}).get("correlation")
        if category == "kernel":
            if correlation is not None:
                kernel_us[correlation] = kernel_us.get(correlation, 0.0) + event["dur"]
        elif category == "cuda_runtime":
            if correlation is not None:
                launches[correlation] = event
        # The trace carries each annotation twice: the CPU range and its
        # GPU-side projection. Only the CPU range launches kernels.
        if category == "user_annotation" and str(event.get("name", "")).startswith(
            "boltz2."
        ):
            annotations.append(event)
    if not annotations:
        return [], 0.0

    # Ranges nest only within a thread; sorting by start with longer spans
    # first makes a simple stack walk give the innermost container.
    by_thread = {}
    for event in annotations:
        by_thread.setdefault(event.get("tid"), []).append(event)
    for thread_events in by_thread.values():
        thread_events.sort(key=lambda event: (event["ts"], -event["dur"]))

    exclusive = {}
    calls = {}
    for event in annotations:
        calls[event["name"]] = calls.get(event["name"], 0) + 1

    def containing(thread_events, timestamp):
        """Every range open at this timestamp, innermost last."""
        return sorted(
            (
                event
                for event in thread_events
                if event["ts"] <= timestamp < event["ts"] + event["dur"]
            ),
            key=lambda event: -event["dur"],
        )

    inclusive = {}
    attributed = 0.0
    for correlation, duration in kernel_us.items():
        launch = launches.get(correlation)
        if launch is None:
            continue
        thread_events = by_thread.get(launch.get("tid"))
        if not thread_events:
            continue
        stack = containing(thread_events, launch["ts"])
        if not stack:
            continue
        # Inclusive: every enclosing range. Exclusive: the innermost one only.
        for event in stack:
            inclusive[event["name"]] = inclusive.get(event["name"], 0.0) + duration
        owner = stack[-1]["name"]
        exclusive[owner] = exclusive.get(owner, 0.0) + duration
        attributed += duration

    rows = [
        dict(
            name=name.removeprefix("boltz2."),
            calls=calls[name],
            inclusive_cuda_us=inclusive.get(name, 0.0),
            exclusive_cuda_us=exclusive.get(name, 0.0),
        )
        for name in calls
    ]
    rows.sort(key=lambda row: (-row["inclusive_cuda_us"], row["name"]))
    return rows, attributed


def export_profile(profiler, output_dir, index, device, torch):
    """Keep CPU attribution and kernel timing; discard overlapping GPU annotations.

    Rebuild CPU kernel attachments from launch correlation IDs. This handles
    direct Triton launches and avoids duplicate attribution to CUPTI overhead
    events that reuse operator IDs. Keep the raw trace untouched.
    """
    from torch.autograd import DeviceType
    from torch.autograd.profiler_util import EventList

    trace = output_dir / f"trace-{index:02d}.json.gz"
    profiler.export_chrome_trace(str(trace))
    events = profiler.events()
    if device.type == "cuda":
        with gzip.open(trace, "rt", encoding="utf-8") as stream:
            trace_events = json.load(stream)["traceEvents"]
        kernel_names = {
            event["name"] for event in trace_events if event.get("cat") == "kernel"
        }
        # Older PyTorch FunctionEvents do not expose linked_correlation_id.
        external_ids = {
            event.get("args", {}).get("correlation"): event.get("args", {}).get(
                "External id"
            )
            for event in trace_events
            if event.get("cat") == "kernel"
        }
        del trace_events
        kernels = [
            event
            for event in events
            if event.device_type == DeviceType.CUDA
            and not event.is_user_annotation
            and event.name in kernel_names
        ]
        if not kernels:
            raise RuntimeError(
                "Profiler captured no CUDA kernels; check CUPTI and profiler permissions"
            )
    else:
        kernels, kernel_names = [], set()
    cpu_events = [event for event in events if event.device_type == DeviceType.CPU]
    launchers = {}
    runtime_launchers = {}
    for event in cpu_events:
        event.kernels.clear()
        activity = getattr(event, "activity_type", None)
        if activity in ("cuda_runtime", "cuda_driver") or (
            activity is None and event.name.startswith(("cuda", "cuLaunch"))
        ):
            runtime_launchers[event.id] = event
        if (
            event.is_async
            or getattr(event, "is_python_function", False)
            or activity not in (None, "cpu_op", "user_annotation")
        ):
            continue
        previous = launchers.get(event.id)
        if previous is None or event.cpu_time_total < previous.cpu_time_total:
            launchers[event.id] = event
    unattributed = []
    for kernel in kernels:
        correlation = getattr(
            kernel, "linked_correlation_id", None
        ) or external_ids.get(kernel.id)
        # Driver/runtime and device events share the launch correlation ID.
        # Triton launches often have no external PyTorch operator ID at all.
        launcher = runtime_launchers.get(kernel.id) or launchers.get(correlation)
        if launcher is None:
            unattributed.append(kernel)
        else:
            launcher.append_kernel(
                kernel.name, kernel.device_index, kernel.device_time_total
            )
    # CPU rows provide a nonzero CPU denominator. Real GPU rows provide the
    # kernel-time denominator; CPU attribution is not counted a second time.
    averages = EventList(
        [
            event
            for event in events.key_averages()
            if event.device_type == DeviceType.CPU
            or (
                event.device_type == DeviceType.CUDA
                and not event.is_user_annotation
                and event.key in kernel_names
            )
        ],
        use_device="cuda" if kernels else None,
        profile_memory=profiler.profile_memory,
    )
    table = averages.table(
        sort_by="self_cuda_time_total" if kernels else "self_cpu_time_total",
        max_src_column_width=10000,
        max_name_column_width=100000,
        row_limit=-1,
    )
    kernel_totals = {}
    for kernel in kernels:
        totals = kernel_totals.setdefault(kernel.name, [0, 0.0])
        totals[0] += 1
        totals[1] += kernel.device_time_total
    total_kernel_us = sum(totals[1] for totals in kernel_totals.values())
    # Attribute kernels through the exported trace rather than through
    # key_averages(). For nested record_function ranges the profiler's
    # device_time_total is unreliable -- a child range can report a small
    # fraction of the kernels launched inside it -- so the module table is
    # rebuilt from the trace, where each kernel is matched to the innermost
    # annotation containing its launch via the CUPTI correlation id.
    module_rows, module_total_us = _modules_from_trace(trace)
    for row in module_rows:
        row["inclusive_share"] = (
            row["inclusive_cuda_us"] / total_kernel_us if total_kernel_us else 0.0
        )
        row["exclusive_share"] = (
            row["exclusive_cuda_us"] / total_kernel_us if total_kernel_us else 0.0
        )
    module_lines = [
        "Module CUDA share (inclusive ranges overlap; denominator is real kernel time):"
    ]
    for row in module_rows:
        module_lines.append(
            f"  boltz2.{row['name']}: calls={row['calls']}, CUDA={row['inclusive_cuda_us']:.3f} us, "
            f"share={row['inclusive_share']:.2%}, exclusive={row['exclusive_share']:.2%}"
        )
    if not module_rows:
        module_lines.append("  no module annotations captured")

    triangle_lines = [
        "Executed Triton triangle kernels (CUDA execution, not CPU attribution):"
    ]
    for name, (count, duration) in sorted(
        kernel_totals.items(), key=lambda item: -item[1][1]
    ):
        if name.startswith(("_triangle_", "_tmu_")):
            triangle_lines.append(
                f"  {name}: calls={count}, CUDA={duration:.3f} us, "
                f"share={duration / total_kernel_us:.2%}"
            )
    if len(triangle_lines) == 1:
        triangle_lines.append("  none captured (mcEquivariance kernels did not run)")
    table_path = output_dir / f"profile-{index:02d}.txt"
    table_path.write_text(
        "CPU operators/stages and CUDA kernels, aggregated by name.\n"
        "CPU rows attribute kernel time to its launch operation; CUDA rows measure execution.\n"
        "Do not add CPU-attributed CUDA time to CUDA kernel rows. GPU range annotations excluded.\n"
        "CPU totals include children; Self CPU excludes children. CUDA totals sum kernel durations,\n"
        "not wall time or GPU utilization. Module nesting is in the trace JSON.\n\n"
        + "\n".join(module_lines)
        + "\n\n"
        + "\n".join(triangle_lines)
        + "\n\n"
        + table
        + "\n",
        encoding="utf-8",
    )

    print(f"Saved profiler table: {table_path}; trace: {trace}", flush=True)
    return [trace.name, table_path.name]


def main():
    args = arguments()
    # Set before cuEquivariance imports. Respect deliberate user overrides.
    os.environ.setdefault("CUEQ_DEFAULT_CONFIG", "1")
    os.environ.setdefault("CUEQ_DISABLE_AOT_TUNING", "1")
    import torch

    try:
        import boltz
        from boltz.data import const
        from boltz.model.models.boltz2 import Boltz2
    except ImportError as error:
        raise SystemExit(
            f"Cannot import Boltz-2 from the current Python environment: {error}"
        ) from error

    device = torch.device("cuda")
    if not torch.cuda.is_available():
        raise SystemExit("CUDA is unavailable in this Python environment")
    torch.cuda.set_device(0)
    if args.dtype == "bf16" and not torch.cuda.is_bf16_supported():
        raise SystemExit("This CUDA device does not support bf16; use --dtype fp32")
    requested_cueq, fallback_reason, ops_source = args.cueq, None, None
    if args.cueq and torch.cuda.get_device_capability(device)[0] < 8:
        args.cueq = False
        fallback_reason = (
            "Triton triangle operations require an Ampere-or-newer CUDA GPU"
        )
    if args.cueq:
        try:
            import cuequivariance_ops_torch
            from cuequivariance_torch.primitives.triangle import (
                triangle_attention,
                triangle_multiplicative_update,
            )
        except ImportError as error:
            args.cueq = False
            fallback_reason = f"cuEquivariance imports unavailable: {error}"
        else:
            if (
                getattr(cuequivariance_ops_torch, "__distribution__", None)
                != "mcEquivariance"
                or getattr(cuequivariance_ops_torch, "__backend__", None) != "triton"
            ):
                args.cueq = False
                fallback_reason = (
                    "the local Triton-only mcEquivariance package is not installed"
                )
            else:
                ops_source = str(Path(cuequivariance_ops_torch.__file__).resolve())
                print(
                    f"cuEquivariance ops: {ops_source} (mcEquivariance, Triton only)",
                    flush=True,
                )
            del triangle_attention, triangle_multiplicative_update
    if fallback_reason:
        print(
            f"cuEquivariance unavailable: {fallback_reason}; falling back to native PyTorch",
            flush=True,
        )

    mode = "cueq" if args.cueq else "torch"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output_dir = (
        (
            args.output
            or Path(__file__).resolve().parent
            / "outputs"
            / f"{args.preset}-{mode}-{stamp}"
        )
        .expanduser()
        .resolve()
    )
    output_dir.mkdir(parents=True, exist_ok=False)
    torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    # Match Boltz inference: fp32 parameters, bf16 autocast outside diffusion.
    torch.set_float32_matmul_precision("highest")
    config = model_config(args, const)
    print(
        f"Initializing {args.preset} Boltz-2, cuEquivariance={args.cueq}, device={device}, dtype={args.dtype}",
        flush=True,
    )
    model = Boltz2(**config).eval().requires_grad_(False).to(device)
    features, real_atoms, padded_atoms = synthetic_features(args, torch, const)
    forward_args = dict(
        recycling_steps=args.recycling_steps,
        num_sampling_steps=args.sampling_steps,
        diffusion_samples=args.samples,
        max_parallel_samples=args.samples,
        run_confidence_sequentially=True,
    )

    def synchronize():
        torch.cuda.synchronize(device)

    def infer():
        with (
            torch.inference_mode(),
            torch.autocast(
                device.type, dtype=torch.bfloat16, enabled=args.dtype == "bf16"
            ),
        ):
            return model(features, **forward_args)

    print(
        f"Features ready: tokens={args.tokens}, MSA rows={args.msa_depth}, atoms={real_atoms}/{padded_atoms}; output={output_dir}",
        flush=True,
    )
    warmup_durations, warmup_stable = [], False
    if args.warmup:
        for index in range(args.warmup_max):
            synchronize()
            start = time.perf_counter()
            result = infer()
            synchronize()
            elapsed = (time.perf_counter() - start) * 1000
            warmup_durations.append(elapsed)
            del result
            print(f"Warmup {index + 1}: {elapsed:.3f} ms", flush=True)
            if len(warmup_durations) >= max(args.warmup, 6):
                previous = statistics.median(warmup_durations[-6:-3])
                recent = statistics.median(warmup_durations[-3:])
                drift = abs(recent - previous) / max(previous, 1e-9)
                spread = (
                    max(warmup_durations[-3:]) - min(warmup_durations[-3:])
                ) / max(recent, 1e-9)
                if drift <= args.warmup_rtol and spread <= 2 * args.warmup_rtol:
                    warmup_stable = True
                    print(
                        f"Warmup stable: median drift={drift:.2%}, recent spread={spread:.2%}",
                        flush=True,
                    )
                    break
        if not warmup_stable:
            print(
                "Warmup reached its limit without stabilizing; inspect warmup_ms before comparing performance",
                flush=True,
            )
    # Adaptive warmup may take a different number of calls in each mode.
    # Reset sampling RNGs so timed forwards still consume the same noise.
    torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    durations = []
    peak_allocated = peak_reserved = None
    for index in range(args.runs):
        synchronize()
        torch.cuda.reset_peak_memory_stats(device)
        start = time.perf_counter()
        result = infer()
        synchronize()
        elapsed = (time.perf_counter() - start) * 1000
        durations.append(elapsed)
        peak_allocated = max(
            peak_allocated or 0, torch.cuda.max_memory_allocated(device)
        )
        peak_reserved = max(peak_reserved or 0, torch.cuda.max_memory_reserved(device))
        shapes = validate_outputs(result, args, padded_atoms, torch)
        print(
            f"Run {index + 1}/{args.runs}: {elapsed:.3f} ms; coordinates and confidence finite",
            flush=True,
        )
        del result

    if args.profile:
        activities = [
            torch.profiler.ProfilerActivity.CPU,
            torch.profiler.ProfilerActivity.CUDA,
        ]
        for index in range(args.profile_runs):
            print(
                f"Profiling model E2E {index + 1}/{args.profile_runs} (separate from timings)",
                flush=True,
            )
            synchronize()
            with (
                stage_ranges(model, torch),
                torch.profiler.profile(
                    activities=activities,
                    record_shapes=args.profile_shapes,
                    profile_memory=args.profile_memory,
                    with_stack=args.profile_stack,
                ) as profiler,
            ):
                with torch.profiler.record_function("boltz2.e2e"):
                    result = infer()
                    synchronize()
            validate_outputs(result, args, padded_atoms, torch)
            del result
            export_profile(profiler, output_dir, index + 1, device, torch)

    print(
        f"Mean model E2E: {statistics.mean(durations):.3f} ms; median: {statistics.median(durations):.3f} ms",
        flush=True,
    )
    if peak_allocated is not None:
        print(
            f"Peak allocated: {peak_allocated / 2**30:.3f} GiB; reserved: {peak_reserved / 2**30:.3f} GiB",
            flush=True,
        )
    print(f"Saved results: {output_dir}", flush=True)


if __name__ == "__main__":
    main()
