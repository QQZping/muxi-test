# 验证清单与本次实测记录

## 通用检查清单

| 检查项 | 方法 | 通过标准 |
| --- | --- | --- |
| PDB 下载完整 | 查看 `download_pdb.py` 输出摘要 | `header_id` 与请求一致；`atom_hetatm_records > 0` |
| 原始记录保留 | 统计 `ATOM`/`HETATM`/`TER`/`HET`/`CONECT` | 与 RCSB 文件一致，未清理链和配体 |
| HTML 自包含 | 搜索 `src="http` / `href="http` | 无外部资源引用；3Dmol 库与坐标均已内嵌 |
| 离线可显示 | 断网或仅允许 `file://` 打开 | 结构正常渲染，无网络请求 |
| 旋转/缩放 | 鼠标拖拽、滚轮 | 视角变化，结构不消失 |
| 链切换 | 点击链按钮 | 对应链隐藏/显示；按钮状态同步 |
| 残基查看 | 点击原子 | 右侧面板显示链、残基、原子、坐标 |
| 页面信息一致 | 对比页面标题/ID/链数与 PDB 文件 | 完全一致 |

## 本次实测（2026-12-21，Linux，Chromium headless + SwiftShader WebGL）

用 Playwright 驱动本地 Chromium 打开 `file://` 页面，记录全部网络请求并检查交互，结果保存在 `logs/verify_*.json`：

| 条目 | 标题 | 原子记录 | 链 | 外部请求数 | 页面错误 | 截图 |
| --- | --- | --- | --- | --- | --- | --- |
| 5O45 | STRUCTURE OF HUMAN PD-L1 IN COMPLEX WITH INHIBITOR | 2905 | A（129 aa）、B（配体，8 个非水杂残基） | 0 | 0 | `screenshots/5O45_render.png` |
| 1TNF | THE STRUCTURE OF TUMOR NECROSIS FACTOR-ALPHA AT 2.6 ANGSTROMS RESOLUTION... | 3552 | A、B、C（各 152 aa） | 0 | 0 | `screenshots/1TNF_render.png` |

交互实测：两份页面均成功创建 WebGL canvas；切换 Stick/Cartoon、隐藏并恢复链、放大/缩小/旋转/重置视角、点击原子显示残基信息（5O45 点击到 A 链 ILE 54 CA；1TNF 点击到 C 链 LEU 120 CA）均正常；5O45 的“聚焦非水配体”聚焦到 B 链配体，1TNF 无杂残基时给出提示并保留视角。

说明：5O45 的 B 链在原始 PDB 中以 `HETATM`（非标准/修饰残基）记录，页面因此标注为“链 B · 配体”；A 链是 PD-L1 蛋白链（129 个残基，含 C 端 His 标签），原始文件未做清理。1TNF 为三聚体（A/B/C 三条链，各 152 个残基），是 TNF-α 的活性形式。

## 追加验证（2026-12-22，OpenScience 2.0.153 + Atria-Dawn-Free）

- 首次操作（`outputs/5O45.pdb`、`outputs/5O45_interactive.html`）与新会话复用（`outputs/1TNF.pdb`、`outputs/1TNF_interactive.html`）均由 OpenScience 调用 `skill` 工具加载本技能后执行自带脚本生成，事件流见 `logs/openscience_01_5O45.jsonl`、`logs/openscience_02_1TNF.jsonl` 与对应 transcript。
- 修正链标签规则：仅当链内 `ATOM` 残基数 < 30 且含非水 `HETATM` 残基时标注“配体”；长蛋白链上的糖基/离子不再误标。用 6M0J、3DI3、1WWW、1BJ1 四个选做蛋白复测：6M0J 两条蛋白链均不再误标“配体”，1BJ1 四条抗体重/轻链显示正常，3DI3 的 C/D/E 糖链显示“配体 · 2 杂原子”。
- 6 个蛋白的离线渲染、旋转、链开关、表示切换均通过（`logs/verify_*.json`、`logs/optional/verify_*.json`），外部网络请求 0、页面错误 0。
