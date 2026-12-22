【第二课作业提交】

用户名：AI4S-Lab
科研智能体及版本：OpenScience 2.0.153（项目 AI4S-Practice/lesson-02；实际加载 rfdiffusion-mim、proteinmpnn-mim、boltz2-mim 三个技能并在 OpenScience 会话中运行完整批量流程）
使用的大语言模型：moark/Atria-Dawn-Free（推理强度 high）

靶蛋白名称 / PDB ID：PD-L1 / 5O45（A 链，129 aa，作者编号 17–145）

服务检查：RFDiffusion3 可用；ProteinMPNN 可用；Boltz-2 可用（OpenScience 会话中实测三个 /health/ready 均返回 true）

完成数量：结构 10 / 10 个；序列 50 / 50 条；完成评分 50 / 50 条

最优候选编号：bb08_s4
ipSAE：0.778
scDockQ：0.274
选择理由：按事先确定的 ipSAE 降序 → scDockQ 降序 → 复合物置信度降序规则，bb08_s4 的 ipSAE 0.778 为 50 条最高，ipTM 0.903、ipAE 4.23 Å、binder pLDDT 96.7 也处于最优水平，界面置信度最高；其 scDockQ 为 0.274、CA-RMSD 0.61 Å，预测姿态与设计骨架的偏差需在后续实验中关注，姿态自洽性对照组为 bb08_s1（ipSAE 0.769、scDockQ 0.214）。

附件或文件链接：本文件夹内（README.md、scores.csv、01_RFDiffusion3_结构设计/、02_ProteinMPNN_序列设计/、03_Boltz2_共折叠与打分/、04_最佳设计/、05_运行记录/、inputs/）

未完成项或遇到的问题：无未完成项。评分表中 ipSAE 由官方 ipsae.py 从真实 PAE 计算，ipTM/ipAE 由 PAE 公式计算，scDockQ 为基于主链的简化 DockQ 实现；所有 50 条候选无失败。
