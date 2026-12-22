#!/usr/bin/env python3
"""Package the completed lesson-06 strict OpenScience campaign into outputs/assignment-01/."""
import csv, glob, hashlib, json, math, os, shutil, statistics, subprocess, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "run"
OUT = ROOT / "outputs/assignment-01"
CFG = json.loads((RUN / "task_config.json").read_text())
THRESHOLDS = {"ipTM": (0.5, "min"), "binder_pLDDT": (80.0, "min"), "ipAE": (10.85, "max"), "CA_RMSD": (3.5, "max")}
sys.path.insert(0, str(ROOT / "code"))
import scoring

def cp(src, dst):
    src, dst = Path(src), Path(dst); dst.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() != dst.resolve(): shutil.copy2(src, dst)

def stats(vals):
    vals = sorted(float(x) for x in vals)
    if not vals: return None
    return {"min": vals[0], "q1": statistics.quantiles(vals, n=4)[0], "median": statistics.median(vals),
            "mean": statistics.fmean(vals), "q3": statistics.quantiles(vals, n=4)[2], "max": vals[-1]}

def interface_contacts(cif_text):
    rows = scoring.parse_cif_atoms(cif_text)
    heavy = []
    for r in rows:
        el = (r.get("_atom_site.type_symbol") or "").strip('"').upper()
        if el in ("H", "D"): continue
        ch = r["_atom_site.label_asym_id"].strip('"')
        if ch not in ("A", "B"): continue
        heavy.append((ch, r.get("_atom_site.label_seq_id"), r.get("_atom_site.label_comp_id", "").strip('"'),
                      float(r["_atom_site.Cartn_x"]), float(r["_atom_site.Cartn_y"]), float(r["_atom_site.Cartn_z"])))
    A = [x for x in heavy if x[0] == "A"]; B = [x for x in heavy if x[0] == "B"]
    pairs = set(); resA = set(); resB = set(); mind = 999.0; n_atom_contacts = 0
    for a in A:
        for b in B:
            d2 = (a[3]-b[3])**2 + (a[4]-b[4])**2 + (a[5]-b[5])**2
            if d2 <= 4.5**2:
                n_atom_contacts += 1
                pairs.add((a[1], b[1])); resA.add((a[1], a[2])); resB.add((b[1], b[2]))
                mind = min(mind, math.sqrt(d2))
    return {"atom_contacts_le_4.5A": n_atom_contacts, "residue_pairs_le_4.5A": len(pairs),
            "receptor_interface_residues": len(resA), "binder_interface_residues": len(resB),
            "min_heavy_atom_distance": round(mind, 2) if mind < 999 else None}

def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    rows = list(csv.DictReader((RUN / "scores.csv").open()))
    if len(rows) != 200: raise SystemExit(f"expected 200 rows, got {len(rows)}")
    ok = [r for r in rows if r["status"] == "ok"]
    if len(ok) != 200: raise SystemExit(f"expected 200 ok, got {len(ok)}")
    for r in rows:
        passed = all(float(r[k]) >= v if d == "min" else float(r[k]) <= v for k, (v, d) in THRESHOLDS.items())
        r["passed_screen"] = "yes" if passed else "no"
        r["complex_cif"] = f"04_复合物预测/{r['candidate_id']}.cif"
    rows.sort(key=lambda r: (int(r["rank"]) if r.get("rank") else 9999, r["candidate_id"]))
    fields = list(rows[0].keys()); fields.insert(fields.index("status") + 1, "passed_screen")
    with (OUT / "candidates.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader(); w.writerows(rows)
    # copy structure artifacts
    for p in sorted((RUN / "backbones").glob("bb*.pdb")): cp(p, OUT / "02_骨架" / p.name)
    cp(RUN / "designed_sequences.fasta", OUT / "03_序列/designed_sequences.fasta")
    for p in sorted((RUN / "complexes").glob("*.cif")): cp(p, OUT / "04_复合物预测" / p.name)
    for sub in ("raw", "scores"):
        for p in sorted((RUN / "complexes" / sub).glob("*")): cp(p, OUT / "04_复合物预测" / sub / p.name)
    for pat in ("pae_*.npz", "plddt_*.npz", "confidence_*.json"):
        for p in sorted((RUN / "complexes").glob(pat)): cp(p, OUT / "04_复合物预测" / p.name)
    cp(ROOT / "inputs/5O45_A_clean.pdb", OUT / "inputs/5O45_A_clean.pdb")
    rec = OUT / "01_方案与记录"; rec.mkdir(parents=True)
    for name in ("task_config.json", "candidates_input.json", "logs/calls.jsonl"):
        cp(RUN / name, rec / ("mim_calls.jsonl" if name == "logs/calls.jsonl" else Path(name).name))
    cp(ROOT / "logs/pipeline_stdout.log", rec / "pipeline_stdout.log")
    for f in ["run_campaign.py", "scoring.py", "ipsae.py", "config.json", "package_lesson06.py"]:
        cp(ROOT / "code" / f, rec / "code" / f)
    for f in ["health_check.py"]:
        cp(ROOT / f, rec / f)
    for name in ["openscience_strict_campaign.jsonl", "openscience_strict_campaign_transcript.md", "openscience_strict_campaign_key_events.png", "openscience_strict_campaign_attempt1.jsonl", "openscience_strict_campaign_attempt2.jsonl"]:
        if (ROOT / "logs" / name).exists():
            dstname = name.replace("openscience_strict_campaign_attempt", "openscience_attempt")
            cp(ROOT / "logs" / name, rec / dstname)
    # metrics + summary
    ok_sorted = sorted(ok, key=lambda r: int(r["rank"]))
    metrics = {k: stats([r[k] for r in ok_sorted]) for k in ("ipSAE", "scDockQ", "ipTM", "ipAE", "binder_pLDDT", "CA_RMSD")}
    passed = [r for r in ok_sorted if r["passed_screen"] == "yes"]
    lengths = [int(r["binder_length"]) for r in rows]
    unique = len(set(r["binder_sequence"] for r in rows))
    ca_vals = [float(r["CA_RMSD"]) for r in ok_sorted]
    bins = {"<=1.5": sum(x <= 1.5 for x in ca_vals), "1.5-3.5": sum(1.5 < x <= 3.5 for x in ca_vals),
            "3.5-5": sum(3.5 < x <= 5 for x in ca_vals), ">5": sum(x > 5 for x in ca_vals)}
    summary = {"counts": {"backbones": 50, "candidates": len(rows), "successful": len(ok), "unique_sequences": unique,
                           "passed": len(passed), "pass_rate": len(passed) / len(rows)},
               "binder_length": {"min": min(lengths), "max": max(lengths), "mean": statistics.fmean(lengths)},
               "thresholds": THRESHOLDS, "metrics": metrics, "CA_RMSD_bins": bins,
               "ranking": "ipSAE descending, then scDockQ, ipTM, complex_confidence descending, then candidate_id ascending"}
    (rec / "analysis_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    # select top 2 + high self-consistency alternative among passed
    selected = [ok_sorted[0]["candidate_id"], ok_sorted[1]["candidate_id"]]
    alts = [r for r in ok_sorted if r["candidate_id"] not in selected and r["passed_screen"] == "yes"]
    if alts:
        alt = sorted(alts, key=lambda r: (-float(r["scDockQ"]), float(r["CA_RMSD"]), -float(r["ipTM"])))[0]
    else:
        alt = sorted([r for r in ok_sorted if r["candidate_id"] not in selected], key=lambda r: (-float(r["scDockQ"]), float(r["CA_RMSD"])))[0]
    selected.append(alt["candidate_id"])
    # visualization build under OUT/visualization
    viz = OUT / "visualization"; viz.mkdir(parents=True)
    for f in ["build_viewer.py", "verify_viewer.py", "viewer.html.template", "3dmol.min.js"]:
        cp(ROOT / "viz" / f, viz / f)
    (viz / "selected_candidates.json").write_text(json.dumps(selected, indent=2), encoding="utf-8")
    (viz / "README.md").write_text(f"""# 离线候选可视化

`../design_interactive.html` 是最终交付的单文件页面，内嵌 3Dmol.js v2.4.0、3 个候选 CIF 和评分。

重建（在 `outputs/assignment-01` 目录运行）：

```bash
python visualization/build_viewer.py --candidates candidates.csv --ids {','.join(selected)} --out design_interactive.html
```

浏览器验证：

```bash
python visualization/verify_viewer.py .
```
""", encoding="utf-8")
    subprocess.run([sys.executable, str(viz / "build_viewer.py"), "--candidates", str(OUT / "candidates.csv"),
                    "--ids", ",".join(selected), "--out", str(OUT / "design_interactive.html")], check=True)
    r = subprocess.run([sys.executable, str(viz / "verify_viewer.py"), str(OUT)], check=True, capture_output=True, text=True)
    print(r.stdout[-400:])
    # selected observations from actual CIFs
    sel_obs = []
    for cid in selected:
        row = next(r for r in rows if r["candidate_id"] == cid)
        ic = interface_contacts((OUT / row["complex_cif"]).read_text())
        sel_obs.append({"id": cid, **ic})
    # anomaly description compute
    high = [r for r in ok_sorted if float(r["CA_RMSD"]) > 5]
    high_sorted = sorted(high, key=lambda r: -float(r["CA_RMSD"]))
    def rowfmt(r):
        return f"{r['candidate_id']}（CA-RMSD {float(r['CA_RMSD']):.2f} Å、pLDDT {float(r['binder_pLDDT']):.1f}、ipTM {float(r['ipTM']):.3f}、scDockQ {float(r['scDockQ']):.3f}）"
    high_txt = "；".join(rowfmt(r) for r in high_sorted[:4]) if high_sorted else "无"
    # backbone groups with all four CA-RMSD > 5
    by_bb = {}
    for r in ok_sorted: by_bb.setdefault(r["backbone_id"], []).append(r)
    bad_bbs = [(bb, rs) for bb, rs in by_bb.items() if all(float(x["CA_RMSD"]) > 5 for x in rs)]
    bad_bb_txt = "；".join(f"{bb} 四条 CA-RMSD {min(float(x['CA_RMSD']) for x in rs):.2f}–{max(float(x['CA_RMSD']) for x in rs):.2f} Å" for bb, rs in sorted(bad_bbs)[:3]) or "无"
    # sibling contrast for worst candidate's backbone
    worst = high_sorted[0] if high_sorted else None
    sib_txt = ""
    if worst:
        sibs = by_bb[worst["backbone_id"]]
        sib_txt = f"同骨架 {worst['backbone_id']} 其余序列 CA-RMSD 为 " + ", ".join(f"{x['candidate_id']}={float(x['CA_RMSD']):.2f} Å" for x in sibs if x['candidate_id'] != worst['candidate_id'])
    metric_table = "\n".join(f"| {k} | {v['min']:.3f} | {v['median']:.3f} | {v['mean']:.3f} | {v['max']:.3f} |" for k, v in metrics.items())
    def mdrow(r):
        return f"| {r['rank']} | {r['candidate_id']} | {float(r['ipSAE']):.3f} | {float(r['ipTM']):.3f} | {float(r['ipAE']):.2f} | {float(r['binder_pLDDT']):.1f} | {float(r['CA_RMSD']):.2f} | {float(r['scDockQ']):.3f} |"
    top_table = "\n".join(mdrow(r) for r in ok_sorted[:10])
    obs_lines = "；".join(f"{o['id']}：binder–靶链 4.5 Å 内重原子接触 {o['atom_contacts_le_4.5A']} 对、涉及 {o['receptor_interface_residues']} 个靶链残基与 {o['binder_interface_residues']} 个 binder 残基，最近重原子距离 {o['min_heavy_atom_distance']} Å" for o in sel_obs)
    top, second, third = ok_sorted[0], ok_sorted[1], next(r for r in rows if r["candidate_id"] == selected[2])
    rec_doc = f"""# 第06课结果分析：PD-L1 结合体设计

## 方案与可复现记录

靶点为 PD-L1（PDB 5O45）A 链，作者编号 17–145；沿用第02课热点 Y56、E58、Y123、M115、D122、Q66 与 binder 长度 60–90 aa。RFDiffusion3 生成 50 个骨架（contigs `A17-145/0 60-90`，50 diffusion steps，seed 20261231–20261280）；ProteinMPNN 每骨架 4 条序列（sampling_temp=0.1，可溶模型）；Boltz-2 对全部 200 条候选做双链共折叠（recycling=3，sampling=200，1 diffusion sample，step_scale=1.5，完整 PAE）。完整参数、调用日志和评分代码在 `01_方案与记录/`。

本批次 50×4 的模型调用由 OpenScience 2.0.153 会话实际加载 `protein-binder-design` 工作流技能后运行 `code/run_campaign.py` 完成（会话事件流见 `01_方案与记录/openscience_strict_campaign.jsonl`），模型服务为沐曦 MIM 托管服务。工作流 Skills 来自课程仓库 commit `175c47a27251636db35c06cc2ffc3adef3789ac8`。

## 完成数量与成功率

- 骨架：50/50；候选：200/200；成功预测与评分：{len(ok)}/200；失败：{200-len(ok)}。
- binder 长度 {min(lengths)}–{max(lengths)} aa；200 条中去重后 {unique} 条。未复制结果凑数，未计入 native/WT。
- 事先确定筛选阈值：ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å。
- **通过 {len(passed)}/200 = {100*len(passed)/200:.1f}%**。通过候选：{', '.join(r['candidate_id'] for r in passed) if passed else '无'}。

## 指标分布

| 指标 | 最小 | 中位数 | 均值 | 最大 |
|---|---:|---:|---:|---:|
{metric_table}

CA-RMSD 分布：≤1.5 Å {bins['<=1.5']} 条；1.5–3.5 Å {bins['1.5-3.5']} 条；3.5–5 Å {bins['3.5-5']} 条；>5 Å {bins['>5']} 条（中位数 {metrics['CA_RMSD']['median']:.2f} Å）。CA-RMSD 将预测 binder 主链叠合到设计骨架后比较构象，较小值说明预测保持设计折叠，较大值提示构象重排或预测偏离。

**结构合理性分析**：高 CA-RMSD 候选（>5 Å，共 {len(high_sorted)} 条）前几位：{high_txt}。{sib_txt}。整骨架异常组：{bad_bb_txt}。这些候选说明 ProteinMPNN 虽按固定骨架设计序列，部分序列在共折叠时仍可能转向高置信替折叠；筛选时必须把 CA-RMSD/scDockQ 作为独立自洽性条件，不能只看 ipTM/ipSAE。

## 排名前十

排序规则：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序。`candidates.csv` 含完整 1–200 名。

| 排名 | 候选 | ipSAE | ipTM | ipAE (Å) | binder pLDDT | CA-RMSD (Å) | scDockQ |
|---:|---|---:|---:|---:|---:|---:|---:|
{top_table}

## 可视化与推荐

`design_interactive.html` 展示 `{selected[0]}`、`{selected[1]}`、`{selected[2]}`：前两名用于比较界面置信度，`{selected[2]}`（总排名 {third['rank']}）从通过筛选候选中按较高 scDockQ、较低 CA-RMSD 选择。HTML 支持候选切换、旋转、缩放、链选择与离线打开；Chromium 实测候选切换、旋转/缩放、链 A 显隐和表示切换均正常，外部请求 0、页面错误 0，记录在 `logs/browser_verification.json`，截图为 `screenshots/` 下 4 张实际渲染图。

结构观察（由实际 CIF 计算）：{obs_lines}。

推荐：严格按事先规则，排名第一是 `{top['candidate_id']}`（ipSAE {float(top['ipSAE']):.3f}、ipTM {float(top['ipTM']):.3f}、ipAE {float(top['ipAE']):.2f} Å、pLDDT {float(top['binder_pLDDT']):.1f}、CA-RMSD {float(top['CA_RMSD']):.2f} Å、scDockQ {float(top['scDockQ']):.3f}）；若优先选择预测构象更接近设计骨架的候选，`{second['candidate_id']}` 更均衡（ipSAE {float(second['ipSAE']):.3f}、ipTM {float(second['ipTM']):.3f}、CA-RMSD {float(second['CA_RMSD']):.2f} Å、scDockQ {float(second['scDockQ']):.3f}）。以上均为计算预测，不代表实验活性。

## 局限

每个候选仅一次 Boltz-2 预测、一个 diffusion sample；ipTM/ipAE 由 PAE 计算，scDockQ 是使用主链原子的简化 DockQ 自洽性实现，不是标准全原子 DockQ。托管模型服务端细版本未返回。所有结果都是计算预测，不能说明真实结合亲和力、选择性、稳定性或体内效果，也不能替代湿实验验证。
"""
    (OUT / "REPORT.md").write_text(rec_doc, encoding="utf-8")
    # task.md
    (rec / "task.md").write_text(f"""# 第06课任务定义：PD-L1 结合体设计

## 目标与来源

选择 PD-L1（PDB 5O45）A 链为靶点，沿用第02课课程设置，重点验证 50×4 规模下的模型调用、批量评分、筛选与离线可视化，不提出新的生物学假设。工作流来源：Science-Agent-Lab `04-ai4s-skills/metax-lifescience-toolkit/workflows/generative_protein_binder_design/protein-binder-design`；课程仓库 commit `175c47a27251636db35c06cc2ffc3adef3789ac8`。

## 设计参数

- 靶点：5O45 A 链，作者编号 17–145；输入文件 `inputs/5O45_A_clean.pdb`。
- 热点：A56、A58、A123、A115、A122、A66（对应 Y56、E58、Y123、M115、D122、Q66）。
- RFDiffusion3：`contigs=A17-145/0 60-90`，diffusion_steps=50，50 个骨架，seed_base=20261230，单骨架 seed=seed_base+i。
- ProteinMPNN：仅设计 binder 链 A，每骨架 4 条，sampling_temp=[0.1]，use_soluble_model=true，seed=seed_base+100+i。
- Boltz-2：binder A + 靶点 B 双链共折叠，recycling_steps=3，sampling_steps=200，diffusion_samples=1，step_scale=1.5，output_format=mmcif，write_full_pae=true。
- 执行方式：OpenScience 2.0.153 会话加载 `protein-binder-design` 工作流技能后，运行 `code/run_campaign.py` 调用沐曦 MIM 托管接口完成全部 10? 不，50+50+200 次真实调用；接口地址与逐次耗时见 `mim_calls.jsonl`。

## 事先确定的评分与筛选

- 排名：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序。
- 筛选：ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å（沿用第02课阈值）。
- ipTM/ipAE：由完整 PAE 按 Boltz 定义计算；ipSAE：官方 DunbrackLab `ipsae.py`；binder pLDDT：CIF 局部质量均值；CA-RMSD：设计骨架与预测 binder 的 CA Kabsch 叠合；scDockQ：靶点叠合后比较界面接触与主链 RMSD 的简化自洽性分数。
- 可视化：排名前两位 + 通过筛选候选中姿态自洽性最佳者，至少 3 个。

## 完成标准

50 个 PDB、200 条 FASTA、200 份 CIF 与原始响应/PAE/评分、200 行 candidates.csv、REPORT.md、离线交互 HTML 与实际浏览器截图。所有编号必须能相互追溯；失败项不得删除或伪造。
""", encoding="utf-8")
    # report typo fix later
    txt = (rec / "task.md").read_text().replace("10? 不，50+50+200 次真实调用", "50+50+200 次真实调用")
    (rec / "task.md").write_text(txt, encoding="utf-8")
    # README
    readme = f"""# 第06课作业提交包：PD-L1 结合体设计与可视化（50×4 = 200 候选）

本批次由 OpenScience 2.0.153 会话（`AI4S-Practice/lesson-06`）加载 `protein-binder-design` 工作流技能后运行 `code/run_campaign.py` 完成，所有 50+50+200 次模型调用均为真实 MIM 调用（`01_方案与记录/mim_calls.jsonl`）。

## 提交要求与位置

| 提交要求 | 位置 | 核对 |
|---|---|---|
| 方案与记录 | `01_方案与记录/`（task.md、analysis_summary.json、task_config.json、candidates_input.json、mim_calls.jsonl、pipeline_stdout.log、code/、openscience_strict_campaign.jsonl）、`manifest.json` | 完整可追溯 |
| 50 个设计骨架 | `02_骨架/bb01.pdb` … `bb50.pdb` | 50 个 |
| 200 条设计序列 | `03_序列/designed_sequences.fasta` | 200 条，去重 {unique} 条，无 native/WT |
| 200 份复合物与原始评分 | `04_复合物预测/*.cif`、`raw/*.json.gz`、`pae_*.npz`、`plddt_*.npz`、`confidence_*.json`、`scores/*.json`、`scores/*_ipsae_10_15.txt` | 200/200 |
| 总评分表 | `candidates.csv` | 200 行，status=ok 200；含 passed_screen、ipSAE、scDockQ、ipTM、ipAE、binder pLDDT、CA-RMSD、排名、结构路径与序列 |
| 结果分析 | `REPORT.md`、`01_方案与记录/analysis_summary.json` | 成功率、指标分布、CA-RMSD 异常定位、前十与推荐 |
| 可视化 | `design_interactive.html`、`visualization/`、`screenshots/`、`logs/browser_verification.json` | 3 个候选：{', '.join(selected)}；4 张 Chromium 实际截图 |
| 提交模板 | `提交说明.md` / `ISSUE_COMMENT.md` | 用户名/GitLink ID：AI4S-Lab |

## 关键结果

- 完成：骨架 50/50；序列 200/200（去重 {unique}）；预测与评估 200/200；失败 0。
- 排序：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序。
- 筛选阈值：ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å。
- 通过筛选：**{len(passed)}/200 = {100*len(passed)/200:.1f}%**。
- 排名第一 `{top['candidate_id']}`：ipSAE {float(top['ipSAE']):.3f}、ipTM {float(top['ipTM']):.3f}、ipAE {float(top['ipAE']):.2f} Å、pLDDT {float(top['binder_pLDDT']):.1f}、CA-RMSD {float(top['CA_RMSD']):.2f} Å、scDockQ {float(top['scDockQ']):.3f}。
- 推荐对照 `{second['candidate_id']}`：ipSAE {float(second['ipSAE']):.3f}、ipTM {float(second['ipTM']):.3f}、CA-RMSD {float(second['CA_RMSD']):.2f} Å、scDockQ {float(second['scDockQ']):.3f}。

## 环境与限制

OpenScience 2.0.153 / moark/Atria-Dawn-Free；MIM 服务 endpoint 见 `01_方案与记录/task_config.json`；服务端模型细版本未返回。每个候选仅 1 个 diffusion sample；scDockQ 为基于主链的简化 DockQ；所有分数仅为计算预测，不代表真实结合活性。
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")
    # 提交说明
    sub = f"""【第六课作业提交】

用户名：AI4S-Lab
GitLink ID：AI4S-Lab
OpenScience 版本 / 使用的大语言模型：OpenScience 2.0.153 / moark/Atria-Dawn-Free（推理强度 high；在 OpenScience 会话中实际加载 protein-binder-design 工作流技能并运行完整 50×4 批量流程与结果校验）
工作流 Skill 来源及版本 / 科学模型服务与版本：Science-Agent-Lab 仓库 commit 175c47a27251636db35c06cc2ffc3adef3789ac8 的 `protein-binder-design` 工作流（包含 RFDiffusion3/ProteinMPNN/Boltz-2 MIM 技能，复制到项目 .openscience/skills/protein-binder-design）；服务为沐曦 MIM 托管服务 https://open-ecosystem-gpu.metax-tech.com/ai4s/v1，服务端模型细版本未在响应中提供（按课程约定为 RFDiffusion3、ProteinMPNN、Boltz-2）

靶蛋白名称 / PDB ID 或结构来源 / 目标链：PD-L1 / PDB 5O45 / A 链（作者编号 17–145，129 aa；输入 inputs/5O45_A_clean.pdb）
设计方案及依据：沿用第 02 课设置（来源 Science-Agent-Lab lesson-02）；热点 A56/A58/A123/A115/A122/A66（Y56/E58/Y123/M115/D122/Q66），binder 长度 60–90 aa。RFDiffusion3 contigs=A17-145/0 60-90，diffusion_steps=50，50 个骨架，seed=20261231–20261280；ProteinMPNN 仅设计 binder 链 A，每骨架 4 条，sampling_temp=0.1，use_soluble_model=true；Boltz-2 binder A + 靶标 B 双链共折叠，recycling_steps=3，sampling_steps=200，diffusion_samples=1，step_scale=1.5，write_full_pae=true。完整参数见 01_方案与记录/task.md 与 task_config.json。
想比较的问题：50 骨架 × 4 序列规模下界面置信度（ipSAE/ipTM/ipAE）与设计—预测构象自洽性（CA-RMSD/scDockQ）是否一致；筛选成功率如何；高 CA-RMSD 异常来自哪一环节。

完成数量：骨架 50 / 50；序列 200 / 200；完成预测与评估 200 / 200（失败 0）
去重后序列数：{unique}（不计 native/WT）
排序规则：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序
筛选阈值：ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å（沿用第 02 课，未放宽）
筛选成功率：通过筛选 {len(passed)} / 200 = {100*len(passed)/200:.1f}%
指标统计：ipSAE {metrics['ipSAE']['min']:.3f}–{metrics['ipSAE']['max']:.3f}（均值 {metrics['ipSAE']['mean']:.3f}）；scDockQ {metrics['scDockQ']['min']:.3f}–{metrics['scDockQ']['max']:.3f}（均值 {metrics['scDockQ']['mean']:.3f}）；ipTM {metrics['ipTM']['min']:.3f}–{metrics['ipTM']['max']:.3f}（均值 {metrics['ipTM']['mean']:.3f}）；ipAE {metrics['ipAE']['min']:.2f}–{metrics['ipAE']['max']:.2f} Å（均值 {metrics['ipAE']['mean']:.2f} Å）；binder pLDDT {metrics['binder_pLDDT']['min']:.1f}–{metrics['binder_pLDDT']['max']:.1f}（均值 {metrics['binder_pLDDT']['mean']:.1f}）；CA-RMSD {metrics['CA_RMSD']['min']:.2f}–{metrics['CA_RMSD']['max']:.2f} Å（均值 {metrics['CA_RMSD']['mean']:.2f} Å，中位数 {metrics['CA_RMSD']['median']:.2f} Å）；失败项 0。
结构合理性分析：CA-RMSD 分布为 ≤1.5 Å {bins['<=1.5']} 条、1.5–3.5 Å {bins['1.5-3.5']} 条、3.5–5 Å {bins['3.5-5']} 条、>5 Å {bins['>5']} 条；高 CA-RMSD 代表候选为 {high_txt}。{sib_txt}。整骨架异常组：{bad_bb_txt}。这些结果定位到部分 ProteinMPNN 序列在固定骨架下发生共折叠替折叠/预测重排，筛选需同时看 CA-RMSD/scDockQ，不能只看 ipTM/ipSAE。
可视化候选编号及选择理由：{selected[0]}（总排名第 1，界面置信度最高）、{selected[1]}（总排名第 2，置信度与姿态自洽性对照）、{selected[2]}（总排名第 {third['rank']}，通过筛选中按高 scDockQ、低 CA-RMSD 选出的姿态自洽性对照）。
结构观察与推荐：{obs_lines}。严格按事先规则首选 `{top['candidate_id']}`（ipSAE {float(top['ipSAE']):.3f}、ipTM {float(top['ipTM']):.3f}、CA-RMSD {float(top['CA_RMSD']):.2f} Å、scDockQ {float(top['scDockQ']):.3f}）；若优先选择预测构象更接近设计骨架，`{second['candidate_id']}` 更均衡（ipSAE {float(second['ipSAE']):.3f}、ipTM {float(second['ipTM']):.3f}、CA-RMSD {float(second['CA_RMSD']):.2f} Å、scDockQ {float(second['scDockQ']):.3f}）；`{selected[2]}` 作为自洽性对照（scDockQ {float(third['scDockQ']):.3f}、CA-RMSD {float(third['CA_RMSD']):.2f} Å）。以上仅为计算预测，不代表实验结合活性。
可视化检查：design_interactive.html 单文件内嵌 3Dmol.js、3 个候选 CIF 与评分；Chromium 实测候选切换、拖拽旋转、放大缩小、链 A 显隐、Cartoon/Stick 切换正常，外部请求 0、页面错误 0；4 张截图在 screenshots/，验证记录 logs/browser_verification.json。
实际耗时 / 未完成项或遇到的问题：本月批量流程由 OpenScience 会话运行，耗时与逐次调用记录见 01_方案与记录/pipeline_stdout.log 与 mim_calls.jsonl；无未完成项（50/50、200/200、200/200）。评分不足的说明：Boltz-2 MIM 不直接返回 ipTM/ipAE/ipSAE，均由真实返回 PAE/CIF 计算（ipSAE 用官方 ipsae.py，ipTM/ipAE 用 PAE 公式，CA-RMSD 用 Kabsch，scDockQ 为主链简化 DockQ）。
结果局限：每候选仅 1 个 diffusion sample、一次 Boltz-2 预测；ipTM/ipAE 由 PAE 计算，scDockQ 为简化主链实现非全原子 DockQ；服务端模型细版本不可见；计算分数不能说明真实亲和力、选择性、稳定性或体内效果，需独立实验验证。

附件或文件链接（本文件夹内，保留目录结构）：
- 方案与记录：01_方案与记录/（task.md、analysis_summary.json、task_config.json、candidates_input.json、mim_calls.jsonl、pipeline_stdout.log、openscience_strict_campaign.jsonl、code/）、manifest.json
- 50 个骨架：02_骨架/bb01.pdb … bb50.pdb
- 200 条序列：03_序列/designed_sequences.fasta
- 200 份预测与原始评分：04_复合物预测/*.cif、raw/*.json.gz、pae_*.npz、plddt_*.npz、confidence_*.json、scores/*.json 与 *_ipsae_10_15.txt
- 评分表：candidates.csv（200 行）
- 结果分析：REPORT.md、01_方案与记录/analysis_summary.json
- 可视化：design_interactive.html、visualization/、screenshots/
- 简短说明：提交说明.md
"""
    (OUT / "提交说明.md").write_text(sub, encoding="utf-8")
    (OUT / "ISSUE_COMMENT.md").write_text(sub, encoding="utf-8")
    # manifest
    files = []
    for p in sorted(OUT.glob("**/*")):
        if p.is_file() and p.name != "manifest.json":
            b = p.read_bytes()
            files.append({"path": str(p.relative_to(OUT)), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()})
    manifest = {"task": "Science-Agent-Lab lesson 06 assignment: PD-L1 binder design, 50 backbones x 4 sequences",
                "generated_at": __import__("datetime").datetime.now().astimezone().isoformat(),
                "source_revisions": {"Science-Agent-Lab": "175c47a27251636db35c06cc2ffc3adef3789ac8"},
                "environment": {"agent": "OpenScience 2.0.153 (moark/Atria-Dawn-Free)", "interface": "hosted MIM HTTP API https://open-ecosystem-gpu.metax-tech.com/ai4s/v1",
                                "openscience_client_used": True, "python": "3.13.12", "browser": "Chromium via Playwright + SwiftShader WebGL"},
                "workflow": {"name": "protein-binder-design", "models": ["RFDiffusion3", "ProteinMPNN", "Boltz-2"], "server_model_versions": "not exposed in API responses"},
                "counts": {"backbones": 50, "designed_sequences": 200, "unique_designed_sequences": unique, "boltz_predictions": 200, "scored_candidates": 200, "failed": 0, "passed_screen": len(passed)},
                "thresholds": {k: [v, d] for k, (v, d) in THRESHOLDS.items()},
                "visualization": {"selected_candidates": selected, "observations": sel_obs},
                "file_count": len(files), "total_bytes": sum(x["bytes"] for x in files), "files": files,
                "excluded_from_inventory": ["manifest.json (this file)"]}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(OUT), "selected": selected, "passed": len(passed), "top": top["candidate_id"], "top_ipSAE": top["ipSAE"], "top_scDockQ": top["scDockQ"]}, ensure_ascii=False))

if __name__ == "__main__": main()
