# Lesson 06 · PD-L1 结合体设计与可视化（50 × 4 = 200 候选）

> 在 OpenScience 2.0.153 中加载 `protein-binder-design` 工作流技能并运行完整批量流程：50 个 RFDiffusion3 骨架 → 200 条 ProteinMPNN 序列 → 200 次 Boltz-2 共折叠与评分 → 离线交互可视化。

## 结果一览

| 项目 | 数值 |
|:--|:--|
| 完成数量 | 骨架 50 / 50；序列 200 / 200（去重 200）；预测与评估 200 / 200（失败 0） |
| 真实 MIM 调用 | **303 条尝试记录**：300 次首次成功 + 3 次超时重试后成功（全部调用发生在 OpenScience 会话） |
| 筛选通过 | **58 / 200 = 29.0%** |
| 排序规则 | ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序 |
| 筛选阈值 | ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å |
| Top1 | **`bb22_s2`**：ipSAE **0.7949**、scDockQ **0.2680**、ipTM **0.8991**、ipAE **4.02 Å**、pLDDT **91.24**、CA-RMSD **0.83 Å** |
| Top2 / Top3 | `bb18_s1`（ipSAE 0.7673、scDockQ 0.2991、ipTM 0.8908、CA-RMSD 0.76 Å）；`bb04_s1`（ipSAE 0.7405、scDockQ 0.4170、CA-RMSD 0.99 Å） |
| 可视化候选 | `bb22_s2`（Top1）、`bb18_s1`（Top2）、`bb13_s1`（rank 9，通过筛选中 scDockQ 0.499、CA-RMSD 0.65 Å 的高自洽性对照） |

## 方案与参数

- **靶点**：PD-L1 / PDB 5O45 A 链（作者编号 17–145，129 aa）；沿用第 02 课热点 A56 / A58 / A123 / A115 / A122 / A66。
- **RFDiffusion3**：contigs `A17-145/0 60-90`，diffusion_steps=50，50 个骨架，seed=20261231–20261280。
- **ProteinMPNN**：仅设计 binder 链 A，每骨架 4 条，sampling_temp=0.1，use_soluble_model=true。
- **Boltz-2**：binder A + 靶点 B 双链共折叠，recycling_steps=3、sampling_steps=200、diffusion_samples=1、step_scale=1.5、write_full_pae=true。

## 结构观察与推荐

- 严格按事先规则首选 **`bb22_s2`**（ipSAE 0.795、ipTM 0.899、CA-RMSD 0.83 Å、scDockQ 0.268）；若优先选择预测构象更接近设计骨架，**`bb18_s1`** 更均衡（scDockQ 0.299、CA-RMSD 0.76 Å）；`bb13_s1` 作为自洽性对照（scDockQ 0.499、CA-RMSD 0.65 Å）。
- 界面几何（实际 CIF 计算，4.5 Å 重原子接触）：`bb22_s2` 160 对原子接触、15 个靶链残基 / 20 个 binder 残基、最近 2.69 Å；`bb18_s1` 294 对、26 / 24 残基、最近 1.38 Å；`bb13_s1` 237 对、18 / 21 残基、最近 2.19 Å。
- 以上均为计算预测，不代表实验结合活性。

## 目录

- `01_方案与记录/` — `task.md`、`analysis_summary.json`、`task_config.json`、`candidates_input.json`、`mim_calls.jsonl`、`pipeline_stdout.log`、`code/`、OpenScience 三轮会话事件流与转录
- `02_骨架/` — `bb01.pdb … bb50.pdb`
- `03_序列/designed_sequences.fasta` — 200 条 binder 序列
- `04_复合物预测/` — 200 个 CIF、`raw/*.json.gz`、`pae_*.npz`、`plddt_*.npz`、`confidence_*.json`、`scores/`
- `candidates.csv` — 200 行完整评分表（含 `passed_screen`、排名、结构相对路径与序列）
- `design_interactive.html` + `visualization/` + `screenshots/` — 3 候选离线交互页面、构建脚本与 4 张 Chromium 实际截图
- `REPORT.md` — 结果分析报告；`manifest.json` — 文件清单与 SHA-256；`ISSUE_COMMENT.md` — 按 Issue #6 模板填写的提交说明

## 交互页面验证

Chromium `offline=True` 实测：`candidate_count=3`、`canvas=1`，候选切换后编号/指标/序列同步更新，拖拽旋转、缩放、链 A 显隐（`chain → chain off`）、Cartoon / Stick 切换正常，外部请求 0、页面错误 0（`logs/browser_verification.json`）。

## 说明与限制

- 每个候选仅 1 个 diffusion sample、一次 Boltz-2 预测；`ipTM` / `ipAE` 由真实 PAE 计算，`scDockQ` 为基于主链的简化 DockQ 实现（非全原子官方 DockQ），服务端模型细版本不可见。
- 模型服务偶发挂起，流程跨 3 个 OpenScience 会话断点续跑；`01_方案与记录/` 保留各轮事件流，`mim_calls.jsonl` 保留全部尝试记录。
- 计算分数不能说明真实亲和力、选择性、稳定性或体内效果，需独立湿实验验证。
