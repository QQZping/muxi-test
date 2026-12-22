#!/usr/bin/env python3
"""Re-fold the top-N candidates from a design score table with Boltz-2 MIM.

Reads a design scores CSV (candidate_id, ipSAE, binder_sequence, target_sequence,
optional complex_cif), selects top-N by ipSAE, calls the hosted Boltz-2 MIM service
with fixed parameters, recomputes metrics (ipTM/ipAE/pLDDT/ipSAE/CA-RMSD) and
writes an auditable comparison table, raw responses and a Markdown summary.
"""
import argparse, csv, gzip, json, math, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scoring

DEFAULT_BASE = "https://open-ecosystem-gpu.metax-tech.com/ai4s/v1"
ENDPOINT = "/biology/mit/boltz2/predict"


def now():
    return datetime.now(timezone.utc).isoformat()


def post_json(url, payload, timeout=1800, retries=3, log_path=None, tag=None):
    last = None
    for attempt in range(1, retries + 1):
        t0 = time.time()
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        rec = {"ts": now(), "tag": tag, "url": url, "attempt": attempt}
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            rec.update({"http": r.status, "elapsed_s": round(time.time() - t0, 2)})
            if isinstance(data.get("metrics"), dict):
                rec["server_metrics"] = data["metrics"]
            if log_path:
                with open(log_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            return data, rec
        except Exception as e:
            rec.update({"http": getattr(e, "code", None), "elapsed_s": round(time.time() - t0, 2), "error": repr(e)[:500]})
            last = e
            if log_path:
                with open(log_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            time.sleep(min(2 ** attempt, 15))
    raise RuntimeError(f"request failed after {retries} attempts: {last}")


def float_or_none(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def binder_ca_rmsd(cif_a, cif_b, binder_chain="A"):
    a = {x["res"]: x["xyz"] for x in scoring.cif_backbone_atoms(cif_a) if x["chain"] == binder_chain and x["atom"] == "CA"}
    b = {x["res"]: x["xyz"] for x in scoring.cif_backbone_atoms(cif_b) if x["chain"] == binder_chain and x["atom"] == "CA"}
    common = sorted(set(a) & set(b))
    if len(common) < 3:
        return None
    P = np.array([a[r] for r in common]); Q = np.array([b[r] for r in common])
    rmsd, _, _, _ = scoring.kabsch_rmsd(P, Q)
    return float(rmsd)


def main():
    ap = argparse.ArgumentParser(description="Re-fold top-N binder candidates with Boltz-2 MIM and compare scores.")
    ap.add_argument("--scores", required=True, help="design scores CSV with candidate_id, ipSAE, binder_sequence, target_sequence")
    ap.add_argument("--n", type=int, default=3, help="number of top candidates by ipSAE (default 3)")
    ap.add_argument("--out-dir", default="outputs", help="output directory")
    ap.add_argument("--mim-base", default=os.environ.get("MIM_BASE_URL", DEFAULT_BASE))
    ap.add_argument("--recycling-steps", type=int, default=3)
    ap.add_argument("--sampling-steps", type=int, default=200)
    ap.add_argument("--diffusion-samples", type=int, default=1)
    ap.add_argument("--step-scale", type=float, default=1.5)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--base-dir", default=".", help="directory used to resolve relative complex_cif paths")
    a = ap.parse_args()

    scores_path = Path(a.scores)
    if not scores_path.exists():
        sys.exit(f"ERROR: scores CSV not found: {scores_path}")
    rows = list(csv.DictReader(scores_path.open(encoding="utf-8")))
    if not rows:
        sys.exit("ERROR: empty scores CSV")
    required = {"candidate_id", "ipSAE", "binder_sequence", "target_sequence"}
    miss = required - set(rows[0].keys())
    if miss:
        sys.exit(f"ERROR: missing columns: {sorted(miss)}; available: {list(rows[0].keys())}")
    valid = [r for r in rows if float_or_none(r.get("ipSAE")) is not None and r.get("binder_sequence") and r.get("target_sequence")]
    if not valid:
        sys.exit("ERROR: no rows with valid ipSAE + binder_sequence + target_sequence")
    # stable sort by ipSAE descending then candidate_id
    ranked = sorted(valid, key=lambda r: (-float(r["ipSAE"]), r["candidate_id"]))
    top = ranked[:a.n]
    out = Path(a.out_dir).resolve(); (out / "cif").mkdir(parents=True, exist_ok=True); (out / "raw").mkdir(parents=True, exist_ok=True)
    log_path = out / "calls.jsonl"
    url = a.mim_base.rstrip("/") + ENDPOINT
    # write input snapshot
    with open(out / "ranked_input_top.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["input_rank", "candidate_id", "original_ipSAE", "original_scDockQ", "original_ipTM", "original_ipAE",
                    "original_binder_pLDDT", "binder_length", "binder_sequence", "target_length", "original_complex_cif"])
        for i, r in enumerate(top, 1):
            w.writerow([i, r["candidate_id"], r.get("ipSAE"), r.get("scDockQ"), r.get("ipTM"), r.get("ipAE"),
                        r.get("binder_pLDDT"), len(r["binder_sequence"]), r["binder_sequence"], len(r["target_sequence"]), r.get("complex_cif", "")])
    results = []
    for i, r in enumerate(top, 1):
        cid = r["candidate_id"]
        rec = {"candidate_id": cid, "input_rank": i, "status": "ok", "error": "",
               "original_ipSAE": float_or_none(r.get("ipSAE")), "original_scDockQ": float_or_none(r.get("scDockQ")),
               "original_ipTM": float_or_none(r.get("ipTM")), "original_ipAE": float_or_none(r.get("ipAE")),
               "original_binder_pLDDT": float_or_none(r.get("binder_pLDDT")), "binder_length": len(r["binder_sequence"]),
               "target_length": len(r["target_sequence"])}
        try:
            raw_path = out / "raw" / f"{cid}.json.gz"
            cif_path = out / "cif" / f"{cid}.cif"
            if raw_path.exists() and cif_path.exists():
                with gzip.open(raw_path, "rt", encoding="utf-8") as fh:
                    data = json.load(fh)
                cif = cif_path.read_text(encoding="utf-8")
                rec["elapsed_s"] = None
                if log_path.exists():
                    for line in log_path.read_text(encoding="utf-8").splitlines():
                        try:
                            c = json.loads(line)
                        except Exception:
                            continue
                        if c.get("tag") == f"recheck_{cid}" and c.get("http") == 200:
                            rec["elapsed_s"] = c.get("elapsed_s")
                rec["reused_raw"] = True
            else:
                payload = {
                    "polymers": [
                        {"id": "A", "molecule_type": "protein", "sequence": r["binder_sequence"]},
                        {"id": "B", "molecule_type": "protein", "sequence": r["target_sequence"]},
                    ],
                    "recycling_steps": a.recycling_steps, "sampling_steps": a.sampling_steps,
                    "diffusion_samples": a.diffusion_samples, "step_scale": a.step_scale,
                    "output_format": "mmcif", "write_full_pae": True,
                }
                data, call = post_json(url, payload, timeout=a.timeout, log_path=log_path, tag=f"recheck_{cid}")
                rec["elapsed_s"] = call.get("elapsed_s")
                structs = data.get("structures") or []
                if not structs or not structs[0].get("structure"):
                    raise RuntimeError("no structure returned")
                cif = structs[0]["structure"]
                cif_path.write_text(cif)
                with gzip.open(raw_path, "wt", encoding="utf-8") as fh:
                    fh.write(json.dumps(data))
            rec["cif_path"] = str(cif_path.relative_to(out))
            rec["raw_path"] = str(raw_path.relative_to(out))
            pae = np.asarray(data.get("pae", [])[0], dtype=np.float32)
            np.savez_compressed(out / f"pae_{cid}.npz", pae=pae)
            confs = data.get("confidence_scores") or []
            rec["complex_confidence"] = float(confs[0]) if confs else None
            pl = scoring.parse_cif_plddt(cif)
            token_chains = list(pl.keys())
            plddt_vals = np.array([v for ch in token_chains for _, v in pl[ch]], dtype=float)
            np.savez(out / f"plddt_{cid}.npz", plddt=plddt_vals)
            iptm, a2b, b2a = scoring.iptm_from_pae(pae, len(r["binder_sequence"]))
            rec["recheck_ipTM"] = iptm; rec["recheck_ipTM_A2B"] = a2b; rec["recheck_ipTM_B2A"] = b2a
            rec["recheck_binder_pLDDT"] = float(np.mean([v for _, v in pl[token_chains[0]]])) if token_chains else None
            nA = len(r["binder_sequence"])
            rec["recheck_ipAE"] = float(0.5 * (pae[:nA, nA:].mean() + pae[nA:, :nA].mean()))
            conf_side = {"pair_chains_iptm": {"0": {"0": 1.0, "1": b2a}, "1": {"0": a2b, "1": 1.0}}}
            conf_path = out / f"confidence_{cid}.json"
            conf_path.write_text(json.dumps(conf_side))
            ips = scoring.run_ipsae(out / f"pae_{cid}.npz", cif_path, out / f"plddt_{cid}.npz", conf_path, out)
            rec["recheck_ipSAE"] = ips.get("ipSAE"); rec["recheck_ipSAE_min"] = ips.get("ipSAE_min")
            rec["recheck_pDockQ"] = ips.get("pDockQ"); rec["recheck_pDockQ2"] = ips.get("pDockQ2")
            # compare to original predicted complex if available
            orig_cif = r.get("complex_cif") or ""
            orig_path = Path(orig_cif) if orig_cif else None
            if orig_path is not None and not orig_path.exists():
                alt = Path(a.base_dir) / orig_cif
                orig_path = alt if alt.exists() else orig_path
            if orig_path is not None and orig_path.exists():
                rec["CA_RMSD_vs_original_pred"] = binder_ca_rmsd(cif, orig_path.read_text())
            for k_src, k_dst in [("original_ipSAE", "delta_ipSAE"), ("original_ipTM", "delta_ipTM"),
                                 ("original_ipAE", "delta_ipAE"), ("original_binder_pLDDT", "delta_pLDDT")]:
                rk = "recheck_" + k_src.split("_", 1)[1] if k_src != "original_binder_pLDDT" else "recheck_binder_pLDDT"
                if rec.get(k_src) is not None and rec.get(rk) is not None:
                    rec[k_dst] = rec[rk] - rec[k_src]
        except Exception as e:
            rec["status"] = "failed"; rec["error"] = repr(e)[:500]
        results.append(rec)
        print(f"[recheck] {i}/{len(top)} {cid}: {rec['status']} ipSAE={rec.get('recheck_ipSAE')} delta={rec.get('delta_ipSAE')}", flush=True)
    cols = ["candidate_id", "input_rank", "status", "error", "binder_length", "target_length", "elapsed_s",
            "original_ipSAE", "recheck_ipSAE", "delta_ipSAE", "original_ipTM", "recheck_ipTM", "delta_ipTM",
            "original_ipAE", "recheck_ipAE", "delta_ipAE", "original_binder_pLDDT", "recheck_binder_pLDDT", "delta_pLDDT",
            "original_scDockQ", "complex_confidence", "recheck_pDockQ", "recheck_pDockQ2", "CA_RMSD_vs_original_pred",
            "cif_path", "raw_path"]
    with open(out / "recheck_scores.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for rec in results:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in rec.items() if k in cols})
    ok = [r for r in results if r["status"] == "ok"]
    def fmt(x, nd=3):
        return "—" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))
    lines = ["# Top 候选 Boltz-2 复折叠复核", "",
             f"- 输入：`{scores_path}`（有效候选 {len(valid)} 条，按原 ipSAE 降序取前 {len(top)} 条）",
             f"- 服务：`{url}`；参数：recycling_steps={a.recycling_steps}，sampling_steps={a.sampling_steps}，diffusion_samples={a.diffusion_samples}，step_scale={a.step_scale}，write_full_pae=true",
             f"- 完成：{len(ok)}/{len(top)}", "",
             "| 原排名 | 候选 | 原 ipSAE | 复核 ipSAE | ΔipSAE | 原 ipTM | 复核 ipTM | ΔipTM | 原 ipAE | 复核 ipAE | 原 pLDDT | 复核 pLDDT | 与原因预测 CA-RMSD (Å) | 状态 |",
             "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in results:
        lines.append(f"| {r['input_rank']} | {r['candidate_id']} | {fmt(r.get('original_ipSAE'))} | {fmt(r.get('recheck_ipSAE'))} | {fmt(r.get('delta_ipSAE'))} | "
                     f"{fmt(r.get('original_ipTM'))} | {fmt(r.get('recheck_ipTM'))} | {fmt(r.get('delta_ipTM'))} | "
                     f"{fmt(r.get('original_ipAE'), 2)} | {fmt(r.get('recheck_ipAE'), 2)} | {fmt(r.get('original_binder_pLDDT'), 1)} | "
                     f"{fmt(r.get('recheck_binder_pLDDT'), 1)} | {fmt(r.get('CA_RMSD_vs_original_pred'), 2)} | {r['status']} |")
    lines += ["", "## 说明与限制", "",
              "- 复核使用与第 02 课相同的流程参数（Boltz-2 双链共折叠、A=binder、B=靶标、单 diffusion sample），独立重新调用服务并保存原始响应、CIF、PAE 与评分。",
              "- ipTM 由 PAE 按 Boltz `compute_ptms` 公式计算；ipSAE 由随技能附带的官方 `ipsae.py` 对本次 PAE 计算；binder pLDDT 取预测结构 binder 链（A）局部 pLDDT 均值；CA-RMSD 比较复核结构与原预测结构 binder 链 CA。",
              "- 单次 diffusion 采样存在随机波动，Δ 值用于观察排序稳定性；复核分数变化不等于实验结合能力变化。"]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"out_dir": str(out), "n": len(top), "ok": len(ok)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
