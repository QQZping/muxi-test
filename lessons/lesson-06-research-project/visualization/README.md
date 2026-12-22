# 离线候选可视化

`../design_interactive.html` 是最终交付的单文件页面，内嵌 3Dmol.js v2.4.0、3 个候选 CIF 和评分。

重建（在 `outputs/assignment-01` 目录运行）：

```bash
python visualization/build_viewer.py --candidates candidates.csv --ids bb22_s2,bb18_s1,bb13_s1 --out design_interactive.html
```

浏览器验证：

```bash
python visualization/verify_viewer.py .
```
