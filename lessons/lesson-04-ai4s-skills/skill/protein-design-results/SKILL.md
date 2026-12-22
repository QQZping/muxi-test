---
name: protein-design-results
description: >
  整理蛋白质设计评分表：读取 CSV，检查候选编号/评分数值异常，按指定评分列与方向做数值排序，保留原始字段并增加排名与原始行号，导出完整排名表、Top-N 候选表、汇总说明与异常记录。适用于“整理蛋白设计评分表 / 对 ipSAE 或 scDockQ 等评分排序筛选 / 导出 Top 候选 / 检查评分表缺失值与重复编号”等任务。不用于生成或修改评分，不补造缺失指标。
license: MIT
compatibility: "Python 3.8+（仅标准库）"
allowed-tools: Bash, Read, Write
---

# Protein Design Results

把一张蛋白设计评分表整理成可复核的排序结果。输入必须已经包含真实评分列；本技能只做**检查 → 数值排序 → 导出 → 生成说明**，不计算结构指标、不填充缺失分数、不修改原文件。

## 输入

| 参数 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- |
| `--input` | 是 | — | 原始评分 CSV 路径（UTF-8，含表头） |
| `--id-col` | 是 | — | 候选标识列名，如 `candidate_id` |
| `--score-col` | 是 | — | 排序评分列名，如 `ipSAE` 或 `scDockQ` |
| `--order` | 否 | `desc` | `desc` 降序（分数越高越好）或 `asc` 升序 |
| `--top-n` | 否 | `5` | 导出的候选数；有效记录不足时导出全部有效记录 |
| `--out-dir` | 否 | `outputs` | 输出目录 |

运行前可加 `--check-only` 只打印列名、行数、缺失/异常概况，不写文件。

## 处理规则（与代码行为一致）

1. **读取与检查**：保留原始列与原始行号（`original_row` 为 CSV 数据行从 2 开始的 Excel 风格行号，含表头）。
2. **数值解析**：评分列先转为数值。空值、非数值文本、`NaN`、`±Inf` 不参与排名，记入 `data_issues.csv`（`issue_type` 为 `missing` / `non_numeric` / `non_finite`，`action` 为 `excluded_from_ranking`）。
3. **候选编号检查**：`id-col` 为空记 `missing_id`；重复编号记 `duplicate_id`，**保留全部原始记录**并在异常表说明（处理方式 `kept_all_records`），不擅自去重。
4. **排序**：仅对有效评分记录按数值排序；`desc` 从大到小、`asc` 从小到大；评分并列时按原始行号升序（稳定排序，保留原表行序）。原表顺序不修改原文件。
5. **附加列**：`rank`（1 起连续整数）、`original_row`；其余原始字段原样保留。`ranked_candidates.csv` 包含全部有效记录；`top_candidates.csv` 为其前 `min(top_n, 有效记录数)` 条。
6. **空结果处理**：若有效记录数为 0，脚本以非零退出码报告原因，不把空结果当作成功筛选，也不生成误导性的 SUMMARY。

## 输出（写入 `--out-dir`）

| 文件 | 内容 |
| --- | --- |
| `ranked_candidates.csv` | 全部有效记录，含 `rank`、`original_row` 与全部原始字段 |
| `top_candidates.csv` | 前 `min(top_n, 有效记录数)` 条（含候选标识与原评分） |
| `SUMMARY.md` | 输入来源、评分列与方向、总行数、有效/排除记录数、重复情况、Top 候选、限制说明 |
| `data_issues.csv` | 列：`original_row, id, issue_type, raw_value, action, detail`；始终生成，无异常时仅表头 |

## 使用方法

```bash
python <skill_dir>/scripts/rank_designs.py \
  --input inputs/lesson02_scores.csv \
  --id-col candidate_id --score-col ipSAE --order desc --top-n 5 \
  --out-dir outputs
```

## 检查方法

- `ranked_candidates.csv` 行数 = 有效评分数；`rank` 连续且顺序与 `--order` 一致，可抽查前几行分数；
- `top_candidates.csv` 是完整排名的前缀，候选标识与原评分与 `ranked_candidates.csv` 一致；
- `SUMMARY.md` 中的总行数 = 有效数 + 排除数，并写明评分列、方向、重复情况；
- 有异常时 `data_issues.csv` 的 `original_row` 能在原表定位到对应记录；
- 原始 CSV 文件哈希/内容未变化。

## 限制与失败处理

- 排名只反映指定评分列与方向的数值排序，**不代表实验结合能力或设计一定成功**；
- 不识别大小写不同的列名；列不存在时退出码 2 并列出实际列名；
- 缺失/非法评分不参与排名，不会用 0 或均值填补；
- 重复编号不删除、不去重，排名以记录为单位；
- 输入为空文件或无数据行时退出码非零；
- 输出目录已有同名文件会被覆盖（仅覆盖本技能输出，不改输入文件）。

## 来源说明

本技能依据第四课 README 6.2 节“用 Skill 整理蛋白设计评分表”的任务说明独立实现；测试输入为第 02 课真实评分表 `inputs/lesson02_scores.csv`（50 条候选）。
