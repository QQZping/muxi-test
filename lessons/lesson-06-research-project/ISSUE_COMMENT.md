【第六课作业提交】

用户名：AI4S-Lab
GitLink ID：AI4S-Lab
OpenScience 版本 / 使用的大语言模型：OpenScience 2.0.153 / moark/Atria-Dawn-Free（推理强度 high；在 OpenScience 会话中实际加载 protein-binder-design 工作流技能并运行完整 50×4 批量流程与结果校验）
工作流 Skill 来源及版本 / 科学模型服务与版本：Science-Agent-Lab 仓库 commit 175c47a27251636db35c06cc2ffc3adef3789ac8 的 `protein-binder-design` 工作流（包含 RFDiffusion3/ProteinMPNN/Boltz-2 MIM 技能，复制到项目 .openscience/skills/protein-binder-design）；服务为沐曦 MIM 托管服务 https://open-ecosystem-gpu.metax-tech.com/ai4s/v1，服务端模型细版本未在响应中提供（按课程约定为 RFDiffusion3、ProteinMPNN、Boltz-2）

靶蛋白名称 / PDB ID 或结构来源 / 目标链：PD-L1 / PDB 5O45 / A 链（作者编号 17–145，129 aa；输入 inputs/5O45_A_clean.pdb）
设计方案及依据：沿用第 02 课设置（来源 Science-Agent-Lab lesson-02）；热点 A56/A58/A123/A115/A122/A66（Y56/E58/Y123/M115/D122/Q66），binder 长度 60–90 aa。RFDiffusion3 contigs=A17-145/0 60-90，diffusion_steps=50，50 个骨架，seed=20261231–20261280；ProteinMPNN 仅设计 binder 链 A，每骨架 4 条，sampling_temp=0.1，use_soluble_model=true；Boltz-2 binder A + 靶标 B 双链共折叠，recycling_steps=3，sampling_steps=200，diffusion_samples=1，step_scale=1.5，write_full_pae=true。完整参数见 01_方案与记录/task.md 与 task_config.json。
想比较的问题：50 骨架 × 4 序列规模下界面置信度（ipSAE/ipTM/ipAE）与设计—预测构象自洽性（CA-RMSD/scDockQ）是否一致；筛选成功率如何；高 CA-RMSD 异常来自哪一环节。

完成数量：骨架 50 / 50；序列 200 / 200；完成预测与评估 200 / 200（失败 0）
去重后序列数：200（不计 native/WT）
排序规则：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序
筛选阈值：ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å（沿用第 02 课，未放宽）
筛选成功率：通过筛选 58 / 200 = 29.0%
指标统计：ipSAE 0.000–0.795（均值 0.253）；scDockQ 0.020–0.532（均值 0.165）；ipTM 0.042–0.899（均值 0.391）；ipAE 4.02–25.57 Å（均值 11.48 Å）；binder pLDDT 41.6–96.4（均值 82.1）；CA-RMSD 0.42–16.98 Å（均值 2.38 Å，中位数 1.41 Å）；失败项 0。
结构合理性分析：CA-RMSD 分布为 ≤1.5 Å 106 条、1.5–3.5 Å 59 条、3.5–5 Å 19 条、>5 Å 16 条；高 CA-RMSD 代表候选为 bb48_s4（CA-RMSD 16.98 Å、pLDDT 51.4、ipTM 0.562、scDockQ 0.079）；bb48_s1（CA-RMSD 15.36 Å、pLDDT 47.1、ipTM 0.140、scDockQ 0.048）；bb44_s1（CA-RMSD 12.13 Å、pLDDT 50.1、ipTM 0.095、scDockQ 0.074）；bb01_s2（CA-RMSD 11.84 Å、pLDDT 46.0、ipTM 0.077、scDockQ 0.036）。同骨架 bb48 其余序列 CA-RMSD 为 bb48_s1=15.36 Å, bb48_s2=10.78 Å, bb48_s3=3.63 Å。整骨架异常组：无。这些结果定位到部分 ProteinMPNN 序列在固定骨架下发生共折叠替折叠/预测重排，筛选需同时看 CA-RMSD/scDockQ，不能只看 ipTM/ipSAE。
可视化候选编号及选择理由：bb22_s2（总排名第 1，界面置信度最高）、bb18_s1（总排名第 2，置信度与姿态自洽性对照）、bb13_s1（总排名第 9，通过筛选中按高 scDockQ、低 CA-RMSD 选出的姿态自洽性对照）。
结构观察与推荐：bb22_s2：binder–靶链 4.5 Å 内重原子接触 160 对、涉及 15 个靶链残基与 20 个 binder 残基，最近重原子距离 2.69 Å；bb18_s1：binder–靶链 4.5 Å 内重原子接触 294 对、涉及 26 个靶链残基与 24 个 binder 残基，最近重原子距离 1.38 Å；bb13_s1：binder–靶链 4.5 Å 内重原子接触 237 对、涉及 18 个靶链残基与 21 个 binder 残基，最近重原子距离 2.19 Å。严格按事先规则首选 `bb22_s2`（ipSAE 0.795、ipTM 0.899、CA-RMSD 0.83 Å、scDockQ 0.268）；若优先选择预测构象更接近设计骨架，`bb18_s1` 更均衡（ipSAE 0.767、ipTM 0.891、CA-RMSD 0.76 Å、scDockQ 0.299）；`bb13_s1` 作为自洽性对照（scDockQ 0.499、CA-RMSD 0.65 Å）。以上仅为计算预测，不代表实验结合活性。
可视化检查：design_interactive.html 单文件内嵌 3Dmol.js、3 个候选 CIF 与评分；Chromium 实测候选切换、拖拽旋转、放大缩小、链 A 显隐、Cartoon/Stick 切换正常，外部请求 0、页面错误 0；4 张截图在 screenshots/，验证记录 logs/browser_verification.json。
实际耗时 / 未完成项或遇到的问题：本次批量流程由 OpenScience 2.0.153 会话运行（因 MIM 服务偶发挂起，跨 3 个 OpenScience 会话断点续跑；mim_calls.jsonl 共 303 条尝试记录，300 条一次成功 + 3 条超时重试后成功，200 个候选最终全部 ok），耗时与逐次调用记录见 01_方案与记录/pipeline_stdout.log、mim_calls.jsonl 与 openscience_attempt1/2.jsonl；无未完成项（50/50、200/200、200/200）。评分不足的说明：Boltz-2 MIM 不直接返回 ipTM/ipAE/ipSAE，均由真实返回 PAE/CIF 计算（ipSAE 用官方 ipsae.py，ipTM/ipAE 用 PAE 公式，CA-RMSD 用 Kabsch，scDockQ 为主链简化 DockQ）。
结果局限：每候选仅 1 个 diffusion sample、一次 Boltz-2 预测；ipTM/ipAE 由 PAE 计算，scDockQ 为简化主链实现非全原子 DockQ；服务端模型细版本不可见；计算分数不能说明真实亲和力、选择性、稳定性或体内效果，需独立实验验证。

附件或文件链接（本文件夹内，保留目录结构）：
> 附件说明：因单个压缩包超过 100 MB，提交附件拆为两个压缩包——「第06课作业_主包.zip」（全部记录、骨架、序列、CIF、PAE/pLDDT 与评分）和「第06课作业_原始响应包.zip」（200 个候选的 `04_复合物预测/raw/*.json.gz`）。两个压缩包均按 `第06课作业/...` 路径打包，解压到同一目录即可合并为完整文件夹。

- 方案与记录：01_方案与记录/（task.md、analysis_summary.json、task_config.json、candidates_input.json、mim_calls.jsonl、pipeline_stdout.log、openscience_strict_campaign.jsonl、code/）、manifest.json
- 50 个骨架：02_骨架/bb01.pdb … bb50.pdb
- 200 条序列：03_序列/designed_sequences.fasta
- 200 份预测与原始评分：04_复合物预测/*.cif、raw/*.json.gz、pae_*.npz、plddt_*.npz、confidence_*.json、scores/*.json 与 *_ipsae_10_15.txt
- 评分表：candidates.csv（200 行）
- 结果分析：REPORT.md、01_方案与记录/analysis_summary.json
- 可视化：design_interactive.html、visualization/、screenshots/
- 简短说明：提交说明.md
