# 第 01 课选做扩展任务报告：`pdb-interface-profiler`

## 1. 选题与定义

- **任务**：给定一个蛋白复合物 PDB、受体链与伙伴链，定量分析二者结合界面并给出离线交互 3D 高亮页面。
- **适用场景**：蛋白–蛋白、蛋白–肽/配体复合物的结合界面残基筛选、热点核对、结构可视化；不用于结构预测、对接或结合自由能计算。
- **完成标准**：输出接触残基对表、界面残基表、几何统计 JSON、Markdown 报告与离线 HTML；两个不同输入实际运行成功且数字可由源数据复核。

## 2. 输入—处理—输出

- **输入**：PDB 文件 `--pdb`；受体链 `--receptor`；伙伴链 `--partner`（可逗号分隔多链）；重原子距离阈值 `--cutoff`（默认 4.5 Å）。
- **处理**：解析 altLoc 空白/A 的重原子（忽略 H 与水）；用空间网格枚举受体–伙伴重原子对；距离 ≤ cutoff 记接触，按残基对汇总最近距离/接触原子数；以 N/O 距离 ≤ 3.5 Å 记极性接触，Asp/Glu 羧基氧与 Lys/Arg/His 氮距离 ≤ 4.0 Å 记盐桥几何。
- **输出**：`<prefix>_contacts.csv`、`<prefix>_residues.csv`、`<prefix>_summary.json`、`<prefix>_report.md`、`<prefix>_interface.html`（单文件内嵌 3Dmol.js v2.4.0，离线可用，红色棒状=受体界面残基，橙色=伙伴界面残基）。

## 3. 环境与真实执行

- OpenScience 2.0.153，模型 `moark/Atria-Dawn-Free`；Python 3.13.12（技能脚本仅用标准库）；Chromium/Playwright 用于 HTML 离线验证。
- 会话记录：`logs/openscience_03_extension_interface.jsonl`（实际调用 `skill` 工具加载 `pdb-interface-profiler`，随后运行两次脚本），可读转录 `logs/openscience_03_extension_interface_transcript.md`，关键事件截图 `screenshots/openscience_03_extension_key_events.png`；OpenScience 会话墙钟约 152 s（两次分析脚本本身各约 1–2 s，其余为模型规划与逐项核验）。
- 命令（均在 `AI4S-Practice/lesson-01` 下实际执行）：

```bash
python .openscience/skills/pdb-interface-profiler/scripts/profile_interface.py \
  --pdb outputs/5O45.pdb --receptor A --partner B --cutoff 4.5 \
  --out-dir extension_outputs/5O45_A_B
python .openscience/skills/pdb-interface-profiler/scripts/profile_interface.py \
  --pdb outputs/1TNF.pdb --receptor A --partner C --cutoff 4.5 \
  --out-dir extension_outputs/1TNF_A_C
```

## 4. 两次实际结果

| 项目 | 最小案例：5O45 A↔B | 换输入复测：1TNF A↔C |
|---|---:|---:|
| 结构说明 | PD-L1 A 链（129 aa）与 B 链 15 残基拟肽配体（部分修饰残基为 HETATM） | TNF-α 三聚体中 A 链与 C 链（各 152 aa，蛋白–蛋白界面） |
| 重原子阈值 | 4.5 Å | 4.5 Å |
| 接触残基对 | 32 | 56 |
| 受体界面残基 / 伙伴界面残基 | 17 / 9 | 30 / 23 |
| 最近重原子距离 | 2.845 Å | 2.695 Å |
| 极性接触（N/O–N/O ≤ 3.5 Å） | 3 对 | 11 对 |
| 盐桥几何（≤ 4.0 Å） | 0 对 | 0 对 |
| 界面几何中心 | [15.4, 5.24, -15.13] | [18.78, 56.44, 45.18] |
| 离线 HTML | `extension/5O45_A_B/5O45_A_B_interface.html`，canvas=1、外链 0、页面错误 0 | `extension/1TNF_A_C/1TNF_A_C_interface.html`，canvas=1、外链 0、页面错误 0 |

**结构观察**：5O45 A 链界面残基包含 `TYR56, ILE54, GLU58, GLN66, MET115, ASP122, TYR123` 等，其中多个残基正是第 02 课 RFDiffusion3 使用的热点（Y56/E58/Y123/M115/D122），说明该几何分析与后续结合体设计使用的表位一致；B 链界面的 9 个残基中含非标准残基 MEA/CCS/9KK，提示配体为修饰肽。1TNF A↔C 的界面残基（各 30/23 个）和极性接触（11 对）明显多于 5O45 的肽界面，符合蛋白–蛋白界面通常比短肽界面更大的预期。

## 5. 完成判断与检查

- `extension/5O45_A_B/5O45_A_B_summary.json`：`contact_pairs=32` 与 `_contacts.csv` 32 行一致；`receptor_interface_residues=17`、`partner_interface_residues=9` 与 `_residues.csv` 两侧行数一致；`min_contact_distance=2.845 ≤ 4.5`。
- `extension/1TNF_A_C/1TNF_A_C_summary.json`：`contact_pairs=56`，`30/23` 个界面残基，`2.695 Å`，同样逐项一致；两次命令均以退出码 0 正常结束，汇总数字与 CSV 逐项核对一致。
- 两个 HTML 用 Playwright offline 打开：canvas=1、外部请求 0、页面错误 0；截图 `screenshots/5O45_interface.png`、`screenshots/1TNF_interface.png`。
- 技能目录 `skill/pdb-interface-profiler/` 含 `SKILL.md`、`scripts/profile_interface.py`、`templates/interface.html.template`、`assets/3dmol.min.js`（MIT，NOTICE 已注明）、`references/validation.md`、`examples/`（两次真实输出副本）。
- 双输入复测完成，验证了技能参数化与泛化（肽配体界面 vs 蛋白–蛋白界面、不同链规模）。

## 6. 适用范围、失败处理与限制

- 适用于含明确链 ID 的 PDB/复合物；链不存在、文件无重原子、受体链包含在伙伴链中时脚本以非零退出码报错并列出可用链，不输出伪成功结果。
- 未处理多构象 altLoc 混合、缺失原子重建、水桥/金属配位与氢键方向性；极性接触和盐桥仅为几何阈值，不是能量判据；不计算 SASA、结合自由能或亲和力。
- 当前实现为纯 Python 网格枚举，适合数万原子以内复合物；超大体系可进一步用 numpy 向量化或 GPU。
