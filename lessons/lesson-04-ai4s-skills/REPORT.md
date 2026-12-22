# 第 04 课作业报告：两个可复用科研 Skill

## 1. 任务与环境

- **任务 1（skill01）**：入门示例——用 Skill 整理第 02 课真实蛋白设计评分表（检查 → 按 ipSAE 降序排序 → 导出排名/Top5/摘要/异常表）。
- **任务 2（skill02）**：进阶挑战方向 1——高分候选复核（取原排名前 3，重新调用 Boltz-2 MIM 共折叠，重算指标并比较排序稳定性）。
- **环境**：OpenScience 2.0.153 CLI（Linux x86_64，`moark/Atria-Dawn-Free`，reasoning high）；Python 3.13.12；numpy；MIM 托管服务 `https://open-ecosystem-gpu.metax-tech.com/ai4s/v1`（2026-12-22 三个 `/health/ready` 均返回 true）。无 GPU 本地计算需求。

## 2. skill01：protein-design-results

### 输入与参数

- 输入 `inputs/lesson02_scores.csv`：50 行 × 24 列，SHA-256 `8b6fa648e3b60d0ba35ac41fd44b2fda5fbe4f94cefec04d77c6a0d66de99e4b`。
- 参数：`--id-col candidate_id --score-col ipSAE --order desc --top-n 5 --out-dir outputs/skill01_protein-design-results`。
- 排序规则：ipSAE 数值降序；并列保留原表行序；空值/非数值/Inf 排除并写入 `data_issues.csv`；重复编号保留全部记录不删除。

### 实际运行过程与耗时

OpenScience 会话 `ses_d62f32b95ffeE52hknMkoUy7Lx`（约 49.1 s）：
1. 调用 `skill` 工具加载 `protein-design-results`；
2. 执行 `--check-only`：列名与行数检查，输出 50 行、24 列、有效 50、异常 0；
3. 正式执行排序，生成 4 个输出文件；
4. 读取 SUMMARY / 表头核对 Top5。

日志：`logs/openscience_skill01_ranking.jsonl`（事件流）、`openscience_skill01_ranking_transcript.md`、`openscience_skill01_ranking_key_events.png`。

### 输出与检查

| 输出 | 检查 |
| --- | --- |
| `ranked_candidates.csv` | 50 行；rank 1–50 连续；ipSAE 单调不增；保留全部原始字段与 `original_row`；无重复 rank 列 |
| `top_candidates.csv` | 5 行，为完整排名前缀：bb02_s5 / bb02_s2 / bb03_s1 / bb08_s3 / bb03_s4 |
| `SUMMARY.md` | 写明输入来源、SHA-256、列/方向、有效/排除/异常数、Top 候选、限制 |
| `data_issues.csv` | 真实输入无异常，仅表头；合成脏数据测试覆盖缺值/非数值/Inf/重复编号/缺编号/并列/全非法/缺列 |

### 问题与处理

首版输出重复 `rank` 列（输入已有 rank），修改脚本排除原 rank 并保留全部原始字段、增加 `original_row` 后重跑；用合成脏数据验证异常分支。测试 `python3 skill/protein-design-results/tests/test_rank_designs.py` 输出 ALL TESTS PASSED。

### 范围与限制

适用于任意带候选 ID 与数值评分列的 CSV；只做单列排序，不做综合分、不补造分数；排名不代表真实结合能力或结构质量。

## 3. skill02：top-candidate-recheck

### 输入与参数

- 输入 `inputs/lesson02_scores_50rows.csv`（50 行，含 binder/target 序列与原 complex_cif 相对路径）；按原 ipSAE 降序取前 3（bb02_s5、bb02_s2、bb03_s1）。
- Boltz-2 MIM 参数与第 02 课一致：polymers A=binder、B=target，recycling_steps=3，sampling_steps=200，diffusion_samples=1，step_scale=1.5，output_format=mmcif，write_full_pae=true。
- 指标：confidence、ipTM（PAE 公式）、ipAE（跨链平均 PAE）、binder pLDDT（CIF `_ma_qa_metric_local` 中 A 链均值）、ipSAE（官方 `ipsae.py`，PAE cutoff 10/dist cutoff 15）、与原因预测结构 binder 链 CA-RMSD、pDockQ/pDockQ2。

### 实际运行与耗时

- 在 OpenScience 2.0.153 中调用 `skill` 工具加载 top-candidate-recheck，并运行 `recheck_top.py --scores inputs/lesson02_scores_50rows.csv --n 3 --out-dir outputs/skill02_top-candidate-recheck`；最终会话 `ses_d62dc6114ffegRID1EFgR41gU5` 复用已保存原始响应完成 3/3 指标复核。
- 脚本实际发起 3 次 Boltz-2 MIM POST，均为 HTTP 200，墙钟 41.2 s / 17.95 s / 16.26 s（首次含 JIT 较慢，总约 75 s），逐次记录在 `outputs/.../calls.jsonl`；原始响应、CIF、PAE 与 pLDDT 均已落盘。
- 原始响应保存为 `raw/<id>.json.gz`，CIF 在 `cif/`，PAE/pLDDT 为 npz，ipsae 输出为 `cif/*_10_15.txt`。

### 复核结果

| 原排名 | 候选 | ipSAE 原→复核 | ΔipSAE | ipTM 原→复核 | ipAE 原→复核 (Å) | pLDDT 原→复核 | CA-RMSD vs 原预测 (Å) | pDockQ2 |
|---:|---|---|---:|---|---|---|---:|---:|
| 1 | bb02_s5 | 0.782 → 0.403 | -0.379 | 0.889 → 0.537 | 4.99 → 9.17 | 84.8 → 86.1 | 3.43 | 0.198 |
| 2 | bb02_s2 | 0.688 → 0.685 | -0.004 | 0.799 → 0.804 | 6.59 → 6.11 | 86.3 → 83.2 | 1.00 | 0.399 |
| 3 | bb03_s1 | 0.545 → 0.494 | -0.050 | 0.680 → 0.635 | 6.10 → 6.89 | 95.2 → 95.5 | 0.30 | 0.586 |

**解读**：bb02_s2、bb03_s1 复核指标与原值接近，排序较稳定；bb02_s5 单次重采样后 ipSAE/ipTM 明显下降、ipAE 上升、与原因预测 CA-RMSD 3.43 Å，说明其单次高分受 diffusion 采样随机性影响较大。单次结果不足以作为稳定最优，若强调可复现性应更看重 bb02_s2；这一结论与第 02 课中 bb02_s5 “界面置信度高但姿态偏离（scDockQ 0.090）”的局限相互印证。

### 问题与处理

初版未生成 ipsae 所需的 `confidence_<id>.json` 侧车且相对 out-dir 导致 ipsae 找不到输入，ipSAE 列为空；修复为写出 confidence JSON、将输出/CIF 路径 `resolve()` 绝对化后，使用已保存原始响应重新计算（不重复调用模型），3/3 均得到 ipSAE，summary 与 CSV 同步更新。calls.jsonl 保留 3 次真实 HTTP 200 记录。

### 范围与限制

适用于含 `candidate_id/ipSAE/binder_sequence/target_sequence` 的评分表；只复核不生成新骨架/不修改原表；依赖网络与 MIM 服务；单 diffusion sample 随机性使 Δ 仅用于稳定性判断，不代表真实结合能力变化。

## 4. 声明

所有测试均在 OpenScience 2.0.153 中实际加载技能并执行脚本产生；原始输出保留在 `outputs/`，输入未修改；提交前已去除密钥、账号与密码。
