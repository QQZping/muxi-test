# Top 候选 Boltz-2 复折叠复核

- 输入：`inputs/lesson02_scores_50rows.csv`（有效候选 50 条，按原 ipSAE 降序取前 3 条）
- 服务：`https://open-ecosystem-gpu.metax-tech.com/ai4s/v1/biology/mit/boltz2/predict`；参数：recycling_steps=3，sampling_steps=200，diffusion_samples=1，step_scale=1.5，write_full_pae=true
- 完成：3/3

| 原排名 | 候选 | 原 ipSAE | 复核 ipSAE | ΔipSAE | 原 ipTM | 复核 ipTM | ΔipTM | 原 ipAE | 复核 ipAE | 原 pLDDT | 复核 pLDDT | 与原因预测 CA-RMSD (Å) | 状态 |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | bb02_s5 | 0.782 | 0.403 | -0.379 | 0.889 | 0.537 | -0.352 | 4.99 | 9.17 | 84.8 | 86.1 | 3.43 | ok |
| 2 | bb02_s2 | 0.688 | 0.685 | -0.004 | 0.799 | 0.804 | 0.005 | 6.59 | 6.11 | 86.3 | 83.2 | 1.00 | ok |
| 3 | bb03_s1 | 0.545 | 0.494 | -0.050 | 0.680 | 0.635 | -0.045 | 6.10 | 6.89 | 95.2 | 95.5 | 0.30 | ok |

## 说明与限制

- 复核使用与第 02 课相同的流程参数（Boltz-2 双链共折叠、A=binder、B=靶标、单 diffusion sample），独立重新调用服务并保存原始响应、CIF、PAE 与评分。
- ipTM 由 PAE 按 Boltz `compute_ptms` 公式计算；ipSAE 由随技能附带的官方 `ipsae.py` 对本次 PAE 计算；binder pLDDT 取预测结构 binder 链（A）局部 pLDDT 均值；CA-RMSD 比较复核结构与原预测结构 binder 链 CA。
- 单次 diffusion 采样存在随机波动，Δ 值用于观察排序稳定性；复核分数变化不等于实验结合能力变化。
