# Science Agent Lab — AI4S Portfolio

![OpenScience](https://img.shields.io/badge/OpenScience-2.0.153-1B7A6F)
![GPU](https://img.shields.io/badge/GPU-MetaX%20C550-2C6E9B)
![Models](https://img.shields.io/badge/Models-RFD3%20%7C%20MPNN%20%7C%20Boltz--2-D49A2A)
![Python](https://img.shields.io/badge/Python-3.13-17324D)
![License](https://img.shields.io/badge/License-MIT-5D6B78)

**Six lessons · four runnable skills · 370 real model calls · end-to-end reproducible evidence**

Science Agent Lab is an end-to-end AI for Science portfolio: offline interactive protein-structure visualization, domain model-service orchestration, inference profiling and acceleration, research skill development, molecular-dynamics CUDA kernel optimization, and a PD-L1 binder design project (50 backbones × 4 sequences). The repository contains the real run artifacts—raw model responses, structure files, score tables, traces, Perfetto screenshots, OpenScience session event streams, and validation scripts. There are no placeholder data and no invented scores.

> **Scope.** All binding scores are computational predictions, not experimental measurements. See [Metric definitions](#5-metric-definitions) and [Limitations](#8-limitations-and-license) before reusing any number.

---

## 1. At a glance

| Metric | Value |
|---|---:|
| Lessons | 6 |
| Reusable skills | 4 |
| Real MIM model calls | 370 (70 in Lesson 02 + 300 in Lesson 06) |
| Candidates folded and scored | 200 (Lesson 06) + 50 (Lesson 02) |
| End-to-end Boltz-2 speed-up | 2.19× |
| Non-bonded force kernel speed-up | 10.39× |

---

## 2. Six modules

| # | Module | Core models / tools | Measured result | Evidence |
|:-:|:--|:--|:--|:--|
| `01` | **Structure download and offline visualization**<br>Structure → 3Dmol.js | RCSB PDB · 3Dmol.js 2.4.0 · OpenScience skill loader | 6 protein structures + 2 interface analyses; offline HTML with zero external links and zero page errors; rotate, chain toggle, and representation switching all pass | [lesson-01](lessons/lesson-01-structure-visualization/README.md) · [render](docs/assets/protein_5o45.png) |
| `02` | **Domain model microservice orchestration**<br>Model mesh · MIM API | RFDiffusion3 · ProteinMPNN · Boltz-2 · MIM | 10 backbones / 50 sequences / 50 scores; best `bb08_s4`: ipSAE **0.778**, ipTM 0.903, CA-RMSD 0.61 Å; 15/50 pass filters | [lesson-02](lessons/lesson-02-model-services/README.md) · [scores.csv](lessons/lesson-02-model-services/scores.csv) |
| `03` | **Inference profiling and acceleration**<br>Boltz-2 profiling | mcEquivariance · Triton · Perfetto | End-to-end 16,556.983 → 7,548.002 ms (**2.19×**); GPU kernel 15.63 → 6.83 s (2.29×); `triangle_attention` **3.73×** | [lesson-03](lessons/lesson-03-inference-optimization/README.md) · [Perfetto](docs/assets/perfetto_after.png) |
| `04` | **Research skill development**<br>Skill forge | OpenScience 2.0.153 · Boltz-2 MIM | Two skills: score-table ranking (50 rows) and top-candidate re-folding (`ipSAE`/`ipTM`/`pLDDT`/`CA-RMSD` recomputed for Top 3) | [lesson-04](lessons/lesson-04-ai4s-skills/README.md) |
| `05` | **Molecular-dynamics GPU kernel optimization**<br>CUDA kernel engineering | MetaX C550 · MACA 3.9.0.29 · mxcc | All three levels complete: v2 force **10.39×**; cell-list build 2.02×; AABB pruning tiles −52.9%, force kernel **1.94×**; all checks pass | [lesson-05](lessons/lesson-05-molecular-dynamics/README.md) |
| `06` | **Research project: PD-L1 binder design**<br>End-to-end research | RFDiffusion3 → ProteinMPNN → Boltz-2 | 50 backbones / 200 sequences / 200 predictions; **58/200 = 29.0%** pass filters; Top 1 `bb22_s2`: ipSAE **0.795**, ipTM 0.899, CA-RMSD 0.83 Å | [lesson-06](lessons/lesson-06-research-project/README.md) · [REPORT](lessons/lesson-06-research-project/REPORT.md) |

---

## 3. Four crafted skills

| Skill | Path | What it does |
|---|---|---|
| **protein-download-and-visualization** | `skills/protein-download-and-visualization/` | Takes a 4-character PDB ID, downloads and validates the structure, and generates a single-file offline interactive 3D page with 3Dmol.js 2.4.0 and all coordinates embedded. Supports rotation, zoom, chain toggles, Cartoon/Stick switching, and ligand-chain identification. |
| **pdb-interface-profiler** | `skills/pdb-interface-profiler/` | Given a complex PDB, receptor chain, and partner chain, quantifies the binding interface: contact residue pairs, interface residues, closest heavy-atom distance, polar contacts, and salt-bridge geometry. Outputs CSV/JSON/Markdown and an offline highlighted 3D HTML page. |
| **protein-design-results** | `skills/protein-design-results/` | Turns a raw score table into a reviewable ranking: column checks, numeric-anomaly isolation, and sorting by a chosen score column. Outputs full ranking, Top-N, summary, and anomaly tables. Never mutates the input table or fabricates missing values. Includes a synthetic bad-data test. |
| **top-candidate-recheck** | `skills/top-candidate-recheck/` | Independently re-checks top score-table candidates by re-folding with Boltz-2 MIM and recomputing ipTM / ipAE / pLDDT / ipSAE / CA-RMSD. Compares original and re-check rankings; raw responses are saved for audit. |

Each skill is an executable research unit containing `SKILL.md`, runnable scripts, templates/dependencies, validation references, and real run examples. All four were loaded and executed in OpenScience 2.0.153 through the `skill` tool.

---

## 4. Quick start

```bash
# 1) Load a skill in OpenScience (place skills under .openscience/skills/)
openscience skill list
openscience run -m moark/Atria-Dawn-Free --auto-approve --workspace project \
  "Load the protein-download-and-visualization skill, download 5O45, and generate the offline interactive HTML"

# 2) Run structure download and offline visualization directly
python skills/protein-download-and-visualization/scripts/download_pdb.py \
  --pdb-id 5O45 --out outputs/5O45.pdb
python skills/protein-download-and-visualization/scripts/build_viewer.py \
  --pdb outputs/5O45.pdb --out outputs/5O45_interactive.html

# 3) Run interface profiling
python skills/pdb-interface-profiler/scripts/profile_interface.py \
  --pdb outputs/5O45.pdb --receptor A --partner B --cutoff 4.5 --out-dir outputs/5O45_A_B

# 4) Re-check top candidates (requires MIM network access)
python skills/top-candidate-recheck/scripts/recheck_top.py \
  --scores lessons/lesson-04-ai4s-skills/inputs/lesson02_scores_50rows.csv --n 3 \
  --out-dir outputs/recheck_top3

# 5) Validate all deliverables
python tools/validate_deliverables.py
```

Tooling:

| Tool | Purpose |
|---|---|
| `tools/jsonl_to_md.py` | Convert OpenScience `.jsonl` event streams into readable Markdown transcripts with prompts, skill loads, Bash commands/output, and token statistics. |
| `tools/render_session_png.py` | Render session event streams into a “key event card” HTML for screenshot evidence. |
| `tools/html_to_png.py` | Full-page HTML → PNG screenshots using headless Chromium via Playwright. |
| `tools/validate_deliverables.py` | Automated acceptance for all six lessons: 87 assertions covering counts, fields, values, offline rendering, manifest hashes, and privacy scanning. |

---

## 5. Metric definitions

- **ipSAE:** calculated with the official DunbrackLab `ipsae.py` from the real PAE matrix returned by Boltz-2 (cutoff 10 Å / dist 15 Å).
- **ipTM / ipAE:** computed from the real PAE using Boltz-2 PAE formulas; the service response does not return them directly.
- **binder pLDDT:** mean local pLDDT from the CIF.
- **CA-RMSD:** Kabsch backbone superposition RMSD between the predicted binder and the design backbone.
- **scDockQ:** a simplified DockQ self-consistency implementation using backbone atoms, not the official all-atom DockQ.
- **Pass thresholds:** ipTM ≥ 0.5, binder pLDDT ≥ 80, ipAE ≤ 10.85 Å, CA-RMSD ≤ 3.5 Å.
- **Ranking:** ipSAE descending → scDockQ descending → ipTM descending → complex confidence descending → candidate_id ascending.
- All scores are **computational predictions**, not real binding activity; each candidate uses one diffusion sample.

---

## 6. Repository map

```text
muxi-test/
├── README.md                      # this page
├── docs/
│   ├── index.html                 # standalone dark web showcase (GitHub Pages ready)
│   └── assets/                    # banner.svg / pipeline.svg / real run screenshots
├── skills/                        # 4 reusable executable skills
│   ├── protein-download-and-visualization/
│   ├── pdb-interface-profiler/
│   ├── protein-design-results/
│   └── top-candidate-recheck/
├── tools/                         # transcript / render / screenshot / validation tools
└── lessons/
    ├── lesson-01-structure-visualization/   # 6 proteins + 2 interfaces + session evidence
    ├── lesson-02-model-services/            # 10 backbones / 50 sequences / 50 scores / MIM logs
    ├── lesson-03-inference-optimization/    # before/after profiles / trace / Perfetto screenshots
    ├── lesson-04-ai4s-skills/               # real runs of 2 skills
    ├── lesson-05-molecular-dynamics/        # CUDA source / patches / re-test logs
    └── lesson-06-research-project/          # 50 backbones / 200 sequences / 200 complexes / HTML
```

---

## 7. Reproducibility and integrity

- **Real calls:** Lesson 02 made 70 successful MIM calls and Lesson 06 made 300; each call is logged in `mim_calls.jsonl` with HTTP status and latency. Lesson 06 retried 3 timeouts and then succeeded; all 200 candidates have `status=ok`.
- **Real sessions:** every skill was loaded in OpenScience 2.0.153 via the `skill` tool; each lesson keeps its `.jsonl` event stream, readable transcript, and key-event screenshots.
- **Offline verification:** every interactive HTML page was verified with Chromium `offline=True`: `external_requests=0`, `page_errors=0`; rotation, chain toggles, and representation switching pass item by item.
- **Automated acceptance:** `tools/validate_deliverables.py` runs **87 assertions** across counts, fields, values, hashes, and privacy; all pass.
- **Privacy:** the repository contains no API keys, SSH passwords, accounts, or server addresses; only public course endpoints are retained.

---

## 8. Limitations and license

- All complex scores (ipSAE / ipTM / ipAE / scDockQ / CA-RMSD) are **computational predictions** from a single diffusion sample. They do not represent real affinity, selectivity, or in vivo efficacy and require independent wet-lab validation.
- `scDockQ` is a simplified backbone implementation; `ipTM` / `ipAE` are derived from real PAE returned by the service; the exact model minor version is not exposed in responses.
- PDB structure files and course materials remain the property of their original databases / course team. Original code in this repository (`skills/`, `tools/`) is released under the MIT License; see [`LICENSE`](LICENSE).
- Lesson 06 raw responses are larger than 100 MB. For lightweight browsing, use the CIF files, score tables, and `REPORT.md`; raw responses remain under the Lesson 06 research-project directory.

---

MIT License · Science Agent Lab · AI4S Portfolio · Built with OpenScience 2.0.153, MetaX C550, RFDiffusion3, ProteinMPNN, Boltz-2, and 3Dmol.js
