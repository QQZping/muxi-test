---
name: protein-download-and-visualization
description: >
  按 PDB ID 从 RCSB 下载原始蛋白质/复合物结构，并生成一个完全离线、自包含的交互式 3D 可视化 HTML（3Dmol.js 内嵌，支持旋转、缩放、按链显示/隐藏、切换表示方式、点击原子查看残基信息、聚焦非水配体）。适用于“下载 PDB 并做交互式 3D 展示/蛋白结构可视化/PDB 结构查看器”等请求；不用于批量对接、分子动力学轨迹分析或预测结构。
license: MIT (skill code); 3Dmol.js MIT (bundled)
compatibility: "Python 3.8+（仅标准库）; 浏览器需支持 WebGL"
allowed-tools: Bash, Read, Write
---

# Protein Download and Interactive 3D Visualization

把一个 4 位 PDB ID 变成两份可交付文件：

- `outputs/<PDB_ID>.pdb`：RCSB 原始 PDB 文件（不清理链/配体/水，保留全部原始记录）；
- `outputs/<PDB_ID>_interactive.html`：单文件离线交互式 3D 页面（坐标、元数据、3Dmol.js 渲染库全部内嵌）。

本技能只做“下载 + 可视化”，不做结构预测、清理、加氢、对接或动力学分析。下载的原始 PDB 可供后续课程（如第二课靶蛋白输入）继续处理。

## 目录结构

```text
protein-download-and-visualization/
├── SKILL.md
├── scripts/
│   ├── download_pdb.py      # 下载 + 校验 + 原子写入
│   └── build_viewer.py      # PDB → 自包含离线 HTML
├── templates/
│   └── viewer.html.template # 页面模板（含 UI 与交互逻辑）
├── assets/
│   └── 3dmol.min.js         # 3Dmol.js v2.4.0，内嵌到 HTML 以便离线显示
└── references/
    └── validation.md        # 完成检查与常见问题
```

所有相对路径都相对于本技能目录；脚本自动按自身位置查找 `templates/` 与 `assets/`，不依赖当前工作目录，也不硬编码个人路径。

## 何时使用

- “从 RCSB 下载 PDB xxx 并生成可交互 3D 页面”
- “给我一个能在本地离线打开、可旋转缩放和切换链的蛋白结构 HTML”
- 需要保留原始 PDB 结构文件并核对链、配体、原子数

不适用：需要在线 CDN、出版级静态图、MD 轨迹、批量结构对齐。

## 输入与输出约定

| 项目 | 约定 |
| --- | --- |
| 输入 | 4 位 PDB ID（如 `5O45`、`1TNF`） |
| 输出目录 | 由 `--out` 指定；建议统一放 `outputs/` |
| PDB 文件 | `<out_dir>/<PDB_ID>.pdb`，已存在时默认拒绝覆盖，需显式 `--overwrite` |
| HTML 文件 | `<out_dir>/<PDB_ID>_interactive.html`，文件名不含空格，便于浏览器打开 |
| 截图 | 用浏览器实际打开后截取，保存到 `screenshots/`（本技能不自动生成截图） |

## 操作步骤

假设实验目录为项目下的 `lesson-01/`，在项目根目录执行（ Windows 下把 `python` 换成 `python`/`py -3`，路径用双引号）：

### 1. 下载原始 PDB

```bash
python <skill_dir>/scripts/download_pdb.py --pdb-id 5O45 --out lesson-01/outputs/5O45.pdb
```

脚本行为：请求 `https://files.rcsb.org/download/5O45.pdb` → 校验 HTTP 200、非空、含 `ATOM/HETATM` 记录、`HEADER` 中的 ID 与请求一致 → 写临时文件后原子重命名。成功时打印 JSON 摘要（标题、原子记录数、各链记录数、文件字节数）。

### 2. 生成离线交互式 3D 页面

```bash
python <skill_dir>/scripts/build_viewer.py \
  --pdb lesson-01/outputs/5O45.pdb \
  --out lesson-01/outputs/5O45_interactive.html
```

生成器会重新读取 PDB 校验结构记录，提取 `HEADER` 中的标题与 PDB ID，将 PDB 文本、元数据和 `assets/3dmol.min.js` 一起内嵌进 HTML；不发起任何网络请求。

### 3. 在浏览器中打开并检查

双击 `outputs/5O45_interactive.html`（或拖入支持 WebGL 的浏览器）检查：

1. 页面顶部显示 PDB ID、标题、蛋白质原子数与链数；
2. 左侧链列表来自实际 PDB 文件（如 5O45 为 A、B 两条链；1TNF 为 A、B、C 三条链）；
3. 拖拽旋转、滚轮缩放、右键平移正常；
4. 点击链按钮可显示/隐藏该链；“全部显示”“反选”正常；
5. “表示方式”可切换 Cartoon / Stick / Sphere / Line；
6. “放大 + / 缩小 − / 左转 / 右转 / 重置视角 / 自动旋转”有效；
7. 点击原子后右侧显示链、残基名与编号、原子名、元素和坐标；
8. 断开网络后重新打开 HTML，结构仍可显示（页面不引用外部脚本/样式/字体）。

### 4. 换一个 PDB ID 复用（新会话验证）

在新会话中加载本技能，把 PDB ID 与输出文件名换成新条目即可，不需要改脚本：

```bash
python <skill_dir>/scripts/download_pdb.py --pdb-id 1TNF --out lesson-01/outputs/1TNF.pdb
python <skill_dir>/scripts/build_viewer.py --pdb lesson-01/outputs/1TNF.pdb --out lesson-01/outputs/1TNF_interactive.html
```

## 依赖与安装

- 运行脚本只需要 Python 3.8+ 标准库（`urllib`、`json`、`argparse`、`pathlib`），无需 `pip install`。
- 渲染库 `assets/3dmol.min.js` 已随技能附带，勿再依赖 CDN。
- 浏览器需支持 WebGL（Chrome / Edge / Firefox / Safari 均可）。

## 下载失败与排错

| 现象 | 处理 |
| --- | --- |
| `download failed after 3 attempts` 或超时 | 检查网络/代理；脚本已自动重试 3 次。可稍后重跑；若目标文件已存在需加 `--overwrite` 或换输出名 |
| `HTTP 404` | PDB ID 写错或已废弃（obsolete），到 RCSB 核对 4 位 ID |
| `HEADER PDB id ... does not match` | 请求的 ID 与返回文件不一致（如重定向到替代条目），核对后用正确 ID 重新下载 |
| `response contains no ATOM/HETATM records` | 返回内容不是 PDB 结构（可能是错误页），不要写入结果，检查网络后重试 |
| `output already exists` | 防止覆盖已有结果：换文件名或加 `--overwrite` |
| HTML 打开空白/提示无法创建 3D 视图 | 浏览器禁用 WebGL 或硬件加速不可用；换浏览器或开启 WebGL/硬件加速 |
| `cannot determine a 4-character PDB ID` | 文件名不含 ID 且 HEADER 无 ID；用 `--pdb-id` 显式指定 |
| 点击“聚焦非水配体”提示不含杂残基 | 正常现象：该结构只有蛋白/核酸链；页面保留当前视角 |

## 检查方法（完成标准）

- `outputs/<ID>.pdb` 非空，含与目标一致的 `HEADER`/`TITLE` 及 `ATOM` 记录；
- `outputs/<ID>_interactive.html` 为单文件，内嵌坐标与 3Dmol 库，直接 `file://` 打开可见结构；
- 交互检查通过：旋转、缩放、链显示/隐藏、表示切换、点击原子查看残基信息、断网重开；
- 页面显示的 PDB ID、标题、链列表与 PDB 文件一致。

详细检查项与本次实测结果见 `references/validation.md`。
