#!/usr/bin/env python3
"""Profile protein/peptide/ligand interfaces from a PDB file (stdlib only).

Given a PDB file, a receptor chain ID and one or more partner chain IDs, find all
heavy-atom contacts within a cutoff, summarise interface residues and polar /
salt-bridge geometry, and optionally emit a self-contained offline 3Dmol HTML.
"""
import argparse, csv, json, math, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
WATER = {"HOH", "WAT", "DOD"}
AA3 = {"ALA","ARG","ASN","ASP","CYS","GLN","GLU","GLY","HIS","ILE","LEU","LYS","MET",
       "PHE","PRO","SER","THR","TRP","TYR","VAL","MSE"}
ACIDIC = {"ASP": {"OD1","OD2"}, "GLU": {"OE1","OE2"}}
BASIC = {"LYS": {"NZ"}, "ARG": {"NH1","NH2","NE"}, "HIS": {"ND1","ND2","NE2"}}


def parse_pdb(path):
    atoms = []
    for line in Path(path).read_text(errors="replace").splitlines():
        if not line.startswith(("ATOM  ", "HETATM")):
            continue
        alt = line[16]
        if alt not in (" ", "A", "1", "."):
            continue
        resn = line[17:20].strip()
        if resn in WATER:
            continue
        name = line[12:16].strip()
        chain = line[21].strip() or "-"
        resi = line[22:27].strip()
        el = line[76:78].strip().upper() if len(line) >= 78 else ""
        if not el:
            el = next((c for c in name if c.isalpha()), "C")
        if el in ("H", "D"):
            continue
        try:
            x, y, z = float(line[30:38]), float(line[38:46]), float(line[46:54])
        except ValueError:
            continue
        atoms.append({"record": line[:6].strip(), "chain": chain, "resi": resi, "resn": resn,
                      "name": name, "elem": el, "xyz": (x, y, z),
                      "het": line.startswith("HETATM")})
    if not atoms:
        raise ValueError("no heavy atoms found in PDB (after removing altLoc/H/water)")
    return atoms


def split_chains(atoms):
    chains = {}
    for a in atoms:
        chains.setdefault(a["chain"], []).append(a)
    return chains


def chain_residues(atoms):
    seen = {}
    for a in atoms:
        key = (a["resi"], a["resn"])
        seen.setdefault(key, {"resi": a["resi"], "resn": a["resn"], "het": a["het"]})
    return list(seen.values())


def dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def is_polar(a):
    return a["elem"] in ("N", "O")


def is_salt_pair(a, b):
    return ((a["resn"] in ACIDIC and a["name"] in ACIDIC[a["resn"]] and
             b["resn"] in BASIC and b["name"] in BASIC[b["resn"]]) or
            (b["resn"] in ACIDIC and b["name"] in ACIDIC[b["resn"]] and
             a["resn"] in BASIC and a["name"] in BASIC[a["resn"]]))


def profile(atoms, receptor, partner, cutoff):
    by_chain = split_chains(atoms)
    missing = [c for c in [receptor] + partner if c not in by_chain]
    if missing:
        raise ValueError(f"chain(s) not found: {missing}; available: {sorted(by_chain)}")
    r_atoms = by_chain[receptor]
    p_atoms = [a for c in partner for a in by_chain[c]]
    # spatial hash grid on partner atoms for speed
    cell = max(cutoff, 1.0)
    grid = {}
    for idx, a in enumerate(p_atoms):
        key = tuple(int(math.floor(v / cell)) for v in a["xyz"])
        grid.setdefault(key, []).append(idx)
    pair_best = {}  # (rkey, pkey) -> best contact dict
    polar_pairs = 0
    salt_pairs = 0
    for ra in r_atoms:
        rk = (ra["chain"], ra["resi"], ra["resn"])
        cx, cy, cz = (int(math.floor(v / cell)) for v in ra["xyz"])
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for pi in grid.get((cx + dx, cy + dy, cz + dz), ()):
                        pa = p_atoms[pi]
                        d = dist(ra["xyz"], pa["xyz"])
                        if d > cutoff:
                            continue
                        pk = (pa["chain"], pa["resi"], pa["resn"])
                        key = (rk, pk)
                        rec = pair_best.get(key)
                        if rec is None:
                            rec = {"receptor_chain": ra["chain"], "receptor_resi": ra["resi"],
                                   "receptor_resn": ra["resn"], "partner_chain": pa["chain"],
                                   "partner_resi": pa["resi"], "partner_resn": pa["resn"],
                                   "min_distance": d, "contact_atoms": 0, "min_atom_pair": f"{ra['name']}-{pa['name']}",
                                   "polar": False, "salt_bridge": False, "is_het_partner": pa["het"]}
                            pair_best[key] = rec
                        rec["contact_atoms"] += 1
                        if d < rec["min_distance"]:
                            rec["min_distance"] = d
                            rec["min_atom_pair"] = f"{ra['name']}-{pa['name']}"
                        if is_polar(ra) and is_polar(pa) and d <= 3.5:
                            rec["polar"] = True
                        if d <= 4.0 and is_salt_pair(ra, pa):
                            rec["salt_bridge"] = True
    contacts = sorted(pair_best.values(), key=lambda x: x["min_distance"])
    polar_pairs = sum(1 for c in contacts if c["polar"])
    salt_pairs = sum(1 for c in contacts if c["salt_bridge"])
    # per-residue interface maps
    r_res = {}
    p_res = {}
    for c in contacts:
        rk = (c["receptor_chain"], c["receptor_resi"], c["receptor_resn"])
        pk = (c["partner_chain"], c["partner_resi"], c["partner_resn"])
        rr = r_res.setdefault(rk, {"chain": rk[0], "resi": rk[1], "resn": rk[2], "side": "receptor",
                                   "contacts": 0, "min_distance": 99.0, "polar": False, "salt_bridge": False, "het": False})
        pp = p_res.setdefault(pk, {"chain": pk[0], "resi": pk[1], "resn": pk[2], "side": "partner",
                                   "contacts": 0, "min_distance": 99.0, "polar": False, "salt_bridge": False,
                                   "het": c["is_het_partner"]})
        for x in (rr, pp):
            x["contacts"] += 1
            x["min_distance"] = min(x["min_distance"], c["min_distance"])
            x["polar"] = x["polar"] or c["polar"]
            x["salt_bridge"] = x["salt_bridge"] or c["salt_bridge"]
    res_list = sorted(list(r_res.values()) + list(p_res.values()),
                      key=lambda x: (0 if x["side"] == "receptor" else 1, -x["contacts"], float(x["resi"])))
    # interface centroid (mean of contact atom midpoint approximated by residue coordinates)
    r_xyz = [a["xyz"] for a in r_atoms if (a["chain"], a["resi"], a["resn"]) in r_res]
    p_xyz = [a["xyz"] for a in p_atoms if (a["chain"], a["resi"], a["resn"]) in p_res]
    all_xyz = r_xyz + p_xyz
    centroid = [round(sum(v[i] for v in all_xyz) / len(all_xyz), 2) for i in range(3)] if all_xyz else None
    summary = {
        "receptor_chain": receptor, "partner_chains": partner, "cutoff_angstrom": cutoff,
        "receptor_heavy_atoms": len(r_atoms), "partner_heavy_atoms": len(p_atoms),
        "receptor_residues_total": len(chain_residues(r_atoms)),
        "partner_residues_total": len(chain_residues(p_atoms)),
        "contact_pairs": len(contacts),
        "receptor_interface_residues": len(r_res),
        "partner_interface_residues": len(p_res),
        "interface_centroid": centroid,
        "min_contact_distance": round(contacts[0]["min_distance"], 3) if contacts else None,
        "polar_pairs_le_3.5A": polar_pairs,
        "salt_bridge_pairs_le_4.0A": salt_pairs,
        "chains_available": {c: {"atoms": len(v), "residues": len(chain_residues(v))} for c, v in sorted(by_chain.items())},
        "residues": res_list,
    }
    return summary, contacts


def parse_resi(s):
    try:
        return int(s)
    except ValueError:
        return s


def write_outputs(pdb_path, summary, contacts, out_dir, prefix, no_html=False):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    with open(out / f"{prefix}_contacts.csv", "w", newline="", encoding="utf-8") as f:
        cols = ["receptor_chain","receptor_resi","receptor_resn","partner_chain","partner_resi",
                "partner_resn","min_distance","contact_atoms","min_atom_pair","polar","salt_bridge","is_het_partner"]
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for c in contacts:
            row = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in c.items()}
            w.writerow(row)
    with open(out / f"{prefix}_residues.csv", "w", newline="", encoding="utf-8") as f:
        cols = ["side","chain","resi","resn","contacts","min_distance","polar","salt_bridge","het"]
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
        for r in summary["residues"]:
            row = dict(r); row["min_distance"] = round(row["min_distance"], 3); w.writerow(row)
    (out / f"{prefix}_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    # Markdown report
    def residue_lines(side):
        rows = [r for r in summary["residues"] if r["side"] == side]
        return "\n".join(f"| {r['chain']}:{r['resn']}{r['resi']} | {r['contacts']} | {r['min_distance']:.2f} | "
                         f"{'是' if r['polar'] else '否'} | {'是' if r['salt_bridge'] else '否'} |"
                         for r in rows) or "| — | — | — | — | — |"
    pdb_id = Path(pdb_path).stem.split("_")[0]
    md = f"""# 界面残基分析报告：{pdb_id}

- 输入：`{Path(pdb_path).name}`；受体链 `{summary['receptor_chain']}`；伙伴链 `{','.join(summary['partner_chains'])}`；重原子距离阈值 {summary['cutoff_angstrom']} Å
- 链信息：{json.dumps(summary['chains_available'], ensure_ascii=False)}
- 接触残基对：**{summary['contact_pairs']}**；受体界面残基 **{summary['receptor_interface_residues']}** 个；伙伴界面残基 **{summary['partner_interface_residues']}** 个
- 最近重原子距离：{summary['min_contact_distance']} Å；界面几何中心：{summary['interface_centroid']}
- 极性接触（N/O–N/O ≤ 3.5 Å）：{summary['polar_pairs_le_3.5A']} 对；盐桥几何（Asp/Glu–Lys/Arg/His ≤ 4.0 Å）：{summary['salt_bridge_pairs_le_4.0A']} 对

## 受体链 {summary['receptor_chain']} 界面残基

| 残基 | 接触残基数 | 最近距离 (Å) | 极性接触 | 盐桥 |
|---|---:|---:|---|---|
{residue_lines('receptor')}

## 伙伴链 {','.join(summary['partner_chains'])} 界面残基

| 残基 | 接触残基数 | 最近距离 (Å) | 极性接触 | 盐桥 |
|---|---:|---:|---|---|
{residue_lines('partner')}

## 方法与限制

- 仅使用 PDB 中 altLoc 空白/A 的重原子（忽略 H 与水），以重原子距离 ≤ {summary['cutoff_angstrom']} Å 定义接触；残基归属按 PDB 作者编号（含插入码）。
- “极性接触”和“盐桥”是基于原子元素与残基类型的几何近似，不等同于氢键能量或真实盐桥；不计算 SASA、B 因子变化、结合自由能。
- 该分析用于筛选与结构观察，不替代实验亲和力或功能验证。
"""
    (out / f"{prefix}_report.md").write_text(md, encoding="utf-8")
    html_path = None
    if not no_html:
        tpl = (SKILL / "templates" / "interface.html.template").read_text(encoding="utf-8")
        lib = (SKILL / "assets" / "3dmol.min.js").read_text(encoding="utf-8")
        pdb_text = Path(pdb_path).read_text(errors="replace")
        import html as _html
        title = f"{pdb_id} · 界面分析 {summary['receptor_chain']}↔{','.join(summary['partner_chains'])}"
        page = (tpl.replace("__TITLE__", _html.escape(title))
                   .replace("__TITLE_JSON__", json.dumps(title, ensure_ascii=False).replace("</", "<\\/"))
                   .replace("__LIB__", lib)
                   .replace("__PDB_JSON__", '<script>window.__PDB__=' + json.dumps(pdb_text).replace("</", "<\\/") + ';</script>')
                   .replace("__SUMMARY_JSON__", json.dumps(summary, ensure_ascii=False).replace("</", "<\\/")))
        html_path = out / f"{prefix}_interface.html"
        html_path.write_text(page, encoding="utf-8")
    return {"outputs": str(out), "html": str(html_path) if html_path else None}


def main():
    ap = argparse.ArgumentParser(description="Profile interfaces between a receptor chain and partner chain(s) in a PDB file.")
    ap.add_argument("--pdb", required=True, help="input PDB file")
    ap.add_argument("--receptor", required=True, help="receptor chain ID, e.g. A")
    ap.add_argument("--partner", required=True, help="partner chain ID(s), comma separated, e.g. B or A,C")
    ap.add_argument("--cutoff", type=float, default=4.5, help="heavy-atom contact cutoff in Å (default 4.5)")
    ap.add_argument("--out-dir", default="outputs", help="output directory")
    ap.add_argument("--prefix", default=None, help="output filename prefix (default: <PDB>_<receptor>_<partner>)")
    ap.add_argument("--no-html", action="store_true", help="skip interactive HTML")
    a = ap.parse_args()
    if not Path(a.pdb).exists():
        sys.exit(f"ERROR: PDB not found: {a.pdb}")
    partner = [c.strip() for c in a.partner.split(",") if c.strip()]
    if not partner:
        sys.exit("ERROR: --partner is empty")
    if a.receptor in partner:
        sys.exit("ERROR: receptor chain must not be in --partner")
    try:
        atoms = parse_pdb(a.pdb)
        summary, contacts = profile(atoms, a.receptor, partner, a.cutoff)
    except ValueError as e:
        sys.exit(f"ERROR: {e}")
    prefix = a.prefix or f"{Path(a.pdb).stem.split('_')[0]}_{a.receptor}_{'_'.join(partner)}"
    res = write_outputs(a.pdb, summary, contacts, a.out_dir, prefix, a.no_html)
    print(json.dumps({"prefix": prefix, **res,
                      "contact_pairs": summary["contact_pairs"],
                      "receptor_interface_residues": summary["receptor_interface_residues"],
                      "partner_interface_residues": summary["partner_interface_residues"],
                      "min_contact_distance": summary["min_contact_distance"],
                      "polar_pairs": summary["polar_pairs_le_3.5A"],
                      "salt_bridges": summary["salt_bridge_pairs_le_4.0A"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
