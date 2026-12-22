# 验证记录

## 最小案例：5O45 A↔B（PD-L1 / 8 残基肽配体）
- 输入：`5O45.pdb`（PDB ID 5O45），受体链 A，伙伴链 B，cutoff 4.5 Å。
- 检查：`contacts.csv` 行数 = `summary.json.contact_pairs`；`residues.csv` 两侧行数 = `receptor_interface_residues` / `partner_interface_residues`；`min_contact_distance` ≤ 4.5 Å；HTML 离线渲染无错误、红色 A 链接口残基与橙色 B 链残基可见。

## 换输入复测：1TNF A↔C（TNF-α 三聚体蛋白–蛋白界面）
- 输入：`1TNF.pdb`，受体链 A，伙伴链 C，cutoff 4.5 Å。
- 预期：界面残基数量明显多于 5O45 的肽界面，接触对覆盖 A/C 两侧；HTML 同样离线可用。

具体数字与文件见 `examples/` 下两次真实运行的输出与 `examples/run_log.txt`。
