# Lesson 04 · 两个可复用科研 Skill

> 入门：把蛋白设计评分表整理为可复核排名；进阶：对高分候选独立重折叠复核，检验单次采样排序稳定性。

## Skill 01 · `protein-design-results`

| 项目 | 结果 |
|:--|:--|
| 输入 | 第 02 课 50 行 × 24 列真实评分表（`inputs/lesson02_scores.csv`） |
| 参数 | `--id-col candidate_id --score-col ipSAE --order desc --top-n 5` |
| 输出 | `ranked_candidates.csv`（50 行，rank 1–50 连续、ipSAE 单调不增、保留全部原始字段与 `original_row`）、`top_candidates.csv`、`SUMMARY.md`、`data_issues.csv` |
| 检查 | 50 行有效、异常 0；输入文件 SHA-256 未变；合成异常数据测试 `ALL TESTS PASSED` |
| Top 5 | `bb02_s5` 0.781751 · `bb02_s2` 0.688361 · `bb03_s1` 0.544524 · `bb08_s3` 0.529109 · `bb03_s4` 0.516275 |

> 注：本技能读取的历史输入为第 02 课 50 行评分表；其 `ranked_candidates.csv` 展示的是该输入的排序逻辑。第 02 课目录中的 `scores.csv` 为后续严格 OpenScience 重跑批次的 50 条结果。

## Skill 02 · `top-candidate-recheck`（进阶方向 1：高分候选复核）

对原评分表按 ipSAE 取 Top3，重新调用 Boltz-2 MIM 共折叠（recycling_steps=3、sampling_steps=200、diffusion_samples=1、step_scale=1.5），重算指标：

| 原排名 | 候选 | ipSAE 原 → 复核 | ipTM 原 → 复核 | ipAE (Å) 原 → 复核 | pLDDT 原 → 复核 | CA-RMSD vs 原预测 (Å) |
|--:|:--|:--|:--|:--|:--|--:|
| 1 | `bb02_s5` | 0.782 → **0.403** | 0.889 → 0.537 | 4.99 → 9.17 | 84.8 → 86.1 | 3.43 |
| 2 | `bb02_s2` | 0.688 → **0.685** | 0.799 → 0.804 | 6.59 → 6.11 | 86.3 → 83.2 | 1.00 |
| 3 | `bb03_s1` | 0.545 → **0.494** | 0.680 → 0.635 | 6.10 → 6.89 | 95.2 → 95.5 | 0.30 |

**解读**：Top2 / Top3 复核分数与原值接近，排序较稳；Top1 `bb02_s5` 单次重采样后 ipSAE / ipTM 明显下降、ipAE 上升，说明单 diffusion sample 的高分存在较大随机性，不能只凭一次预测当作稳定最优。3 次 Boltz-2 MIM POST 均 HTTP 200，原始响应、CIF、PAE、pLDDT 全部落盘。

## 目录

- `skill/protein-design-results/` — `SKILL.md`、`scripts/rank_designs.py`、`tests/test_rank_designs.py`、`examples/`
- `skill/top-candidate-recheck/` — `SKILL.md`、`scripts/{recheck_top.py,scoring.py,ipsae.py}`、`examples/`
- `inputs/` — 评分表输入
- `outputs/skill01_protein-design-results/`、`outputs/skill02_top-candidate-recheck/`
- `logs/` — 两次 OpenScience 会话事件流、transcript、关键事件截图、测试输出
- `REPORT.md` — 完整任务/环境/输出/检查/限制报告

## 复现

```bash
python skill/protein-design-results/tests/test_rank_designs.py
python skill/protein-design-results/scripts/rank_designs.py --check-only \
  --scores inputs/lesson02_scores.csv --id-col candidate_id --score-col ipSAE
python skill/top-candidate-recheck/scripts/recheck_top.py \
  --scores inputs/lesson02_scores_50rows.csv --n 3 --out-dir outputs/recheck_top3
```

## 限制

技能 01 只做单列排序，不做综合评分、不补造缺失值；技能 02 依赖 MIM 网络服务，单次 diffusion 采样有随机性，Δ 只用于判断稳定性，不代表真实结合能力变化。`ipsae.py` 来自 DunbrackLab（见 `references/NOTICE`）。
