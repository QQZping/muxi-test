# Lesson 02 · 领域模型微服务与 PD-L1 结合体设计

> 在 OpenScience 2.0.153 会话中加载 3 个 MIM 技能，真实调用 RFDiffusion3 → ProteinMPNN → Boltz-2 完成 10 骨架 × 5 序列的完整设计批次。

## 结果一览

| 指标 | 数值 |
|:--|:--|
| 完成数量 | 骨架 10 / 10；序列 50 / 50；Boltz-2 预测与评分 50 / 50 |
| 真实 MIM 调用 | **70 次**（RFD 10 + MPNN 10 + Boltz-2 50），全部 HTTP 200 |
| 去重序列 | 50 条（无 native / WT，binder 长度见 `scores.csv`） |
| 筛选通过 | **15 / 50**（ipTM ≥ 0.5、pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å） |
| Top1 | **`bb08_s4`**：ipSAE **0.7777**、scDockQ **0.2738**、ipTM **0.9026**、ipAE **4.23 Å**、pLDDT **96.67**、CA-RMSD **0.61 Å** |
| Top2 / Top3 | `bb08_s1`（ipSAE 0.7692、scDockQ 0.2139、CA-RMSD 0.94 Å）；`bb06_s3`（ipSAE 0.7603、scDockQ 0.4300、CA-RMSD 0.72 Å） |

## 参数

- **靶点**：PD-L1 / PDB 5O45，A 链 129 aa（作者编号 17–145，含 C 端 His 标签）。
- **RFDiffusion3**：hotspot A56 / A58 / A123 / A115 / A122 / A66，binder 60–90 aa，diffusion_steps=50，seed_base=20261207。
- **ProteinMPNN**：仅设计 binder 链 A，每骨架 5 条，sampling_temp=0.1，use_soluble_model=true。
- **Boltz-2**：binder A + 靶点 B 双链共折叠，recycling_steps=3、sampling_steps=200、diffusion_samples=1、step_scale=1.5、write_full_pae=true。

## 方法说明

- **ipSAE**：官方 DunbrackLab `ipsae.py`，由真实 PAE 计算（cutoff 10 Å / dist 15 Å）。
- **ipTM / ipAE**：按 Boltz-2 PAE 公式计算；MIM 响应不直接返回。
- **scDockQ**：基于主链原子的简化 DockQ 自洽性指标；**不是**官方全原子 DockQ。
- **CA-RMSD**：预测 binder 与设计骨架的 Kabsch 主链叠合 RMSD。
- 排序规则：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序。

## 目录

- `01_RFDiffusion3_结构设计/` — 10 个骨架 PDB + 每次调用参数 `call_meta/`
- `02_ProteinMPNN_序列设计/` — `designed_sequences.fasta`（50 条 binder 序列）+ `raw_mfasta/`
- `03_Boltz2_共折叠与打分/` — 50 个 CIF、PAE/pLDDT、逐候选评分 JSON、原始响应 `raw_responses/`
- `scores.csv` — 50 行 × 24 列完整评分表（含结构相对路径、序列、全部指标）
- `04_最佳设计/` — `best_design.cif`（与 Top1 预测逐字节一致）+ `selection_reason.md`
- `05_运行记录/` — `mim_calls.jsonl`（70 条）、`task_config.json`、`环境与统计.md`、OpenScience 会话事件流与转录
- `inputs/5O45_A_clean.pdb` — 清理后的靶点输入
- `ISSUE_COMMENT.md` — 按课程 Issue #2 模板填写的提交说明

## 复现

```bash
openscience skill list
openscience run -m moark/Atria-Dawn-Free --auto-approve --workspace project \
  "调用 skill 工具加载 rfdiffusion-mim、proteinmpnn-mim、boltz2-mim，运行完整批量流程"
```

## 限制

每个候选仅 1 个 diffusion sample、单次 Boltz-2 预测；全部指标为计算预测，不代表真实结合活性，需独立实验验证。服务端模型细版本未在响应中暴露。
