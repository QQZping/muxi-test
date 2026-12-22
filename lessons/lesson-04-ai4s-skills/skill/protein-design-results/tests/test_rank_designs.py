#!/usr/bin/env python3
"""Edge-case test for rank_designs.py using a synthetic dirty table (stdlib only)."""
import csv, subprocess, sys, tempfile
from pathlib import Path
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "rank_designs.py"
rows = [
    ["cand_id", "ipSAE", "note"],
    ["c1", "0.50", "ok"],
    ["c2", "", "missing"],
    ["c3", "abc", "non numeric"],
    ["c4", "Inf", "infinite"],
    ["c5", "0.70", "ok"],
    ["c1", "0.60", "duplicate id"],
    ["c6", "0.70", "tie with c5"],
    ["", "0.40", "missing id"],
]
def run(inp, out, order="desc", top=3):
    return subprocess.run([sys.executable, str(SCRIPT), "--input", str(inp), "--id-col", "cand_id",
                           "--score-col", "ipSAE", "--order", order, "--top-n", str(top),
                           "--out-dir", str(out)], capture_output=True, text=True)
with tempfile.TemporaryDirectory() as td:
    td = Path(td); inp = td / "dirty.csv"; out = td / "out"
    with open(inp, "w", newline="") as fh:
        csv.writer(fh).writerows(rows)
    r = run(inp, out); assert r.returncode == 0, r.stderr
    ranked = list(csv.DictReader(open(out / "ranked_candidates.csv")))
    assert [x["cand_id"] for x in ranked][:4] == ["c5", "c6", "c1", "c1"], ranked
    assert [x["rank"] for x in ranked] == ["1", "2", "3", "4", "5"]
    # tie c5 row2 before c6 row8 (original order); duplicate c1 both kept
    assert ranked[0]["original_row"] == "6" and ranked[1]["original_row"] == "8"
    top = list(csv.DictReader(open(out / "top_candidates.csv"))); assert len(top) == 3
    issues = list(csv.DictReader(open(out / "data_issues.csv")))
    types = sorted(x["issue_type"] for x in issues)
    assert types == ["duplicate_id", "missing", "missing_id", "non_finite", "non_numeric"], types
    # ascending
    r = run(inp, td / "out_asc", order="asc", top=2); assert r.returncode == 0
    ranked = list(csv.DictReader(open(td / "out_asc" / "ranked_candidates.csv")))
    assert ranked[0]["cand_id"] == "" and float(ranked[0]["ipSAE"]) == 0.4 and ranked[1]["cand_id"] == "c1"
    # all invalid -> non-zero, no outputs
    bad = td / "bad.csv"; bad.write_text("cand_id,ipSAE\nx,\ny,NaN\n")
    r = run(bad, td / "out_bad"); assert r.returncode != 0 and not (td / "out_bad").exists()
    # missing column -> non-zero
    r = subprocess.run([sys.executable, str(SCRIPT), "--input", str(inp), "--id-col", "cand_id",
                        "--score-col", "nope", "--out-dir", str(td / "o2")], capture_output=True, text=True)
    assert r.returncode != 0 and "not found" in r.stderr
print("ALL TESTS PASSED")
