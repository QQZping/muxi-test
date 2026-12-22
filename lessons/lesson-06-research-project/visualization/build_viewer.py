#!/usr/bin/env python3
"""Build a self-contained offline viewer for selected lesson-6 candidates."""
import argparse
import csv
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE / "3dmol.min.js"
TEMPLATE = HERE / "viewer.html.template"


def js_json(value):
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--ids", required=True, help="comma-separated candidate IDs")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    if len(ids) < 3:
        raise SystemExit("at least three candidates are required")
    rows = {r["candidate_id"]: r for r in csv.DictReader(Path(args.candidates).open())}
    missing = [x for x in ids if x not in rows]
    if missing:
        raise SystemExit(f"candidate IDs missing from CSV: {missing}")
    root = Path(args.candidates).resolve().parent
    payload = []
    for cid in ids:
        r = rows[cid]
        cif_path = (root / r["complex_cif"]).resolve()
        if not cif_path.exists():
            raise SystemExit(f"missing CIF: {cif_path}")
        item = {"id": cid, "cif": cif_path.read_text(), "rank": int(r["rank"]),
                "backbone": r["backbone_id"], "sequence": r["binder_sequence"],
                "binder_length": int(r["binder_length"]), "metrics": {}}
        for key in ("ipSAE", "scDockQ", "ipTM", "ipAE", "binder_pLDDT", "complex_confidence", "CA_RMSD"):
            item["metrics"][key] = float(r[key]) if r[key] else None
        payload.append(item)
    page = TEMPLATE.read_text().replace("__LIB__", LIB.read_text()).replace("__DATA_JSON__", js_json(payload))
    out = Path(args.out)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(page)
    tmp.replace(out)
    print(json.dumps({"html": str(out.resolve()), "candidates": ids, "bytes": out.stat().st_size}, indent=2))


if __name__ == "__main__":
    main()
