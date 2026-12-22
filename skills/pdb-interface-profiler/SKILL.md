---
name: pdb-interface-profiler
description: >
  从 PDB 结构定量分析两条链（或蛋白–肽/配体）之间的结合界面：按重原子距离阈值列出接触残基对、界面残基、最近接触距离、极性接触与盐桥几何，导出 CSV/JSON/Markdown 报告和离线交互式 3D 高亮页面。适用于“分析蛋白-蛋白/蛋白-肽界面”“找结合界面残基”“统计接触残基与氢键/盐桥”“可视化界面残基”等请求；不用于预测复合物结构、对接、计算结合自由能或判断实验活性。
license: MIT (skill code); 3Dmol.js MIT (bundled)
compatibility: "Python 3.8+（仅标准库）；浏览器需支持 WebGL"
allowed_tools: Bash, Read, Write
---

# PDB Interface Profiler

对给定 PDB 复合物结构，选取受体链与伙伴链，输出可复核的界面残基清单和离线交互式 3D 页面。只做**几何分析**，不修改结构、不补造缺失原子、不预测结合。

## 输入与参数

| 参数 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- |
| `--pdb` | 是 | — | PDB 结构文件（含 `ATOM`/`HETATM` 记录） |
| `--receptor` | 是 | — | 受体链 ID，如 `A` |
| `--partner` | 是 | — | 伙伴链 ID，可逗号分隔多条，如 `B` 或 `D,E` |
| `--cutoff` | 否 | `4.5` | 重原子接触距离阈值（Å） |
| `--out-dir` | 否 | `outputs` | 输出目录 |
| `--prefix` | 否 | `<PDBID>_<受体>_<伙伴>` | 输出文件名前缀 |
| `--no-html` | 否 | 关 | 跳过交互 HTML（仅生成表格/报告） |

## 处理规则

1. 仅保留 altLoc 为空白 / `A` / `1` 的重原子（忽略氢、`HOH/WAT/DOD` 水分子）；残基编号保留 PDB 作者编号（含插入码）。
2. 两链任意重原子距离 ≤ `cutoff` 记为接触；同一对残基汇总为一行（最近距离、接触原子数、最近原子对）。
3. 界面残基 = 至少参与一个接触的残基；分别统计受体侧与伙伴侧。
4. 极性接触：N/O 原子间距离 ≤ 3.5 Å 的残基对；盐桥几何：Asp/Glu 羧基氧与 Lys/Arg/His 氮距离 ≤ 4.0 Å 的残基对。均为几何近似，不等同于能量或真实氢键/盐桥。
5. 生成离线 HTML：内嵌 PDB、3Dmol 库与统计结果，不发起任何网络请求；红色棒状高亮受体界面残基，橙色高亮伙伴界面残基。

## 输出（`--out-dir`）

| 文件 | 内容 |
| --- | --- |
| `<prefix>_contacts.csv` | 每个接触残基对：链、残基号、残基名、最近距离、接触原子数、最近原子对、极性/盐桥标记、伙伴是否 HETATM |
| `<prefix>_residues.csv` | 界面残基表：side（receptor/partner）、链、残基号、残基名、接触数、最近距离、极性/盐桥、是否 HETATM |
| `<prefix>_summary.json` | 全部统计、链信息、界面几何中心与界面残基列表 |
| `<prefix>_report.md` | 人类可读报告（含两侧界面残基表和限制） |
| `<prefix>_interface.html` | 单文件离线交互 3D 页面（`--no-html` 时不生成） |

## 使用方法

```bash
python <skill_dir>/scripts/profile_interface.py \
  --pdb outputs/5O45.pdb --receptor A --partner B \
  --cutoff 4.5 --out-dir outputs/5O45_A_B
```

最小案例（5O45 A 链 PD-L1 与 B 链 8 残基肽配体）：界面残基、接触对与 HTML 高亮见 `examples/5O45_A_B/`。换输入复测（1TNF A 链与 C 链蛋白–蛋白界面）见 `examples/1TNF_A_C/`。

## 检查方法

- `summary.json` 的 `contact_pairs` 等于 `contacts.csv` 数据行数；`receptor_interface_residues` / `partner_interface_residues` 等于 `residues.csv` 两侧行数；
- `min_contact_distance` 不超过 `cutoff`，且等于 `contacts.csv` 第一行最近距离；
- 逐条抽查 `residues.csv` 的残基号在原 PDB 中存在且属于指定链；
- 浏览器离线打开 HTML：能看到结构、红/橙界面残基高亮与左右侧残基列表，控制台无错误。

## 限制与失败处理

- 链不存在、文件无重原子、受体链包含在伙伴链中：以非零退出码报错并列出可用链，不生成空结果冒充成功。
- 只做静态几何；PDB 缺原子/缺失侧链、多构象 altLoc、金属配位、水介导接触未专门处理，结果可能低估界面。
- 不计算 SASA、结合自由能、亲和力或动力学稳定性；界面残基多不代表结合强，最终需实验或专门方法验证。
- 3Dmol 页面依赖 WebGL；无 WebGL 时结构不显示，但表格与报告仍可用。

## 来源

技能代码与模板为本次作业自主编写；`assets/3dmol.min.js` 为 3Dmol.js v2.4.0（MIT，来源与许可见 `NOTICE`）。
