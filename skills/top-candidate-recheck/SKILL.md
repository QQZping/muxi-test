---
name: top-candidate-recheck
description: >
  对蛋白设计评分表中的高分候选做独立复核：读取候选编号、binder/靶标序列与原评分，按 ipSAE 降序取前 N 名，调用 Boltz-2 MIM 共折叠服务用固定参数重新预测复合物，重新计算 ipTM、ipAE、binder pLDDT、ipSAE、与原因预测的 CA-RMSD，并输出可追溯的复核表、原始响应、CIF 与 Markdown 总结。适用于“复核高分设计”“重复 Boltz-2 预测检查排序稳定性”“验证第 02 课 top 候选”等请求；不用于生成新骨架、修改原始评分表或替代实验验证。
license: MIT (skill code); ipsae.py from DunbrackLab (see references/NOTICE)
compatibility: "Python 3.8+；numpy；网络访问 MIM 服务"
allowed_tools: Bash, Read, Write
---

# Top Candidate Recheck

对第 02 课评分表中的 top-N 候选独立调用 Boltz-2 MIM 重新共折叠，比较原评分与复核评分，判断排名是否稳定。只读输入评分表，不修改原文件、不补造分数。

## 输入

| 参数 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- |
| `--scores` | 是 | — | 评分 CSV，至少含 `candidate_id, ipSAE, binder_sequence, target_sequence`；可选 `scDockQ, ipTM, ipAE, binder_pLDDT, complex_cif` |
| `--n` | 否 | `3` | 按原 ipSAE 降序取前 N 名 |
| `--out-dir` | 否 | `outputs` | 输出目录 |
| `--mim-base` | 否 | `https://open-ecosystem-gpu.metax-tech.com/ai4s/v1` | MIM 服务根地址，也可用环境变量 `MIM_BASE_URL` |
| `--recycling-steps` / `--sampling-steps` / `--diffusion-samples` / `--step-scale` | 否 | `3 / 200 / 1 / 1.5` | Boltz-2 参数，默认与第 02 课一致 |
| `--timeout` | 否 | `1800` | 单次请求超时秒数 |

## 流程

1. 读取 CSV，过滤 ipSAE 非数值或缺少序列的行；按 ipSAE 降序、candidate_id 升序取前 N 名，写入 `ranked_input_top.csv`。
2. 逐候选调用 `POST <mim-base>/biology/mit/boltz2/predict`，`polymers=[A:binder, B:target]`，`output_format=mmcif`、`write_full_pae=true`；记录每次请求到 `calls.jsonl`。
3. 保存 CIF、原始响应 `.json.gz`、PAE/Plddt npz；重算 confidence、ipTM（PAE）、ipAE、binder pLDDT、ipSAE（调用随技能附带的 `ipsae.py`）及与原因预测结构的 binder CA-RMSD。
4. 输出 `recheck_scores.csv` 与 `summary.md`，列出原值、复核值、差值（Δ）与状态；单个候选失败记入 `status/error`，不中断其他候选，全部失败返回非零。

## 输出

`ranked_input_top.csv`、`recheck_scores.csv`、`summary.md`、`calls.jsonl`、`cif/*.cif`、`raw/*.json.gz`、`pae_*.npz`、`plddt_*.npz`。

## 检查方法

- `recheck_scores.csv` 行数 = min(n, 有效候选数)，`status=ok` 行均有 `cif_path/raw_path` 且文件存在；
- `recheck_ipSAE`、`recheck_ipTM` 在 [0,1]，`recheck_ipAE` > 0，`recheck_binder_pLDDT` 在 0–100；
- `summary.md` 的表格与 CSV 逐项一致；`calls.jsonl` 中每个候选至少一条 http=200 记录；
- 原评分 CSV 未被修改（可比较文件哈希）。

## 限制与失败

- 单次 diffusion 采样有随机性，复核值不保证与原值逐位相同；Δ 只用于评价排序稳定性，不代表真实结合能力。
- 依赖网络与 MIM 服务可用性；服务超时自动重试 3 次，失败候选中记录错误。需要 numpy；`ipsae.py` 为本技能参考实现，若不可用则 ipSAE 留空并在 summary 注明。
- 使用前确认输入 CSV 中 `binder_sequence` 为 binder 链（A）、`target_sequence` 为靶标链（B）；链序错误会导致 PAE 方向与 ipTM 解释不一致。

## 来源

依据第四课 6.3 节进阶挑战方向 1“高分候选复核”自主实现；`scripts/ipsae.py` 来自 DunbrackLab ipsae（见 `references/NOTICE`）；`scripts/scoring.py` 复用本作业 scoring 工具（MIT）。
