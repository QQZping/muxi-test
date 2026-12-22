#!/usr/bin/env python3
"""Build a self-contained offline interactive 3D viewer HTML from a PDB file.

Embeds the PDB coordinates, metadata and 3Dmol.js library inline so the HTML
works from file:// without network access.

Usage:
  python build_viewer.py --pdb outputs/5O45.pdb --out outputs/5O45_interactive.html [--overwrite]
"""
import argparse, datetime, html, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
LIB = SKILL_DIR / "assets" / "3dmol.min.js"
TEMPLATE = SKILL_DIR / "templates" / "viewer.html.template"


def inspect_pdb(pdb_path: Path):
    text = pdb_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    atoms = [l for l in lines if l.startswith(("ATOM  ", "HETATM"))]
    if not atoms:
        raise ValueError("PDB file has no ATOM/HETATM records")
    header = next((l for l in lines if l.startswith("HEADER")), "")
    pdb_id = (header[62:66].strip() if len(header) >= 66 else "") or pdb_path.stem.split("_")[0]
    pdb_id = pdb_id.upper()
    if not re.fullmatch(r"[0-9A-Z]{4}", pdb_id):
        raise ValueError(f"cannot determine a 4-character PDB ID (got {pdb_id!r}); rename file or use --pdb-id")
    title = " ".join(l[10:80].strip() for l in lines if l.startswith("TITLE")).strip()
    if not title:
        title = pdb_id + " structure"
    return text, pdb_id, title, len(atoms)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdb", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pdb-id", default=None, help="override PDB ID if HEADER/filename lacks it")
    ap.add_argument("--title", default=None)
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()
    pdb_path = Path(a.pdb); out_path = Path(a.out)
    if not pdb_path.exists():
        sys.exit(f"ERROR: input PDB not found: {pdb_path}")
    if out_path.exists() and not a.overwrite:
        sys.exit(f"ERROR: output already exists: {out_path} (use --overwrite or another name)")
    if not LIB.exists() or not TEMPLATE.exists():
        sys.exit(f"ERROR: skill assets missing: {LIB} / {TEMPLATE}")
    text, pdb_id, title, n_atoms = inspect_pdb(pdb_path)
    if a.pdb_id: pdb_id = a.pdb_id.upper()
    if a.title: title = a.title
    lib = LIB.read_text(encoding="utf-8")
    if "</script" in lib.lower():
        sys.exit("ERROR: embedded library contains </script>; cannot inline safely")
    meta = {
        "pdb_id": pdb_id, "title": title, "source_file": pdb_path.name,
        "atom_hetatm_records": n_atoms,
        "created": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "generator": "protein-download-and-visualization/build_viewer.py",
    }
    def js_json(obj):
        return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    tpl = TEMPLATE.read_text(encoding="utf-8")
    page = (tpl.replace("__PAGE_TITLE__", html.escape(f"{pdb_id} · {title}"))
               .replace("__LIB__", lib)
               .replace("__PDB_JSON__", js_json(text))
               .replace("__META_JSON__", js_json(meta)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp.write_text(page, encoding="utf-8")
    tmp.replace(out_path)
    print(json.dumps({"html": str(out_path.resolve()), "pdb_id": pdb_id, "title": title,
                      "records": n_atoms, "bytes": out_path.stat().st_size}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
