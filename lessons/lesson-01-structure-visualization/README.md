# Lesson 01 · 蛋白结构下载与离线可视化

> 从 PDB ID 到单文件离线交互 3D 页面，并沉淀为可执行 Skill。

## 结果一览

| 项目 | 结果 |
|:--|:--|
| 必做蛋白 | **5O45**（PD-L1 复合物）、**1TNF**（TNF-α 三聚体） |
| 选做蛋白 | **6M0J**（SC2RBD）、**3DI3**（IL-7RA）、**1WWW**（TrkA）、**1BJ1**（VEGF-A） |
| 离线交互 HTML | 6 个；内嵌 3Dmol.js 2.4.0 与全部坐标，零外链、零页面错误 |
| 交互验证 | 拖拽旋转、滚轮缩放、链开关（`active → active off`）、Cartoon / Stick 切换全部通过 |
| 扩展技能 | `pdb-interface-profiler`：定量分析结合界面并生成离线 3D 高亮页 |

## 界面分析扩展（真实输出）

| 案例 | 接触残基对 | 受体 / 伙伴界面残基 | 最近重原子距离 | 极性接触（≤3.5 Å） |
|:--|--:|:--|--:|--:|
| 5O45 A↔B（PD-L1 / 拟肽配体） | 32 | 17 / 9 | 2.845 Å | 3 |
| 1TNF A↔C（TNF-α 蛋白–蛋白界面） | 56 | 30 / 23 | 2.695 Å | 11 |

## 目录

- `outputs/` — 5O45 / 1TNF 的 PDB 与离线交互 HTML；`outputs/optional/` — 4 个选做蛋白
- `skill/protein-download-and-visualization/` — 必做技能（脚本 / 模板 / 3Dmol 资产 / 校验参考）
- `skill/pdb-interface-profiler/` — 扩展技能（含两次运行 examples）
- `extension/` — 扩展技能两次测试的 CSV / JSON / 报告 / HTML
- `screenshots/` — 6 个蛋白渲染截图、2 张界面高亮图、3 张 OpenScience 关键事件图
- `logs/` — OpenScience 事件流与 transcript、`verify_*.json`、下载/构建日志
- `EXTENSION_REPORT.md` — 扩展任务完整报告

## 复现

```bash
# 必做技能（在项目根目录已放置 .openscience/skills）
openscience skill list
openscience run -m moark/Atria-Dawn-Free --auto-approve --workspace project \
  "调用 skill 工具加载 protein-download-and-visualization，下载 5O45 并生成离线交互 HTML"

# 或直接运行脚本
python skill/protein-download-and-visualization/scripts/download_pdb.py --pdb-id 5O45 --out outputs/5O45.pdb
python skill/protein-download-and-visualization/scripts/build_viewer.py --pdb outputs/5O45.pdb --out outputs/5O45_interactive.html

# 界面分析
python skill/pdb-interface-profiler/scripts/profile_interface.py \
  --pdb outputs/5O45.pdb --receptor A --partner B --cutoff 4.5 --out-dir extension/5O45_A_B
```

## 说明与限制

- 链标签“配体”仅为短链（<30 ATOM 残基）且含非水 HETATM 的启发式标注，不替代化学注释。
- 界面分析为静态几何阈值近似，不计算 SASA、氢键能量或结合自由能；极性接触与盐桥仅作定性线索。
- 所有截图均为 Chromium 实际渲染或真实 OpenScience 事件流渲染。
