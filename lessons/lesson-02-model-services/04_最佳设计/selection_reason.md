# 最佳设计选择理由

## 选择结果

- 候选编号：`bb08_s4`（骨架 `bb08`，该骨架第 4 条 ProteinMPNN 序列，binder 68 aa）
- 结构文件：`best_design.cif`（Boltz-2 共折叠返回的原始 mmCIF）
- 综合评分：ipSAE = 0.778，scDockQ = 0.274，ipTM = 0.903，ipAE = 4.23 Å，binder pLDDT = 96.7，复合物置信度 = 0.947，CA-RMSD = 0.61 Å

## 选择规则（事先确定）

排序规则：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序。`bb08_s4` 按该规则在 50 条候选中排名第 1。

## 理由

1. 界面置信度：ipSAE 0.778 为 50 条最高；ipTM 0.903、ipAE 4.23 Å、binder pLDDT 96.7 均处于高位。
2. 筛选通过情况：按 ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å，共 15/50 条通过；`bb08_s4` 在通过者中。
3. 自洽性提醒：其 scDockQ = 0.274、CA-RMSD = 0.61 Å，预测姿态与设计骨架的自洽程度需结合这两项解读；备选 `bb08_s1`（ipSAE 0.769、scDockQ 0.214、ipTM 0.901、CA-RMSD 0.94 Å）作为姿态自洽性对照。

## 局限

以上均为单次 Boltz-2 共折叠的计算预测（1 个 diffusion sample），ipTM/ipAE 由 PAE 计算，scDockQ 为基于主链的简化 DockQ 实现；不代表真实结合活性，需后续实验验证。
