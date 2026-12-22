#!/usr/bin/env python3
"""Validate the Science-Agent-Lab AI4S portfolio repository.

Checks artifact counts, score tables, eval evidence, manifest hashes and
privacy for the six lesson folders under ``lessons/``.
Exit code 0 when every check passes.
"""
import csv, glob, hashlib, json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LESSONS = ROOT / "lessons"
issues = []
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        issues.append(msg)


def rows(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig")))


# ---- lesson 01 -------------------------------------------------------------
d = LESSONS / "lesson-01-structure-visualization"
for pid in ["5O45", "1TNF"]:
    ok((d / f"outputs/{pid}.pdb").exists(), f"01 missing {pid}.pdb")
    ok((d / f"outputs/{pid}_interactive.html").exists(), f"01 missing {pid} html")
    ok((d / f"screenshots/{pid}_render.png").stat().st_size > 50000, f"01 small screenshot {pid}")
    v = json.load(open(d / f"logs/verify_{pid}.json"))
    ok(v["id_match"] and v["canvas"] == 1 and v["rotate_changed"] and v["chain_toggle_changed"]
       and v["rep_switch"] and not v["external_requests"] and not v["page_errors"],
       f"01 verify failed {pid}")
for pid in ["6M0J", "3DI3", "1WWW", "1BJ1"]:
    ok((d / f"outputs/optional/{pid}.pdb").exists()
       and (d / f"outputs/optional/{pid}_interactive.html").exists(), f"01 optional {pid} missing")
    v = json.load(open(d / f"logs/optional/verify_{pid}.json"))
    ok(v["id_match"] and not v["external_requests"] and not v["page_errors"], f"01 optional verify {pid}")
ok(len(glob.glob(str(d / "screenshots/*.png"))) >= 10, "01 screenshots <10")
ok((d / "skill/protein-download-and-visualization/SKILL.md").exists()
   and (d / "skill/pdb-interface-profiler/SKILL.md").exists(), "01 skills missing")
ok((d / "extension/5O45_A_B/5O45_A_B_summary.json").exists()
   and (d / "extension/1TNF_A_C/1TNF_A_C_summary.json").exists(), "01 extension outputs missing")
ok((ROOT / "skills/protein-download-and-visualization/SKILL.md").exists()
   and (ROOT / "skills/pdb-interface-profiler/SKILL.md").exists(), "top-level 01 skills missing")

# ---- lesson 02 -------------------------------------------------------------
d = LESSONS / "lesson-02-model-services"
ok(len(glob.glob(str(d / "01_RFDiffusion3_结构设计/backbones/*.pdb"))) == 10, "02 backbone count")
ok(len([l for l in open(d / "02_ProteinMPNN_序列设计/designed_sequences.fasta") if l.startswith(">")]) == 50,
   "02 fasta count")
r = rows(d / "scores.csv")
ok(len(r) == 50 and all("ipSAE" in x and "scDockQ" in x and x["status"] == "ok" for x in r), "02 scores")
ok(len(glob.glob(str(d / "03_Boltz2_共折叠与打分/complexes/*.cif"))) == 50, "02 cif count")
for f in ["04_最佳设计/best_design.cif", "04_最佳设计/selection_reason.md",
          "05_运行记录/openscience_strict_campaign_transcript.md",
          "05_运行记录/mim_calls.jsonl"]:
    ok((d / f).exists(), f"02 missing {f}")
ok(len(glob.glob(str(d / "03_Boltz2_共折叠与打分/raw_responses/*.json.gz"))) == 50
   and len(glob.glob(str(d / "03_Boltz2_共折叠与打分/scores/*.json"))) == 50, "02 raw/scores count")
ok(all((d / x["complex_cif"]).exists() and (d / x["backbone_pdb"]).exists() for x in r), "02 score paths")
ok((d / "04_最佳设计/best_design.cif").read_bytes()
   == (d / f"03_Boltz2_共折叠与打分/complexes/{r[0]['candidate_id']}.cif").read_bytes(), "02 best cif matches rank1")
ok(sum(1 for _ in open(d / "05_运行记录/mim_calls.jsonl")) == 70, "02 70 mim calls")

# ---- lesson 03 -------------------------------------------------------------
d = LESSONS / "lesson-03-inference-optimization"
for sub in ["优化前", "优化后"]:
    for f, sz in [("profile-01.txt", 1000000), ("trace-01.json.gz", 10000000),
                  ("run.log", 500), ("perfetto_trace.png", 50000)]:
        p = d / sub / f
        ok(p.exists() and p.stat().st_size > sz, f"03 {sub}/{f}")
b = (d / "优化前/profile-01.txt").read_text(errors="ignore")
a = (d / "优化后/profile-01.txt").read_text(errors="ignore")
logb = (d / "优化前/run.log").read_text(errors="ignore")
loga = (d / "优化后/run.log").read_text(errors="ignore")
ok("none captured" in b and "cuEquivariance=False" in logb, "03 baseline markers")
ok("_triangle_attention_bf16_key_mask_kernel" in a and "none captured" not in a, "03 triton kernels")
ok("Mean model E2E: 16556.983 ms; median: 16557.384 ms" in logb, "03 base means")
ok("Mean model E2E: 7548.002 ms; median: 7547.923 ms" in loga, "03 opt means")
ok("(mcEquivariance, Triton only)" in loga and "falling back to native PyTorch" not in loga, "03 cueq marker")

# ---- lesson 04 -------------------------------------------------------------
d = LESSONS / "lesson-04-ai4s-skills"
ok((d / "skill/protein-design-results/SKILL.md").exists()
   and (d / "skill/top-candidate-recheck/SKILL.md").exists(), "04 skills")
for f in ["outputs/skill01_protein-design-results/ranked_candidates.csv",
          "outputs/skill01_protein-design-results/top_candidates.csv",
          "outputs/skill01_protein-design-results/SUMMARY.md",
          "outputs/skill02_top-candidate-recheck/recheck_scores.csv",
          "outputs/skill02_top-candidate-recheck/summary.md"]:
    ok((d / f).exists(), f"04 missing {f}")
ok(len(rows(d / "outputs/skill01_protein-design-results/ranked_candidates.csv")) == 50, "04 ranked rows")
rr = rows(d / "outputs/skill02_top-candidate-recheck/recheck_scores.csv")
ok(len(rr) == 3 and all(x["status"] == "ok" and x["recheck_ipSAE"] for x in rr), "04 recheck rows")
ok(len(glob.glob(str(d / "outputs/skill02_top-candidate-recheck/cif/*.cif"))) == 3
   and len(glob.glob(str(d / "outputs/skill02_top-candidate-recheck/raw/*.json.gz"))) == 3, "04 cif/raw count")
ok(json.loads(open(d / "outputs/skill02_top-candidate-recheck/calls.jsonl").readline())["http"] == 200,
   "04 call status")
ok((ROOT / "skills/protein-design-results/SKILL.md").exists()
   and (ROOT / "skills/top-candidate-recheck/SKILL.md").exists(), "top-level 04 skills missing")

# ---- lesson 05 -------------------------------------------------------------
d = LESSONS / "lesson-05-molecular-dynamics"
for f in ["logs/01_make.txt", "logs/02_run_v1.txt", "logs/03_run_v2.txt",
          "logs/04_run_v3.txt", "logs/05_run_all_summary.txt", "logs/00_env_check.txt"]:
    ok((d / f).exists(), f"05 missing {f}")
s = (d / "logs/05_run_all_summary.txt").read_text()
ok(s.count("校验: 通过") >= 3 and "平均 398.1" in s and "16.127" in s, "05 level1 numbers")
q = d / "logs/qa_rerun_20261222"
for f in ["01_orig_v1.txt", "02_orig_v2.txt", "03_orig_v3.txt", "05_opt2_v2.txt", "07_opt3_v3.txt"]:
    ok((q / f).exists() and "校验: 通过" in (q / f).read_text(), f"05 qa {f}")
ok("20.652" in (q / "02_orig_v2.txt").read_text() and "10.230" in (q / "05_opt2_v2.txt").read_text(),
   "05 level2 numbers")
ok("66495" in (q / "03_orig_v3.txt").read_text() and "31310" in (q / "07_opt3_v3.txt").read_text()
   and "1.347" in (q / "03_orig_v3.txt").read_text() and "0.695" in (q / "07_opt3_v3.txt").read_text(),
   "05 level3 numbers")
ok((d / "patches/level2_nb_v2.patch").stat().st_size > 5000
   and (d / "patches/level3_nb_v3.patch").stat().st_size > 1000, "05 patches")

# ---- lesson 06 -------------------------------------------------------------
d = LESSONS / "lesson-06-research-project"
ok(len(glob.glob(str(d / "02_骨架/bb*.pdb"))) == 50, "06 bb count")
ok(len([l for l in open(d / "03_序列/designed_sequences.fasta") if l.startswith(">")]) == 200, "06 fasta count")
r = rows(d / "candidates.csv")
ok(len(r) == 200 and all(x["status"] == "ok" for x in r) and all(x["ipSAE"] and x["scDockQ"] for x in r),
   "06 candidates")
ok(len(glob.glob(str(d / "04_复合物预测/*.cif"))) == 200
   and len(glob.glob(str(d / "04_复合物预测/raw/*.json.gz"))) == 200, "06 pred count")
ok(len(glob.glob(str(d / "screenshots/*.png"))) == 4, "06 screenshots")
ok(all(x in (d / "design_interactive.html").read_text(errors="ignore")
       for x in ["bb22_s2", "bb18_s1", "bb13_s1"]), "06 html candidates")
m = json.load(open(d / "manifest.json"))
bad = []
for x in m["files"]:
    p = d / x["path"]
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != x["sha256"] or p.stat().st_size != x["bytes"]:
        bad.append(x["path"])
ok(not bad, f"06 manifest mismatch {bad[:3]}")

# ---- portfolio docs / privacy ---------------------------------------------
for f in ["README.md", "LICENSE", "docs/index.html", "docs/assets/banner.svg", "docs/assets/pipeline.svg",
          "tools/jsonl_to_md.py", "tools/render_session_png.py", "tools/html_to_png.py"]:
    ok((ROOT / f).exists() and (ROOT / f).stat().st_size > 200, f"portfolio missing/small {f}")
# Generic credential patterns only; never hard-code real secrets here.
pat = (r'MOARK_API_KEY|sshpass\s+-p|Authorization:\s*Bearer\s+[A-Za-z0-9]{16,}|/home/[a-z]{3,}/'
       r'|root\+vm-[A-Za-z0-9]{8,}|password\s*[=:]\s*["'"'"'][^"'"'"']{4,}')
out = subprocess.run(["grep", "-RIlE", "--exclude=*.gz", "--exclude=*.png", "--exclude=*.npz",
                      "--exclude=*.cif", "--exclude=*.pdb", "--exclude=validate_deliverables.py", pat,
                      str(LESSONS), str(ROOT / "skills"), str(ROOT / "tools"), str(ROOT / "docs"),
                      str(ROOT / "README.md")], capture_output=True, text=True)
ok(out.stdout.strip() == "", f"privacy leak: {out.stdout[:200]}")

print(json.dumps({"checks": checks, "issues": issues}, ensure_ascii=False, indent=2))
sys.exit(1 if issues else 0)
