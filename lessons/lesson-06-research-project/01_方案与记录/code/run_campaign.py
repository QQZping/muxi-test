#!/usr/bin/env python3
"""Protein binder design campaign driver using hosted MIM services.

Phases: rfd (backbones) -> mpnn (sequences) -> boltz (cofold + scoring).
Resumable: completed artifacts are skipped. All calls logged to logs/calls.jsonl.
"""
import argparse, gzip, json, os, sys, time, traceback, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scoring

BASE = os.environ.get("MIM_BASE_URL", "https://open-ecosystem-gpu.metax-tech.com/ai4s/v1").rstrip("/")
EP = {
    "rfdiffusion": BASE + "/biology/ipd/rfdiffusion/generate",
    "proteinmpnn": BASE + "/biology/ipd/proteinmpnn/predict",
    "boltz2": BASE + "/biology/mit/boltz2/predict",
}

def now():
    return datetime.now(timezone.utc).isoformat()

def post_json(url, payload, timeout=1800, retries=4, log_path=None, tag=None):
    last = None
    for attempt in range(1, retries + 1):
        t0 = time.time()
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "Connection": "close"})
        rec = {"ts": now(), "tag": tag, "url": url, "attempt": attempt}
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode("utf-8")
                data = json.loads(body)
            rec.update({"status": r.status, "elapsed_s": round(time.time() - t0, 3)})
            if isinstance(data, dict) and isinstance(data.get("metrics"), dict):
                rec["server_metrics"] = data["metrics"]
            if log_path:
                with open(log_path, "a") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            return data, rec
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", "replace")[:800]
            rec.update({"status": e.code, "elapsed_s": round(time.time() - t0, 3), "error": err})
            last = RuntimeError(f"HTTP {e.code}: {err}")
        except Exception as e:
            rec.update({"status": "error", "elapsed_s": round(time.time() - t0, 3), "error": repr(e)})
            last = e
        if log_path:
            with open(log_path, "a") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        time.sleep(min(2 ** attempt, 20))
    raise last

def read_seqs_fasta(path):
    seqs = {}
    cur = None
    for line in Path(path).read_text().splitlines():
        if line.startswith(">"):
            cur = line[1:].split()[0]; seqs[cur] = []
        elif line.strip():
            seqs[cur].append(line.strip())
    return {k: "".join(v) for k, v in seqs.items()}

def phase_rfd(cfg, run_dir):
    log = run_dir / "logs" / "calls.jsonl"
    outdir = run_dir / cfg["dirs"]["backbones"]; rawdir = run_dir / "backbones_raw"
    outdir.mkdir(parents=True, exist_ok=True); rawdir.mkdir(parents=True, exist_ok=True)
    target_pdb = Path(cfg["target_pdb"]).read_text()
    idx_list = [i for i in range(1, cfg["n_backbones"] + 1) if not (outdir / f"bb{i:02d}.pdb").exists()]
    print(f"[rfd] to generate: {len(idx_list)}/{cfg['n_backbones']}", flush=True)
    def one(i):
        payload = {
            "input_pdb": target_pdb,
            "contigs": cfg["contigs"],
            "hotspot_res": cfg["hotspot_res"],
            "diffusion_steps": cfg["diffusion_steps"],
            "random_seed": cfg["seed_base"] + i,
        }
        data, rec = post_json(EP["rfdiffusion"], payload, timeout=1800, log_path=log, tag=f"rfd_bb{i:02d}")
        pdb = data.get("output_pdb", "")
        if not pdb.startswith("ATOM"):
            raise RuntimeError(f"bad output_pdb for bb{i:02d}")
        (outdir / f"bb{i:02d}.pdb").write_text(pdb)
        meta = {"backbone_id": f"bb{i:02d}", "seed": payload["random_seed"], "elapsed_ms": data.get("elapsed_ms"),
                "call_elapsed_s": rec["elapsed_s"], "ts": now(),
                "contigs": cfg["contigs"], "hotspot_res": cfg["hotspot_res"], "diffusion_steps": cfg["diffusion_steps"]}
        (rawdir / f"bb{i:02d}.json").write_text(json.dumps(meta, indent=2))
        return i, data.get("elapsed_ms"), rec["elapsed_s"]
    with ThreadPoolExecutor(max_workers=cfg.get("rfd_workers", 2)) as ex:
        futs = [ex.submit(one, i) for i in idx_list]
        for f in as_completed(futs):
            i, ms, s = f.result(); print(f"[rfd] bb{i:02d} done server={ms}ms wall={s}s", flush=True)

def parse_mfasta(mfasta):
    seqs = []; cur = None
    for line in mfasta.splitlines():
        if line.startswith(">"):
            if cur: seqs.append(cur)
            cur = {"header": line[1:].strip(), "seq": []}
        elif line.strip() and cur is not None:
            cur["seq"].append(line.strip())
    if cur: seqs.append(cur)
    return [(s["header"], "".join(s["seq"])) for s in seqs]

def phase_mpnn(cfg, run_dir):
    log = run_dir / "logs" / "calls.jsonl"
    bdir = run_dir / cfg["dirs"]["backbones"]
    outdir = run_dir / cfg["dirs"]["sequences"]; rawdir = run_dir / "mpnn_raw"
    outdir.mkdir(parents=True, exist_ok=True); rawdir.mkdir(parents=True, exist_ok=True)
    idx_list = [i for i in range(1, cfg["n_backbones"] + 1) if not (rawdir / f"bb{i:02d}.json").exists()]
    print(f"[mpnn] to design: {len(idx_list)}/{cfg['n_backbones']}", flush=True)
    def one(i):
        bb = f"bb{i:02d}"
        pdb = (bdir / f"{bb}.pdb").read_text()
        payload = {"input_pdb": pdb, "input_pdb_chains": ["A"], "num_seq_per_target": cfg["seqs_per_backbone"],
                   "sampling_temp": cfg["sampling_temp"], "use_soluble_model": True, "random_seed": cfg["seed_base"] + 100 + i}
        data, rec = post_json(EP["proteinmpnn"], payload, timeout=1200, log_path=log, tag=f"mpnn_{bb}")
        if not data.get("mfasta"):
            raise RuntimeError(f"no mfasta for {bb}")
        (rawdir / f"{bb}.json").write_text(json.dumps({"payload_meta": {k: v for k, v in payload.items() if k != "input_pdb"}, "response": data, "call_elapsed_s": rec["elapsed_s"]}))
        return i, len(parse_mfasta(data["mfasta"])), rec["elapsed_s"]
    with ThreadPoolExecutor(max_workers=cfg.get("mpnn_workers", 3)) as ex:
        futs = [ex.submit(one, i) for i in idx_list]
        for f in as_completed(futs):
            i, n, s = f.result(); print(f"[mpnn] bb{i:02d} done nseq={n} wall={s}s", flush=True)

def build_candidates(cfg, run_dir):
    """Return list of candidate dicts from backbone + mpnn raw outputs."""
    bdir = run_dir / cfg["dirs"]["backbones"]
    rawdir = run_dir / "mpnn_raw"
    cands = []
    for i in range(1, cfg["n_backbones"] + 1):
        bb = f"bb{i:02d}"
        bb_text = (bdir / f"{bb}.pdb").read_text()
        binder_seq = "".join(scoring.THREE_TO_ONE.get(r, "X") for r in [l[17:20].strip() for l in bb_text.splitlines() if l.startswith("ATOM") and l[12:16].strip()=="CA" and l[21]=="A"])
        target_seq = "".join(scoring.THREE_TO_ONE.get(r, "X") for r in [l[17:20].strip() for l in bb_text.splitlines() if l.startswith("ATOM") and l[12:16].strip()=="CA" and l[21]=="B"])
        raw = json.loads((rawdir / f"{bb}.json").read_text())
        mf = raw["response"]["mfasta"]
        rows = parse_mfasta(mf)
        # keep designed rows only (exclude native/WT), pair scores by index
        scores = raw["response"].get("scores", [])
        designed = [(h, s) for (h, s) in rows if "native" not in h.lower() and "wt" not in h.lower().split("score")[0].lower()]
        # pair scores: if rows count == len(scores) use row positions; else pair first len(designed)
        use_scores = scores if len(scores) == len(rows) else scores[:len(designed)]
        if len(rows) != len(scores):
            designed = [(h, s) for (h, s), sc in zip(rows, scores) if "native" not in h.lower() and not h.lower().startswith("t=0.1, score=0.0, seq=native")]
        k = 0
        for row_idx, (h, fullseq) in enumerate(rows):
            if "native" in h.lower(): continue
            if len(fullseq) != len(binder_seq) + len(target_seq): continue
            b = fullseq[:len(binder_seq)]; t = fullseq[len(binder_seq):]
            if t != target_seq:
                # target mismatch -> record but skip? raise
                raise RuntimeError(f"{bb} target sequence mismatch in mpnn row")
            k += 1
            cid = f"{bb}_s{k}"
            sc = scores[row_idx] if row_idx < len(scores) else (scores[k-1] if k-1 < len(scores) else None)
            cands.append({"id": cid, "backbone_id": bb, "seq_idx": k, "binder_seq": b, "target_seq": t,
                          "mpnn_score": sc, "mpnn_header": h, "len_binder": len(b)})
    return cands

def phase_boltz(cfg, run_dir):
    log = run_dir / "logs" / "calls.jsonl"
    cdir = run_dir / cfg["dirs"]["complexes"]; rawdir = cdir / "raw"; score_dir = cdir / "scores"
    for d in (cdir, rawdir, score_dir): d.mkdir(parents=True, exist_ok=True)
    cands = build_candidates(cfg, run_dir)
    (run_dir / "candidates_input.json").write_text(json.dumps(cands, indent=2))
    # save designed fasta (binder only)
    fasta = []
    for c in cands:
        fasta.append(f">{c['id']} backbone={c['backbone_id']} mpnn_score={c['mpnn_score']} binder_len={c['len_binder']}\n{c['binder_seq']}")
    (run_dir / cfg["dirs"]["fasta"]).write_text("\n".join(fasta) + "\n")
    print(f"[boltz] candidates: {len(cands)}", flush=True)
    todo = [c for c in cands if not (rawdir / f"{c['id']}.json.gz").exists() or not (cdir / f"{c['id']}.cif").exists()]
    print(f"[boltz] to run: {len(todo)}", flush=True)
    def one(c):
        cid = c["id"]
        payload = {
            "polymers": [
                {"id": "A", "molecule_type": "protein", "sequence": c["binder_seq"]},
                {"id": "B", "molecule_type": "protein", "sequence": c["target_seq"]},
            ],
            "recycling_steps": cfg["boltz"]["recycling_steps"],
            "sampling_steps": cfg["boltz"]["sampling_steps"],
            "diffusion_samples": cfg["boltz"]["diffusion_samples"],
            "step_scale": cfg["boltz"]["step_scale"],
            "output_format": "mmcif",
            "write_full_pae": True,
        }
        data, rec = post_json(EP["boltz2"], payload, timeout=110, retries=8, log_path=log, tag=f"boltz_{cid}")
        structs = data.get("structures") or []
        if not structs:
            raise RuntimeError(f"no structure returned for {cid}")
        cif = structs[0]["structure"]
        (cdir / f"{cid}.cif").write_text(cif)
        pae = np.asarray(data.get("pae", [])[0], dtype=np.float32)
        np.savez_compressed(cdir / f"pae_{cid}.npz", pae=pae)
        with gzip.open(rawdir / f"{cid}.json.gz", "wt") as fh:
            fh.write(json.dumps(data))
        return cid, rec["elapsed_s"], data.get("confidence_scores")
    with ThreadPoolExecutor(max_workers=cfg.get("boltz_workers", 2)) as ex:
        futs = {ex.submit(one, c): c for c in todo}
        done = 0
        for f in as_completed(futs):
            c = futs[f]
            try:
                cid, s, conf = f.result(); done += 1
                print(f"[boltz] {cid} done wall={s}s conf={conf} ({done}/{len(todo)})", flush=True)
            except Exception as e:
                print(f"[boltz] ERROR {c['id']}: {e}", flush=True)
                (score_dir / f"{c['id']}.error").write_text(repr(e))

def phase_score(cfg, run_dir):
    cdir = run_dir / cfg["dirs"]["complexes"]
    sdir = cdir / "scores"
    cands = json.loads((run_dir / "candidates_input.json").read_text())
    for c in cands:
        cid = c["id"]
        out_json = sdir / f"{cid}.json"
        cif_path = cdir / f"{cid}.cif"
        if not cif_path.exists():
            continue
        if out_json.exists():
            continue
        try:
            cif = cif_path.read_text()
            raw = json.loads(gzip.open(cdir / "raw" / f"{cid}.json.gz", "rt").read())
            pae = np.load(cdir / f"pae_{cid}.npz")["pae"].astype(float)
            pl = scoring.parse_cif_plddt(cif)
            token_chains = list(pl.keys())
            plddt_vals = np.array([v for ch in token_chains for _, v in pl[ch]], dtype=float)
            np.savez(cdir / f"plddt_{cid}.npz", plddt=plddt_vals)
            res = {"id": cid, "backbone_id": c["backbone_id"], "binder_len": c["len_binder"], "target_len": len(c["target_seq"]),
                   "complex_confidence": float(raw["confidence_scores"][0])}
            iptm, a2b, b2a = scoring.iptm_from_pae(pae, c["len_binder"])
            res.update({"iptm": iptm, "iptm_A2B": a2b, "iptm_B2A": b2a})
            res["binder_plddt"] = float(np.mean([v for _, v in pl[token_chains[0]]])) if token_chains else None
            # ipAE from PAE (binder first chain, target rest)
            b = pae[:c["len_binder"], :]; t = pae[c["len_binder"]:, :]
            pae_bt = pae[:c["len_binder"], c["len_binder"]:]; pae_tb = pae[c["len_binder"]:, :c["len_binder"]]
            res["ipae"] = float(0.5 * (pae_bt.mean() + pae_tb.mean()))
            # confidence sidecar for ipsae.py
            conf_side = {"pair_chains_iptm": {"0": {"0": 1.0, "1": b2a}, "1": {"0": a2b, "1": 1.0}}}
            (cdir / f"confidence_{cid}.json").write_text(json.dumps(conf_side))
            ips = scoring.run_ipsae(cdir / f"pae_{cid}.npz", cif_path, cdir / f"plddt_{cid}.npz", cdir / f"confidence_{cid}.json", cdir)
            for k in ("ipSAE", "ipSAE_min", "ipSAE_A_B", "ipSAE_B_A", "ipSAE_d0chn_A_B", "ipSAE_d0chn_B_A", "pDockQ", "pDockQ2"):
                if k in ips: res[k] = ips[k]
            dq = scoring.dockq_self_consistency(run_dir / cfg["dirs"]["backbones"] / f"{c['backbone_id']}.pdb", cif_path)
            res.update(dq)
            # CA-RMSD binder design vs predicted
            d_atoms = scoring.pdb_atoms((run_dir / cfg["dirs"]["backbones"] / f"{c['backbone_id']}.pdb").read_text(), {"A"})
            m_atoms = scoring.cif_backbone_atoms(cif)
            ca_d, _ = scoring.chain_ca(d_atoms, "A"); ca_m, _ = scoring.chain_ca(m_atoms, "A")
            if len(ca_d) == len(ca_m) and len(ca_d) > 0:
                res["ca_rmsd"] = scoring.kabsch_rmsd(ca_d, ca_m)[0]
            else:
                res["ca_rmsd"] = None
            # Keep ipSAE auxiliary files for provenance; do not delete generated artifacts.
            # move ipsae txt to scores dir
            ipstxt = Path(str(cif_path)[:-4] + "_10_15.txt")
            if ipstxt.exists():
                ipstxt.replace(sdir / f"{cid}_ipsae_10_15.txt")
            out_json.write_text(json.dumps(res, indent=2))
        except Exception as e:
            (sdir / f"{cid}.error").write_text(traceback.format_exc())
            print(f"[score] ERROR {cid}: {e}", flush=True)

def write_tables(cfg, run_dir):
    import csv
    sdir = run_dir / cfg["dirs"]["complexes"] / "scores"
    cands = json.loads((run_dir / "candidates_input.json").read_text())
    cmap = {c["id"]: c for c in cands}
    rows = []
    for c in cands:
        p = sdir / f"{c['id']}.json"
        if not p.exists():
            rows.append({"candidate_id": c["id"], "backbone_id": c["backbone_id"], "status": "failed", "error": (sdir / f"{c['id']}.error").read_text()[-300:] if (sdir / f"{c['id']}.error").exists() else "missing"}); continue
        d = json.loads(p.read_text())
        r = {"candidate_id": c["id"], "backbone_id": c["backbone_id"], "sequence_id": c["seq_idx"],
             "binder_length": c["len_binder"], "proteinmpnn_score": c["mpnn_score"], "status": "ok",
             "binder_sequence": c["binder_seq"], "target_sequence": c["target_seq"]}
        r.update({"ipSAE": d.get("ipSAE"), "scDockQ": d.get("scDockQ"), "ipTM": d.get("iptm"), "ipAE": d.get("ipae"),
                  "binder_pLDDT": d.get("binder_plddt"), "complex_confidence": d.get("complex_confidence"),
                  "CA_RMSD": d.get("ca_rmsd"), "fnat": d.get("fnat"), "iRMSD": d.get("iRMSD"), "LRMSD": d.get("LRMSD"),
                  "pDockQ": d.get("pDockQ"), "pDockQ2": d.get("pDockQ2"),
                  "complex_cif": f"{cfg['dirs']['complexes']}/{c['id']}.cif"})
        rows.append(r)
    # ranking by ipSAE desc, tie scDockQ desc, ipTM desc, complex_confidence desc
    ok = [r for r in rows if r["status"] == "ok"]
    def key(r):
        return (-(r.get("ipSAE") or -1), -(r.get("scDockQ") or -1), -(r.get("ipTM") or -1), -(r.get("complex_confidence") or -1), r["candidate_id"])
    ok.sort(key=key)
    for i, r in enumerate(ok, 1): r["rank"] = i
    cols = ["rank", "candidate_id", "backbone_id", "sequence_id", "binder_length", "proteinmpnn_score", "status",
            "ipSAE", "scDockQ", "ipTM", "ipAE", "binder_pLDDT", "complex_confidence", "CA_RMSD", "fnat", "iRMSD", "LRMSD",
            "pDockQ", "pDockQ2", "complex_cif", "error"]
    header = cols + ["binder_sequence", "target_sequence"]
    out = run_dir / cfg.get("scores_csv", "scores.csv")
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows: w.writerow(r)
    print(f"[table] wrote {out} rows={len(rows)} ok={len(ok)}", flush=True)
    if ok:
        print("[top5]", json.dumps([{k: r[k] for k in ("rank","candidate_id","ipSAE","scDockQ","ipTM","ipAE","binder_pLDDT","CA_RMSD")} for r in ok[:5]], ensure_ascii=False, indent=1), flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--phase", default="all")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    run_dir = Path(cfg["run_dir"]); (run_dir / "logs").mkdir(parents=True, exist_ok=True)
    # copy config snapshot
    (run_dir / "task_config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False))
    phases = ["rfd", "mpnn", "boltz", "score", "table"] if a.phase == "all" else a.phase.split(",")
    for ph in phases:
        if ph == "rfd": phase_rfd(cfg, run_dir)
        elif ph == "mpnn": phase_mpnn(cfg, run_dir)
        elif ph == "boltz": phase_boltz(cfg, run_dir)
        elif ph == "score": phase_score(cfg, run_dir)
        elif ph == "table": write_tables(cfg, run_dir)
        else: raise SystemExit("unknown phase " + ph)

if __name__ == "__main__":
    main()
