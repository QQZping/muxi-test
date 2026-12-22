# 第06课任务定义：PD-L1 结合体设计

## 目标与来源

选择 PD-L1（PDB 5O45）A 链为靶点，沿用第02课课程设置，重点验证 50×4 规模下的模型调用、批量评分、筛选与离线可视化，不提出新的生物学假设。工作流来源：Science-Agent-Lab `04-ai4s-skills/metax-lifescience-toolkit/workflows/generative_protein_binder_design/protein-binder-design`；课程仓库 commit `175c47a27251636db35c06cc2ffc3adef3789ac8`。

## 设计参数

- 靶点：5O45 A 链，作者编号 17–145；输入文件 `inputs/5O45_A_clean.pdb`。
- 热点：A56、A58、A123、A115、A122、A66（对应 Y56、E58、Y123、M115、D122、Q66）。
- RFDiffusion3：`contigs=A17-145/0 60-90`，diffusion_steps=50，50 个骨架，seed_base=20261230，单骨架 seed=seed_base+i。
- ProteinMPNN：仅设计 binder 链 A，每骨架 4 条，sampling_temp=[0.1]，use_soluble_model=true，seed=seed_base+100+i。
- Boltz-2：binder A + 靶点 B 双链共折叠，recycling_steps=3，sampling_steps=200，diffusion_samples=1，step_scale=1.5，output_format=mmcif，write_full_pae=true。
- 执行方式：OpenScience 2.0.153 会话加载 `protein-binder-design` 工作流技能后，运行 `code/run_campaign.py` 调用沐曦 MIM 托管接口完成全部 50+50+200 次真实调用；接口地址与逐次耗时见 `mim_calls.jsonl`。

## 事先确定的评分与筛选

- 排名：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序。
- 筛选：ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å（沿用第02课阈值）。
- ipTM/ipAE：由完整 PAE 按 Boltz 定义计算；ipSAE：官方 DunbrackLab `ipsae.py`；binder pLDDT：CIF 局部质量均值；CA-RMSD：设计骨架与预测 binder 的 CA Kabsch 叠合；scDockQ：靶点叠合后比较界面接触与主链 RMSD 的简化自洽性分数。
- 可视化：排名前两位 + 通过筛选候选中姿态自洽性最佳者，至少 3 个。

## 完成标准

50 个 PDB、200 条 FASTA、200 份 CIF 与原始响应/PAE/评分、200 行 candidates.csv、REPORT.md、离线交互 HTML 与实际浏览器截图。所有编号必须能相互追溯；失败项不得删除或伪造。
