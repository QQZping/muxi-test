"""Deterministic scoring utilities for Boltz-2 MIM outputs (binder design).

Metrics implemented:
- ipTM from Boltz PAE matrix, following Boltz confidence_utils.compute_ptms formula.
- binder pLDDT mean from mmCIF _ma_qa_metric_local (pLDDT values, 0-100).
- ipTM / ipAE etc; ipSAE via official DunbrackLab ipsae.py script.
- scDockQ: DockQ-style self-consistency between RFdiffusion design pose (backbone)
  and Boltz-2 predicted complex, aligned on target chain.
- binder CA-RMSD: Kabsch CA-RMSD between designed binder backbone and predicted binder.
"""
from __future__ import annotations
import math, re, subprocess, sys, os
from pathlib import Path
import numpy as np

THREE_TO_ONE = {
    "ALA":"A","ARG":"R","ASN":"N","ASP":"D","CYS":"C","GLN":"Q","GLU":"E","GLY":"G",
    "HIS":"H","ILE":"I","LEU":"L","LYS":"K","MET":"M","PHE":"F","PRO":"P","SER":"S",
    "THR":"T","TRP":"W","TYR":"Y","VAL":"V","MSE":"M","SEC":"U","PYL":"O",
}

def kabsch_rmsd(P, Q):
    P = np.asarray(P, float); Q = np.asarray(Q, float)
    pc = P - P.mean(0); qc = Q - Q.mean(0)
    H = pc.T @ qc
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ np.diag([1.0, 1.0, d]) @ U.T
    Pr = pc @ R.T
    return float(np.sqrt(np.mean(np.sum((Pr - qc)**2, axis=1)))), R, pc.mean(0), qc.mean(0)

def parse_cif_atoms(cif_text: str):
    """Parse _atom_site loop from a Boltz mmCIF. Returns list of dict rows."""
    lines = cif_text.splitlines()
    cols = None; rows = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == "loop_":
            j = i + 1; c = []
            while j < len(lines) and lines[j].strip().startswith("_"):
                c.append(lines[j].strip()); j += 1
            if c and c[0].startswith("_atom_site."):
                cols = c
                k = j
                while k < len(lines):
                    s = lines[k].strip()
                    if not s or s.startswith("#") or s == "loop_" or s.startswith("_") or s.startswith("data_"):
                        break
                    rows.append(dict(zip(cols, s.split())))
                    k += 1
                return rows
        i += 1
    raise ValueError("no _atom_site loop in cif")

def parse_cif_plddt(cif_text: str):
    """Return dict chain -> list of (label_seq_id, pLDDT)."""
    lines = cif_text.splitlines()
    out = {}
    i = 0
    while i < len(lines):
        if lines[i].strip() == "loop_":
            j = i + 1; c = []
            while j < len(lines) and lines[j].strip().startswith("_"):
                c.append(lines[j].strip()); j += 1
            if any(x == "_ma_qa_metric_local.metric_value" for x in c):
                idx = {name.split(".")[-1]: n for n, name in enumerate(c)}
                k = j
                while k < len(lines):
                    s = lines[k].strip()
                    if not s or s.startswith("#") or s == "loop_" or s.startswith("_") or s.startswith("data_"):
                        break
                    t = s.split()
                    if len(t) >= len(c):
                        ch = t[idx["label_asym_id"]]
                        out.setdefault(ch, []).append((t[idx["label_seq_id"]], float(t[idx["metric_value"]])))
                    k += 1
                return out
        i += 1
    return out

def cif_backbone_atoms(cif_text: str):
    rows = parse_cif_atoms(cif_text)
    out = []
    for r in rows:
        if r.get("_atom_site.group_PDB") != "ATOM": continue
        atom = r.get("_atom_site.label_atom_id", "").strip('"')
        if atom not in ("N", "CA", "C", "O", "CB"): continue
        ch = r["_atom_site.label_asym_id"].strip('"')
        seq = int(r["_atom_site.label_seq_id"])
        el = np.array([float(r["_atom_site.Cartn_x"]), float(r["_atom_site.Cartn_y"]), float(r["_atom_site.Cartn_z"])])
        out.append({"chain": ch, "res": seq, "atom": atom, "xyz": el, "resname": r.get("_atom_site.label_comp_id","").strip('"')})
    return out

def pdb_atoms(pdb_text: str, chains=None):
    out = []
    for l in pdb_text.splitlines():
        if not l.startswith(("ATOM  ", "HETATM")): continue
        if len(l) < 54: continue
        if l[16] not in (" ", "A"): continue
        ch = l[21]
        if chains and ch not in chains: continue
        atom = l[12:16].strip()
        resi = int(l[22:26])
        xyz = np.array([float(l[30:38]), float(l[38:46]), float(l[46:54])])
        out.append({"chain": ch, "res": resi, "atom": atom, "xyz": xyz, "resname": l[17:20].strip()})
    return out

def chain_ca(atoms, chain):
    d = {}
    for a in atoms:
        if a["chain"] == chain and a["atom"] == "CA":
            d.setdefault(a["res"], a["xyz"])
    keys = sorted(d)
    return np.array([d[k] for k in keys]), keys

def iptm_from_pae(pae, n_first):
    pae = np.asarray(pae, float)
    N = pae.shape[0]
    d0 = 1.24 * (max(N, 19) - 15) ** (1/3) - 1.8
    tm = 1.0 / (1.0 + (pae / d0) ** 2)
    idxA = np.arange(0, n_first); idxB = np.arange(n_first, N)
    a_to_b = tm[np.ix_(idxA, idxB)].mean(axis=1).max()
    b_to_a = tm[np.ix_(idxB, idxA)].mean(axis=1).max()
    return float(max(a_to_b, b_to_a)), float(a_to_b), float(b_to_a)

def dockq_self_consistency(design_pdb: str, pred_cif: str, binder_chain="A", target_chain="B"):
    """DockQ-style score between designed backbone complex and predicted complex.

    Backbone atoms (N, CA, C, O, CB) are used for both structures because the
    RFdiffusion design pose has no side chains. Contacts: any backbone atom pair
    < 5.0 A across chains. Interface for iRMSD: residues with any backbone atom
    within 10 A of partner chain in the design pose. Kabsch superposition.
    """
    d_atoms = pdb_atoms(Path(design_pdb).read_text() if Path(design_pdb).is_file() else design_pdb, {binder_chain, target_chain})
    cif_text = Path(pred_cif).read_text() if Path(pred_cif).is_file() else pred_cif
    m_atoms = cif_backbone_atoms(cif_text)
    m_atoms = [a for a in m_atoms if a["chain"] in (binder_chain, target_chain)]
    def contacts(atoms):
        A = [a for a in atoms if a["chain"] == binder_chain]
        B = [a for a in atoms if a["chain"] == target_chain]
        # group by residue -> coords
        da = {}; db = {}
        for a in A: da.setdefault(a["res"], []).append(a["xyz"])
        for a in B: db.setdefault(a["res"], []).append(a["xyz"])
        dA = {k: np.array(v) for k, v in da.items()}
        dB = {k: np.array(v) for k, v in db.items()}
        cset = set(); iset = set()
        for ra, ca in dA.items():
            for rb, cb in dB.items():
                D = np.linalg.norm(ca[:, None, :] - cb[None, :, :], axis=2)
                if D.min() < 5.0: cset.add((ra, rb))
                if D.min() < 10.0:
                    iset.add((binder_chain, ra)); iset.add((target_chain, rb))
        return cset, iset, dA, dB
    dcon, diset, ddA, ddB = contacts(d_atoms)
    mcon, _, mdA, mdB = contacts(m_atoms)
    if not dcon:
        return {"scDockQ": None, "note": "no interface contacts in design pose"}
    fnat = len(dcon & mcon) / len(dcon)
    # iRMSD: interface backbone atoms
    def iface_coords(byres, iset, chain):
        pts = []
        for (ch, r) in sorted(iset):
            if ch == chain and r in byres:
                # use CA only for consistent atom matching across pdb/cif
                pts.append(byres[r][0] if False else None)
        return pts
    # Use CA atoms of interface residues
    def ca_map(atoms, chain):
        d = {}
        for a in atoms:
            if a["chain"] == chain and a["atom"] == "CA":
                d[a["res"]] = a["xyz"]
        return d
    dca_b = ca_map(d_atoms, binder_chain); dca_t = ca_map(d_atoms, target_chain)
    mca_b = ca_map(m_atoms, binder_chain); mca_t = ca_map(m_atoms, target_chain)
    di = sorted(diset)
    P = np.array([ (dca_b if ch == binder_chain else dca_t)[r] for ch, r in di ])
    Q = np.array([ (mca_b if ch == binder_chain else mca_t)[r] for ch, r in di ])
    irmsd, _, _, _ = kabsch_rmsd(P, Q)
    # LRMSD: align predicted target CA onto design target CA, then RMSD of binder CA
    common_t = sorted(set(dca_t) & set(mca_t))
    Pt = np.array([dca_t[r] for r in common_t]); Qt = np.array([mca_t[r] for r in common_t])
    _, R, dm, qm = kabsch_rmsd(Pt, Qt)
    # transform predicted binder into design frame: x' = (x - qm) @ R.T + dm
    common_b = sorted(set(dca_b) & set(mca_b))
    Pb = np.array([dca_b[r] for r in common_b]); Qb = np.array([mca_b[r] for r in common_b])
    Qb_t = (Qb - qm) @ R.T + dm
    lrmsd = float(np.sqrt(np.mean(np.sum((Pb - Qb_t)**2, axis=1))))
    dockq = (fnat + 1.0/(1.0 + (irmsd/1.5)**2) + 1.0/(1.0 + (lrmsd/8.5)**2)) / 3.0
    return {"scDockQ": float(dockq), "fnat": float(fnat), "iRMSD": float(irmsd), "LRMSD": float(lrmsd),
            "n_design_contacts": len(dcon), "n_model_contacts": len(mcon)}

def run_ipsae(pae_npz, cif_path, plddt_npz, confidence_json, work_dir, timeout=120):
    """Invoke official ipsae.py; returns dict with ipSAE etc."""
    script = Path(__file__).with_name("ipsae.py")
    cmd = [sys.executable, str(script), str(pae_npz), str(cif_path), "10", "15"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(work_dir), timeout=timeout)
    txt = Path(cif_path).with_suffix("")
    # output file: <cif_stem>_10_15.txt
    out_txt = Path(str(cif_path)[:-4] + "_10_15.txt")
    res = {"ipsae_returncode": r.returncode}
    if out_txt.exists():
        for line in out_txt.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 15 and parts[0] in ("A", "B") and parts[1] in ("A", "B") and parts[4] == "asym":
                # Chn1 Chn2 PAE Dist Type ipSAE ipSAE_d0chn ipSAE_d0dom ipTM_af ipTM_d0chn pDockQ pDockQ2 LIS ...
                if parts[0] == "A":
                    res["ipSAE_A_B"] = float(parts[5]); res["ipSAE_d0chn_A_B"] = float(parts[6]); res["pDockQ"] = float(parts[10]); res["pDockQ2"] = float(parts[11])
                else:
                    res["ipSAE_B_A"] = float(parts[5]); res["ipSAE_d0chn_B_A"] = float(parts[6])
        if "ipSAE_A_B" in res and "ipSAE_B_A" in res:
            res["ipSAE"] = max(res["ipSAE_A_B"], res["ipSAE_B_A"])
            res["ipSAE_min"] = min(res["ipSAE_A_B"], res["ipSAE_B_A"])
    else:
        res["stderr"] = r.stderr[-500:]
    return res
