# Lesson 05 · 分子动力学非键力计算的沐曦 GPU 加速

> 一级必做 + 二级 v2 优化 + 三级 v3 优化全部完成；所有版本数值校验 `通过`。

## 环境与体系

- **GPU**：MetaX 曦云 C550，65536 MiB，sGPU 切片 16000 MiB / 25% 算力；mx-smi 2.3.4，Kernel Mode Driver 3.100.1，MACA 3.9.0.29。
- **编译**：`mxcc version 1.0.0 (568b911cc9)`，经 MACA cu-bridge 编译 CUDA C++。
- **体系**：N=40960 两相体系（左半 ρ=0.30、右半 ρ=1.30），盒子 37.133σ，rc=4.50σ，单精度，iters=10。
- **校验阈值**：力最大相对误差 ≤ 1e-3；能量相对误差 ≤ 1e-4。

## 一级必做

| 版本 | 列表构建 (ms) | 力 kernel (ms/步) | 20 步总耗时 (ms) | 平均每步 (ms) | 校验 |
|:--|--:|--:|--:|--:|:--|
| CPU 基线（单线程 O(N²)） | — | 5852.3 | 117045.6 | 5852.3 | 参考 |
| v1 vanilla（O(N²)，GPU 并行） | — | 8.935 | 178.7 | 8.935 | 通过 |
| v2 截断 + CSR 邻居列表 | 16.127 | 0.860 | 33.3 | 1.667 | 通过 |
| v3 tile warp（原版） | 0.463 | 1.340 | 27.3 | 1.363 | 通过 |

- v2 邻居对 **16,305,522**（平均 **398.1** 邻居/原子）；相对 v1 力 kernel **10.39×**（8.935 → 0.860 ms），20 步总耗时 5.37×。
- 力误差：v1/v2 最大相对误差 1.905e-05；能量相对误差 2.67e-06 / 2.22e-06。

### 算法要点

1. **O(N²) 来源**：v1 每线程一个原子 i，再循环全部 N 个原子 j，判断 N(N−1) ≈ 1.68×10⁹ 次。
2. **v1 加速来源**：40960 线程并行 + 寄存器累加，复杂度不变，仍 O(N²)，但摆脱 CPU 单线程瓶颈（约 655×）。
3. **v2 加速**：CSR 邻居列表把内部循环从 N 降到平均 398.1，复杂度 O(N·k)。
4. **能量 ×0.5**：CSR 对称存储 (i,j) 与 (j,i)，力各写各的 `force[i]` 不重复；能量同一无序对被两线程各计一次，故每线程累加 `0.5*ei`。
5. **构建 vs 力**：v2 构建 16.127 ms 是力 kernel 的 18.8×；实际 MD 用 skin 层跨多步复用列表摊薄构建成本。

## 二级选做：优化 v2

修改 `optimized/level2/nb_kernel_lab/v2_neighbor_list/nb_v2.cu`（补丁 `patches/level2_nb_v2.patch`）：

- **GPU cell list 构建**：cell 边长 ≥ rc（nc=8，27 个相邻 cell 覆盖截断球），`countNeighborsCellKernel` / `fillNeighborsCellKernel` 只扫描 27 个 cell 内原子，替代两次全 N 扫描。
- **warp 能量归约**：每线程 `0.5*ei` 后 `__shfl_xor_sync`（32→1）在 64-lane warp 内归约，lane 0 单次 `atomicAdd`，能量原子操作约减少 64×。

| 版本（同实例背靠背复测） | 构建 (ms) | 力 kernel (ms) | 校验 |
|:--|--:|--:|:--|
| 原版 v2 | 20.652 | 0.873 | 通过 |
| 优化 v2 | **10.230** | 0.858 | 通过 |
| 变化 | **2.02×** | 1.02× | — |

20 步端到端均步 1.906 → 1.369 ms（**1.39×**）。

## 三级进阶选做：优化 v3

修改 `optimized/level3/nb_kernel_lab/v3_tile/nb_v3.cu` 与 `nb_v3.h`（补丁 `patches/level3_nb_v3.patch`、`patches/level3_nb_v3_h.patch`）：

- 用周期 AABB（轴对齐包围盒）三轴最小间隙替代原版包围球半径判据：`findBlockBoundsKernel` 额外记录 block min/max；`buildTileListKernel` 考虑 0 / ±box 周期平移计算 `axisGap`，仅当 `gx²+gy²+gz² < rc²` 保留 tile。判据严格保守，但比外接球-半径紧得多。

| 版本 | tile 数 | 构建 (ms) | 力 kernel (ms) | 20 步总耗时 (ms) | 校验 |
|:--|--:|--:|--:|--:|:--|
| 原版 v3 | 66,495 | 1.530 | 1.347 | 28.47 | 通过 |
| 优化 v3 | **31,310** | 1.692 | **0.695** | **15.59** | 通过 |
| 变化 | **−52.9%** | +10.6% | **1.94×** | **1.83×** | — |

## 目录

- `source_original/` — 课程原版 `nb_kernel_lab` 源码与 `run_lesson05.sh`
- `optimized/level2/`、`optimized/level3/` — 优化后完整源码（含 `logs/` 重复运行记录）
- `patches/` — 相对原版的 unified diff
- `logs/` — 环境检查、编译、v1/v2/v3 原始输出、汇总、`qa_rerun_20261222/` 背靠背复测

## 复现

```bash
cd optimized/level2/nb_kernel_lab && make && ./nb_lab -v 2 -n 40960
cd optimized/level3/nb_kernel_lab && make && ./nb_lab -v 3 -n 40960
```

## 说明

一级数据取 `logs/05_run_all_summary.txt`；选做对比采用同实例背靠背复测 `logs/qa_rerun_20261222/` 的数值并已在提交说明中公开口径。容器内未暴露镜像仓库名/标签，环境以实际工具链版本为准。
