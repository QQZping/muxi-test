# GPU 实战营：非键（NB）力计算 kernel 优化实验

针对分子动力学非键 LJ 力计算 kernel 的三级优化实验，目标平台为沐曦 C550（warp 宽度 64，代码为 CUDA C++，经 MACA cu-bridge 兼容编译）。

## 实验设计

体系：立方周期盒中的单组分 LJ 流体，两相非均匀初始构型（左半稀疏相 ρ=0.3、右半致密相 ρ=1.3，更接近真实 MD 的界面/团聚分布）。约化单位 σ=ε=1，截断半径 rc=4.5σ（真实原子级体系约 3~5 倍 σ）。原子经 Morton（Z 序）空间排序。

三个版本：

| 版本 | 思想 | 复杂度 |
|---|---|---|
| v1 | vanilla 全对遍历，一个线程一个原子 | O(N²) |
| v2 | 截断半径 + Verlet 邻居列表（CSR） | O(N·k) |
| v3 | tile 化 warp 级 kernel（OpenMM 风格简化版） | 同 v2，硬件匹配 |

v3 仿照 OpenMM `platforms/cuda/src/kernels/nonbonded.cu`：一个 warp 处理一个 64×64 的 tile，y-block 数据经 `__shfl` 在 warp 内轮转，牛顿第三定律双向累加力，包围球预筛选 tile 列表。

## 编译与运行

依赖沐曦 MACA 工具链（mxcc + cu-bridge，路径在 Makefile 中可调）。

```bash
make              # 编译，产出 ./nb_lab
./nb_lab          # 默认：N=40960，依次跑 CPU 基线和 v1/v2/v3，含校验与汇总
```

常用参数：

```bash
./nb_lab -v 2 -iters 20 -nocheck   # 只跑 v2，20 次计时迭代，跳过 CPU 校验
./nb_lab -v 3 -iters 20 -nocheck   # 只跑 v3
./nb_lab -n 8192                   # 小规模快速验证
./nb_lab -n 102400 -nocheck        # 大规模（跳过 CPU 校验）
```

参数：`-v` 版本（默认全部）、`-n` 原子数（默认 40960）、`-iters` 计时迭代次数（默认 10）、`-nocheck` 跳过 CPU 参考（同时无 CPU 基线）。

每个版本输出力 kernel 平均耗时、邻居/tile 列表构建耗时，并与 CPU 参考（单精度、单线程、O(N²)）对比力和能量的最大误差。汇总表按"每 20 步重建一次列表"计算总耗时：总耗时 = 1×构建 + 20×力 kernel（等价于真实 MD 中带 skin 复用列表）。

## 性能结果（N=40960，两相体系，rc=4.5）

> 下表用于横向比较各版本的相对差距；数据在机型升级前采集，C550 机型复跑后以新数据为准。

| 版本 | 构建 (ms) | 力 kernel (ms) | 20 步总耗时 (ms) | 平均每步 (ms) | 相对 CPU |
|---|---|---|---|---|---|
| CPU 基线 | — | 6895.1 | 137902.9 | 6895.1 | 1.0x |
| v1 vanilla | — | 10.89 | 217.8 | 10.89 | 633x |
| v2 邻居列表 | 18.96 | 1.04 | 39.8 | 1.99 | 3463x |
| v3 tile warp | 0.29 | 1.63 | 32.9 | 1.64 | 4196x |

要点解读：

- v1 → v2：邻居列表带来 ~10 倍加速（算法复杂度优势）；
- v2 的邻居列表构建（~19ms）远超力 kernel 本身，是端到端瓶颈——真实 MD 用 skin 层跨步复用列表来摊薄；
- v3 的力 kernel 暂时不及 v2（1.63 vs 1.04ms），但 tile 列表构建极快（0.29ms），20 步总性能反超。

## 学员练习点（见 v2_neighbor_list/nb_v2.cu 内注释）

1. 邻居列表单 pass 构建（定长行存储或 atomic 预留段）；
2. 能量在 warp 内归约后由 lane 0 一次 atomicAdd；
3. 牛顿第三定律半列表（只存 j>i），力计算量减半但需 atomicAdd，对比权衡；
4. 进阶：cell list 加速构建；分析 warp 内邻居数不均（divergence）的影响。

## 讨论：v3 为什么比 v2 慢，如何反超

v3 当前版本保留了 OpenMM 的 warp-per-tile 结构，在 C550 上有三个已知瓶颈，构成优化主线：

1. 力写回的 float atomicAdd；
2. tile 间负载不均（x-block 的 tile 数差异可达数倍，关键路径被最重的 block 拖长）；
3. 包围球剪枝偏松 + 缺少 singlePeriodicCopy/padding 等微优化。

## 参考

- OpenMM tile 实现：`openmm_source/openmm-original/platforms/cuda/src/kernels/nonbonded.cu`
