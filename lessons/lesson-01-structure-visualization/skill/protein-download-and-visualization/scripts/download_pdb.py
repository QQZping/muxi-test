#!/usr/bin/env python3
"""Download a legacy PDB structure from RCSB with validation and safe writes.

Usage:
  python download_pdb.py --pdb-id 5O45 --out outputs/5O45.pdb [--overwrite]
Exit code 0 on success; non-zero with a clear message on failure.
"""
import argparse, json, os, re, sys, time, urllib.error, urllib.request
from pathlib import Path


def validate_pdb_text(text: str, pdb_id: str):
    lines = text.splitlines()
    atoms = [l for l in lines if l.startswith(("ATOM  ", "HETATM"))]
    if not atoms:
        raise ValueError("response contains no ATOM/HETATM records (not a valid PDB file)")
    header = next((l for l in lines if l.startswith("HEADER")), "")
    head_id = header[62:66].strip().upper() if len(header) >= 66 else ""
    if head_id and head_id != pdb_id.upper():
        raise ValueError(f"HEADER PDB id {head_id!r} does not match requested {pdb_id!r}")
    chains = {}
    for l in atoms:
        chains[l[21]] = chains.get(l[21], 0) + 1
    title = " ".join(l[10:80].strip() for l in lines if l.startswith("TITLE"))
    return {
        "pdb_id": pdb_id.upper(), "header_id": head_id or None, "title": title.strip(),
        "atom_hetatm_records": len(atoms), "chains": dict(sorted(chains.items())),
    }


def download(pdb_id: str, url: str, timeout: int = 45, retries: int = 3) -> bytes:
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "protein-download-and-visualization/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status}")
                data = resp.read()
            if not data.strip():
                raise RuntimeError("empty response body")
            return data
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < retries:
                time.sleep(2 * attempt)
    raise RuntimeError(f"download failed after {retries} attempts: {last}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdb-id", required=True, help="4-character PDB ID, e.g. 5O45")
    ap.add_argument("--out", required=True, help="output .pdb path")
    ap.add_argument("--url-template", default="https://files.rcsb.org/download/{id}.pdb")
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()
    pdb_id = a.pdb_id.strip().upper()
    if not re.fullmatch(r"[0-9A-Z]{4}", pdb_id):
        sys.exit(f"invalid PDB ID: {pdb_id!r} (expected 4 alphanumeric characters)")
    out = Path(a.out)
    if out.exists() and not a.overwrite:
        sys.exit(f"output already exists: {out} (use --overwrite or choose another name)")
    try:
        data = download(pdb_id, a.url_template.format(id=pdb_id))
        text = data.decode("utf-8", errors="replace")
        meta = validate_pdb_text(text, pdb_id)
    except Exception as exc:
        sys.exit(f"ERROR: {exc}")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, out)
    meta["output"] = str(out.resolve()); meta["bytes"] = len(data)
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
