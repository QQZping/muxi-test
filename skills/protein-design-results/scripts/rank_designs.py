#!/usr/bin/env python3
"""Rank protein design scores from a CSV with data checks and traceable outputs.

Only uses Python standard library. Does not modify the input file.
"""
import argparse, csv, hashlib, math, sys
from pathlib import Path
from datetime import datetime

def parse_args():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--id-col", required=True)
    ap.add_argument("--score-col", required=True)
    ap.add_argument("--order", choices=["asc", "desc"], default="desc")
    ap.add_argument("--top-n", type=int, default=5)
    ap.add_argument("--out-dir", default="outputs")
    ap.add_argument("--check-only", action="store_true")
    return ap.parse_args()

def issue(rows, original_row, cid, itype, raw, action, detail):
    rows.append({"original_row": original_row, "id": cid, "issue_type": itype,
                 "raw_value": raw, "action": action, "detail": detail})

def md_escape(s):
    return str(s).replace("|", "\\|").replace("\n", " ")

def main():
    a = parse_args()
    if a.top_n < 1:
        sys.exit("ERROR: --top-n must be >= 1")
    p = Path(a.input)
    if not p.exists():
        sys.exit(f"ERROR: input not found: {p}")
    raw_bytes = p.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        sys.exit(f"ERROR: input is not valid UTF-8: {e}")
    reader = csv.DictReader(text.splitlines())
    if not reader.fieldnames:
        sys.exit("ERROR: input CSV has no header")
    fields = reader.fieldnames
    for col in (a.id_col, a.score_col):
        if col not in fields:
            sys.exit(f"ERROR: column {col!r} not found. Available columns: {', '.join(fields)}")
    rows = list(reader)
    if not rows:
        sys.exit("ERROR: input CSV has no data rows; refusing to report an empty ranking as success")

    issues = []
    seen = {}
    for idx, r in enumerate(rows, start=1):
        original_row = idx + 1  # Excel-style row number incl. header
        cid = (r.get(a.id_col) or "").strip()
        if not cid:
            issue(issues, original_row, cid, "missing_id", r.get(a.id_col, ""), "kept_with_flag",
                  f"candidate id column {a.id_col} is empty")
        else:
            if cid in seen:
                issue(issues, original_row, cid, "duplicate_id", cid, "kept_all_records",
                      f"first seen at row {seen[cid]}; all records kept, not deduplicated")
            else:
                seen[cid] = original_row

    valid = []
    excluded = []
    for idx, r in enumerate(rows, start=1):
        original_row = idx + 1
        cid = (r.get(a.id_col) or "").strip()
        raw = r.get(a.score_col)
        sval = "" if raw is None else str(raw).strip()
        val = None; problem = None
        if sval == "":
            problem = ("missing", "empty value in score column")
        else:
            try:
                v = float(sval)
                if not math.isfinite(v):
                    problem = ("non_finite", f"score is {sval} (NaN/Inf cannot be ranked)")
                else:
                    val = v
            except ValueError:
                problem = ("non_numeric", f"score {sval!r} cannot be parsed as a number")
        if problem:
            itype, detail = problem
            issue(issues, original_row, cid, itype, raw if raw is not None else "", "excluded_from_ranking", detail)
            excluded.append({"original_row": original_row, "id": cid, "raw": raw, "issue": itype})
        else:
            rec = dict(r)
            rec["original_row"] = original_row
            rec["_score_value"] = val
            valid.append(rec)

    n_total = len(rows); n_valid = len(valid); n_excluded = len(excluded)
    if n_valid == 0:
        print(f"ERROR: no valid numeric scores in column {a.score_col!r} ({n_total} rows, all excluded).", file=sys.stderr)
        for it in issues[:20]:
            print(f"  row {it['original_row']}: {it['issue_type']} ({it['detail']})", file=sys.stderr)
        sys.exit(3)

    # stable sort: tie -> original row order ascending regardless of direction
    # Python sort is stable, so pre-sort by original_row and sort by value only.
    valid.sort(key=lambda r: r["original_row"])
    valid.sort(key=lambda r: r["_score_value"], reverse=(a.order == "desc"))
    for i, r in enumerate(valid, start=1):
        r["rank"] = i

    summary = {
        "input": str(p.resolve()), "sha256": sha, "total_rows": n_total,
        "id_col": a.id_col, "score_col": a.score_col, "order": a.order,
        "valid": n_valid, "excluded": n_excluded,
        "duplicate_ids": sorted({it["id"] for it in issues if it["issue_type"] == "duplicate_id"}),
        "n_issues": len(issues),
    }
    print("INPUT CHECK")
    print(f"  file: {summary['input']}")
    print(f"  columns ({len(fields)}): {', '.join(fields)}")
    print(f"  rows: {n_total}; valid: {n_valid}; excluded: {n_excluded}; issues: {len(issues)}")
    if not a.check_only:
        out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
        orig_fields = [f for f in fields if f not in ("rank", "original_row")]
        out_fields = ["rank", "original_row"] + orig_fields
        def write_csv(path, recs):
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=out_fields, extrasaction="ignore")
                w.writeheader()
                for r in recs: w.writerow(r)
        write_csv(out / "ranked_candidates.csv", valid)
        top = valid[:min(a.top_n, n_valid)]
        write_csv(out / "top_candidates.csv", top)
        with open(out / "data_issues.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["original_row", "id", "issue_type", "raw_value", "action", "detail"])
            w.writeheader()
            for it in issues: w.writerow(it)
        # SUMMARY.md
        L = []
        L.append("# 蛋白设计评分表整理结果（SUMMARY）\n")
        L.append(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        L.append(f"- 输入文件：`{p.name}`（SHA-256 `{sha}`）")
        L.append(f"- 候选标识列：`{a.id_col}`；排序评分列：`{a.score_col}`；排序方向：**{a.order}**（{'数值越大越靠前' if a.order=='desc' else '数值越小越靠前'}）")
        L.append(f"- 总记录数：**{n_total}**；有效参与排名：**{n_valid}**；被排除：**{n_excluded}**")
        L.append(f"- 异常记录数：**{len(issues)}**（重复候选编号 {len(summary['duplicate_ids'])} 个：{', '.join(summary['duplicate_ids']) or '无'}）")
        L.append(f"- 并列处理：评分相同时保留原表行序（`original_row` 升序）；导出 Top-N：{a.top_n}（实际导出 {len(top)} 条）\n")
        L.append("## Top 候选\n")
        L.append(f"| 排名 | 候选 | {a.score_col} | 原始行号 |")
        L.append("| --- | --- | --- | --- |")
        for r in top:
            L.append(f"| {r['rank']} | {md_escape(r.get(a.id_col,''))} | {r['_score_value']} | {r['original_row']} |")
        L.append("\n## 数据问题与处理\n")
        if issues:
            for it in issues:
                L.append(f"- 第 {it['original_row']} 行（{it['id'] or '无编号'}）：`{it['issue_type']}`，原始值 `{it['raw_value']}` → {it['action']}（{it['detail']}）")
        else:
            L.append("- 未发现空值、非数值、无穷值或重复候选编号；全部记录参与排名。`data_issues.csv` 仅含表头。")
        L.append("\n## 输出文件\n")
        L.append("- `ranked_candidates.csv`：全部有效记录，含 `rank`、`original_row` 与原始字段")
        L.append(f"- `top_candidates.csv`：前 {a.top_n} 个有效候选（不足时导出全部有效记录）")
        L.append("- `data_issues.csv`：异常记录（无异常时仅表头）")
        L.append("- `SUMMARY.md`：本说明\n")
        L.append("## 限制\n")
        L.append("- 排名只反映指定评分列按指定方向的大小顺序，不代表实验结合能力、结构质量或设计成功率。")
        L.append("- 缺失或非法评分被排除而未填补；如需多指标综合排序，请另行明确规则后用对应评分列重跑。")
        L.append("- 原始输入文件未被修改。")
        (out / "SUMMARY.md").write_text("\n".join(L) + "\n", encoding="utf-8")
        print("OUTPUTS")
        for f in ("ranked_candidates.csv", "top_candidates.csv", "data_issues.csv", "SUMMARY.md"):
            print(f"  {out / f}")
        print("TOP CANDIDATES")
        for r in top:
            print(f"  #{r['rank']} {r.get(a.id_col)} {a.score_col}={r['_score_value']} (original_row={r['original_row']})")
    else:
        print("CHECK ONLY: no files written")

if __name__ == "__main__":
    main()
