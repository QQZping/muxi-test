<div align="center">

<img src="docs/assets/banner.svg" alt="Science Agent Lab — AI4S Portfolio" width="100%">

### 六课 · 四个自研 Skill · 370 次真实模型调用 · 全链路可复现证据

[![OpenScience](https://img.shields.io/badge/OpenScience-2.0.153-22d3ee?style=for-the-badge&logo=opensourceinitiative&logoColor=white)](https://www.npmjs.com/package/@synsci/openscience)
[![GPU](https://img.shields.io/badge/GPU-MetaX%20C550-818cf8?style=for-the-badge)](lessons/lesson-03-inference-optimization)
[![Models](https://img.shields.io/badge/Models-RFD3%20%7C%20MPNN%20%7C%20Boltz--2-38bdf8?style=for-the-badge)](lessons/lesson-02-model-services)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](tools)
[![License](https://img.shields.io/badge/License-MIT-34d399?style=for-the-badge)](LICENSE)

<a href="#overview">⚡ 总览</a> ·
<a href="#modules">🧬 六课矩阵</a> ·
<a href="#skills">🛠 自研技能</a> ·
<a href="#toolchain">🧰 工具链</a> ·
<a href="#gallery">🖼 图库</a> ·
<a href="#start">🚀 快速开始</a>

</div>

---

<a id="overview"></a>

## `01` · OVERVIEW // 总览

> **Science-Agent-Lab** 是面向 AI for Science 的智能体全链路实战：从蛋白结构的离线交互可视化、领域模型微服务编排、推理性能剖析与加速，到自研科研 Skill、分子动力学 CUDA 核优化，最终落到 50 骨架 × 4 序列的 PD-L1 结合体研究项目。
>
> 本仓库汇集全部 **真实运行产物**：模型原始响应、结构文件、评分表、trace、Perfetto 截图、OpenScience 会话事件流与验证脚本；**没有占位数据，没有编造分数**。

<img src="docs/assets/pipeline.svg" alt="Six-stage AI4S pipeline" width="100%">

<br>

<table align="center">
  <tr>
    <td align="center" width="17%"><h2>06</h2><sub><b>MODULES</b><br>六课全链路</sub></td>
    <td align="center" width="17%"><h2>04</h2><sub><b>SKILLS</b><br>自研可复用技能</sub></td>
    <td align="center" width="17%"><h2>370</h2><sub><b>MIM CALLS</b><br>真实模型调用</sub></td>
    <td align="center" width="17%"><h2>200</h2><sub><b>CANDIDATES</b><br>共折叠与评分</sub></td>
    <td align="center" width="17%"><h2>2.19×</h2><sub><b>E2E</b><br>Boltz-2 端到端加速</sub></td>
    <td align="center" width="17%"><h2>10.39×</h2><sub><b>KERNEL</b><br>非键力计算加速</sub></td>
  </tr>
</table>

---

<a id="modules"></a>

## `02` · SIX MODULES // 六课矩阵

| # | 模块 / Module | 核心模型 · 工具 | 实测结果 | 产物与证据 |
|:-:|:--|:--|:--|:--|
| `01` | **结构下载与离线可视化**<br>Structure → 3Dmol.js | RCSB PDB · 3Dmol.js 2.4.0 · OpenScience Skill 加载 | 6 个蛋白结构 + 2 组界面分析；**离线 HTML 零外链、零页面错误**，旋转/切链/表示切换全部通过 | [lesson-01](lessons/lesson-01-structure-visualization/README.md) · [渲染图](docs/assets/protein_5o45.png) |
| `02` | **领域模型微服务编排**<br>Model Mesh · MIM API | RFDiffusion3 · ProteinMPNN · Boltz-2 · MIM | 10 骨架 / 50 序列 / 50 评分；最优 `bb08_s4` ipSAE **0.778**、ipTM 0.903、CA-RMSD 0.61 Å；筛选通过 15/50 | [lesson-02](lessons/lesson-02-model-services/README.md) · [scores.csv](lessons/lesson-02-model-services/scores.csv) |
| `03` | **推理性能剖析与加速**<br>Boltz-2 Profiling | mcEquivariance · Triton · Perfetto | 端到端 16556.983 → 7548.002 ms（**2.19×**）；GPU kernel 15.63 → 6.83 s（2.29×）；triangle_attention **3.73×** | [lesson-03](lessons/lesson-03-inference-optimization/README.md) · [Perfetto](docs/assets/perfetto_after.png) |
| `04` | **科研 Skill 开发**<br>Skill Forge | OpenScience 2.0.153 · Boltz-2 MIM | 2 个技能：评分表整理（50 行排名）+ 高分候选复折叠复核（Top3 全部重算 ipSAE/ipTM/pLDDT/CA-RMSD） | [lesson-04](lessons/lesson-04-ai4s-skills/README.md) |
| `05` | **分子动力学 GPU 核优化**<br>CUDA Kernel Engineering | MetaX C550 · MACA 3.9.0.29 · mxcc | 三级全完成：v2 力加速 **10.39×**；cell-list 构建 2.02×；AABB 剪枝 tile 数 −52.9%、力 kernel **1.94×**；全部 `校验: 通过` | [lesson-05](lessons/lesson-05-molecular-dynamics/README.md) |
| `06` | **研究项目：PD-L1 结合体设计**<br>End-to-End Research | RFDiffusion3 → ProteinMPNN → Boltz-2 | 50 骨架 / 200 序列 / 200 预测全成功；筛选通过 **58/200 = 29.0%**；Top1 `bb22_s2` ipSAE **0.795**、ipTM 0.899、CA-RMSD 0.83 Å | [lesson-06](lessons/lesson-06-research-project/README.md) · [REPORT](lessons/lesson-06-research-project/REPORT.md) |

<details>
<summary><b>展开查看：第 02 / 06 课关键指标的完整口径</b></summary>

<br>

- **ipSAE**：官方 DunbrackLab `ipsae.py` 基于 Boltz-2 返回的真实 PAE 矩阵计算（cutoff 10 Å / dist 15 Å）。
- **ipTM / ipAE**：按 Boltz-2 PAE 公式由真实 PAE 计算（服务响应不直接返回）。
- **binder pLDDT**：CIF 局部 pLDDT 均值。
- **CA-RMSD**：预测 binder 与设计骨架的 Kabsch 主链叠合 RMSD。
- **scDockQ**：基于主链原子的简化 DockQ 自洽性实现（非全原子官方 DockQ）。
- **筛选阈值**：ipTM ≥ 0.5、binder pLDDT ≥ 80、ipAE ≤ 10.85 Å、CA-RMSD ≤ 3.5 Å。
- **排名规则**：ipSAE 降序 → scDockQ 降序 → ipTM 降序 → complex confidence 降序 → candidate_id 升序。
- 所有分数均为**计算预测**，不代表真实结合活性；每个候选仅 1 个 diffusion sample。

</details>

---

<a id="skills"></a>

## `03` · CRAFTED SKILLS // 自研技能

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🧬 protein-download-and-visualization</h3>
      <p>输入 4 位 PDB ID，自动多源下载并校验 HEADER / 记录数，生成 <b>单文件离线交互 3D 页面</b>：内嵌 3Dmol.js 2.4.0 与全部坐标，零外部请求。支持旋转、缩放、链开关、Cartoon / Stick 切换与配体链标签识别。</p>
      <p><code>skills/protein-download-and-visualization/</code></p>
      <p><a href="skills/protein-download-and-visualization/SKILL.md"><b>→ SKILL.md</b></a></p>
    </td>
    <td width="50%" valign="top">
      <h3>🔬 pdb-interface-profiler</h3>
      <p>给定复合物 PDB、受体链与伙伴链，按重原子距离阈值定量刻画结合界面：接触残基对、界面残基、最近距离、极性接触、盐桥几何，输出 CSV / JSON / Markdown 与离线 3D 高亮 HTML。</p>
      <p><code>skills/pdb-interface-profiler/</code></p>
      <p><a href="skills/pdb-interface-profiler/SKILL.md"><b>→ SKILL.md</b></a></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>📊 protein-design-results</h3>
      <p>把原始评分表整理为可复核排名：列名检查、数值异常隔离、按指定评分列排序，输出完整排名、Top-N、摘要与异常表；不修改原表、不补造缺失值。附带合成劣质数据测试。</p>
      <p><code>skills/protein-design-results/</code></p>
      <p><a href="skills/protein-design-results/SKILL.md"><b>→ SKILL.md</b></a></p>
    </td>
    <td width="50%" valign="top">
      <h3>🔄 top-candidate-recheck</h3>
      <p>对评分表高分候选做独立复核：重新调用 Boltz-2 MIM 共折叠，重算 ipTM / ipAE / pLDDT / ipSAE / CA-RMSD，比较原排名与复核排名的稳定性，原始响应自动落盘可追溯。</p>
      <p><code>skills/top-candidate-recheck/</code></p>
      <p><a href="skills/top-candidate-recheck/SKILL.md"><b>→ SKILL.md</b></a></p>
    </td>
  </tr>
</table>

> **Skill 不是说明文档，而是可执行的科研能力单元**：每个技能含 `SKILL.md`、可运行脚本、模板/依赖、验证参考与真实运行示例，均在 OpenScience 2.0.153 中通过 `skill` 工具实际加载并执行。

---

<a id="toolchain"></a>

## `04` · TOOLCHAIN // 工程工具

| 工具 | 用途 | 特点 |
|:--|:--|:--|
| [`tools/jsonl_to_md.py`](tools/jsonl_to_md.py) | OpenScience 事件流 `.jsonl` → 可读 Markdown 转录 | 提取用户提示、`skill` 加载、Bash 命令/输出与 token 统计 |
| [`tools/render_session_png.py`](tools/render_session_png.py) | 把会话事件流渲染为“关键事件卡片”HTML | 用真实事件流生成可截图证据，不手拼记录 |
| [`tools/html_to_png.py`](tools/html_to_png.py) | HTML → PNG 截图 | Playwright 无头 Chromium，全页截图 |
| [`tools/validate_deliverables.py`](tools/validate_deliverables.py) | 六课提交物自动验收 | 87 项断言：数量、字段、数值、离线渲染、manifest 哈希、隐私扫描 |

---

<a id="gallery"></a>

## `05` · GALLERY // 实拍图库

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/assets/protein_5o45.png" alt="5O45 interactive viewer" width="100%"><br><sub><b>5O45 · PD-L1</b> — 离线 3D 交互页面实际渲染</sub></td>
    <td width="50%" align="center"><img src="docs/assets/interface_5o45.png" alt="5O45 interface profiler" width="100%"><br><sub><b>界面分析</b> — 受体/伙伴界面残基高亮（17 / 9 残基，32 接触对）</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="docs/assets/perfetto_after.png" alt="Perfetto optimized trace" width="100%"><br><sub><b>Perfetto Trace</b> — 优化后阶段时间线，5 个 Triton kernel 实际执行</sub></td>
    <td width="50%" align="center"><img src="docs/assets/viewer_bb22_s2.png" alt="bb22_s2 candidate viewer" width="100%"><br><sub><b>bb22_s2</b> — 第 06 课 Top1 候选离线交互页面</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="docs/assets/viewer_bb18_s1.png" alt="bb18_s1 candidate viewer" width="100%"><br><sub><b>bb18_s1</b> — 自洽性对照候选（scDockQ 0.299）</sub></td>
    <td width="50%" align="center"><img src="docs/assets/session_events.png" alt="OpenScience session key events" width="100%"><br><sub><b>OpenScience Session</b> — 技能加载与执行的真实事件流转录渲染</sub></td>
  </tr>
</table>

---

<a id="start"></a>

## `06` · QUICK START // 快速开始

**1 · 在 OpenScience 中加载并使用技能**

```bash
# 项目根目录放入 .openscience/skills/<skill-name>/
openscience skill list

openscience run -m moark/Atria-Dawn-Free --auto-approve --workspace project \
  "请调用 skill 工具加载 protein-download-and-visualization，然后下载 5O45 并生成离线交互 HTML"
```

**2 · 单独运行结构下载与离线可视化**

```bash
python skills/protein-download-and-visualization/scripts/download_pdb.py --pdb-id 5O45 --out outputs/5O45.pdb
python skills/protein-download-and-visualization/scripts/build_viewer.py --pdb outputs/5O45.pdb --out outputs/5O45_interactive.html
```

**3 · 运行界面分析技能**

```bash
python skills/pdb-interface-profiler/scripts/profile_interface.py \
  --pdb outputs/5O45.pdb --receptor A --partner B --cutoff 4.5 --out-dir outputs/5O45_A_B
```

**4 · 复核 Top 候选（需网络访问 MIM 服务）**

```bash
python skills/top-candidate-recheck/scripts/recheck_top.py \
  --scores lessons/lesson-04-ai4s-skills/inputs/lesson02_scores_50rows.csv --n 3 \
  --out-dir outputs/recheck_top3
```

**5 · 运行提交物验收脚本**

```bash
python tools/validate_deliverables.py
```

---

## `07` · REPOSITORY MAP // 仓库地图

```text
science-agent-lab-ai4s/
├── README.md                      # 本页（GitHub 科技风展示页）
├── docs/
│   ├── index.html                 # 独立深色网页版展示页（可开 GitHub Pages）
│   └── assets/                    # banner.svg / pipeline.svg / 实拍截图
├── skills/                        # 4 个自研可执行 Skill
│   ├── protein-download-and-visualization/
│   ├── pdb-interface-profiler/
│   ├── protein-design-results/
│   └── top-candidate-recheck/
├── tools/                         # 会话转录 / 渲染 / 截图 / 验收脚本
└── lessons/
    ├── lesson-01-structure-visualization/   # 6 个蛋白 + 2 组界面 + 会话证据
    ├── lesson-02-model-services/            # 10 骨架 / 50 序列 / 50 评分 / MIM 日志
    ├── lesson-03-inference-optimization/    # 优化前后 profile / trace / Perfetto 截图
    ├── lesson-04-ai4s-skills/               # 2 个 Skill 的真实运行输出
    ├── lesson-05-molecular-dynamics/        # CUDA 源码 / patch / 复测日志
    └── lesson-06-research-project/          # 50 骨架 / 200 序列 / 200 复合物 / HTML
```

---

## `08` · INTEGRITY // 可复现与验收

- **真实调用**：第 02 课 70 次 + 第 06 课 300 次成功 MIM 调用，逐次记录在 `mim_calls.jsonl`（含 HTTP 状态与耗时）；第 06 课 3 次超时重试后成功，200 个候选全部 `status=ok`。
- **真实会话**：所有 Skill 均在 OpenScience 2.0.153 中通过 `skill` 工具加载；每课保留 `.jsonl` 事件流、可读 `transcript` 与关键事件截图。
- **离线验证**：所有交互 HTML 在 Chromium `offline=True` 下验证：`external_requests=0`、`page_errors=0`，旋转/切链/表示切换逐项通过。
- **自动验收**：`tools/validate_deliverables.py` 对数量、字段、数值、哈希、隐私进行 **87 项断言**，全部通过。
- **隐私**：仓库中不含 API Key、SSH 密码、账号或服务器地址；模型服务地址仅保留公开课程端点。

### Limitations // 说明与边界

- 所有结合体评分（ipSAE / ipTM / ipAE / scDockQ / CA-RMSD）均为**计算预测**，单次 diffusion sample，不代表真实亲和力、选择性或体内效果，需独立湿实验验证。
- `scDockQ` 为基于主链的简化 DockQ 实现；`ipTM` / `ipAE` 由服务返回的真实 PAE 计算；服务端模型细版本未在响应中暴露。
- PDB 结构文件与课程资料版权归原始数据库 / 课程团队所有；本仓库自研代码（`skills/`、`tools/`）采用 MIT 许可，详见 [`LICENSE`](LICENSE)。
- 第 06 课完整原始响应约 100 MB+，如仅需轻量浏览可查看 CIF、评分表与 `REPORT.md`；全部原始响应仍保留在 `lessons/lesson-06-research-project/04_复合物预测/raw/`。

---

<div align="center">

**SCIENCE AGENT LAB · AI4S PORTFOLIO**

<sub>Built with OpenScience 2.0.153 · MetaX C550 · RFDiffusion3 · ProteinMPNN · Boltz-2 · 3Dmol.js</sub>

<sub><a href="docs/index.html">Open the web version →</a></sub>

</div>
