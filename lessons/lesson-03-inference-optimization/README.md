# Lesson 03 · Boltz-2 推理性能剖析与 mcEquivariance 加速

> 在 MetaX 曦云 C550 上对 Boltz-2 2.2.0 进行端到端计时、模块级 profile 与 Perfetto trace 分析，安装 mcEquivariance 后实现 **2.19×** 端到端加速。

## 结果对比

| 项目 | 优化前（`--no-cueq`） | 优化后（`--cueq`） | 加速比 |
|:--|--:|--:|--:|
| 平均耗时 Mean E2E | **16556.983 ms** | **7548.002 ms** | **2.19×** |
| 中位数 median | 16557.384 ms | 7547.923 ms | 2.19× |
| GPU kernel 时间（profile） | 15631.957 ms | 6825.143 ms | 2.29× |
| pairformer | 13282.224 ms（84.97%） | 4978.391 ms（72.94%） | 2.67× |
| triangle_attention | 9290.689 ms（59.43%） | 2488.749 ms（36.46%） | **3.73×** |
| triangle_multiplication | 2812.054 ms（17.99%） | 806.841 ms（11.82%） | **3.49×** |
| diffusion | 1322.520 ms（8.46%） | 1322.847 ms（19.38%） | 1.00× |
| msa | 991.9 ms（6.35%） | 488.4 ms（7.16%） | 2.03× |

**关键观察**：优化前瓶颈高度集中在 pairformer 的三角注意力与三角乘法（合计 77.4%）。mcEquivariance 的 Triton kernel 精确替换这两类运算，kernel 时间下降 2.29×；diffusion 与 atom_attention 未被加速，优化后 diffusion 占比升至 19.38%，成为下一步主要优化对象。端到端 2.19× 略低于 kernel 2.29×，反映 CPU 启动/同步等非 kernel 开销占比上升。

## 环境

- **GPU**：MetaX 曦云 C550（单卡 65536 MiB，sGPU 切片 16000 MiB / 25% 算力）
- **工具链**：mx-smi 2.3.4 · Kernel Mode Driver 3.100.1 · MACA 3.9.0.29
- **软件**：Boltz-2 2.2.0 · PyTorch 2.8.0+metax3.9.0.8 · Triton 3.0.0 · GPU Ready True
- **输入与计时**：两组完全一致（tokens=512、MSA rows=16、atoms=2560/2560、bf16）；预热 6 次后计时 10 次，再单独采集 1 次 profile / trace。

## 优化是否真实启用

- 优化前：`Initializing full Boltz-2, cuEquivariance=False, device=cuda, dtype=bf16`；profile 中 `Executed Triton triangle kernels` 为 `none captured`。
- 优化后：`cuEquivariance ops: .../cuequivariance_ops_torch/__init__.py (mcEquivariance, Triton only)`；出现 5 个 Triton kernel，各执行 **560 次**：
  - `_triangle_attention_bf16_key_mask_kernel` — 1020.27 ms（14.95%）
  - `_tmu_post_projection_kernel` — 269.15 ms（3.94%）
  - `_tmu_pre_projection_kernel` — 265.79 ms（3.89%）
  - `_tmu_layer_norm_kernel` — 80.86 ms（1.18%）
  - `_tmu_out_stats_kernel` — 49.40 ms（0.72%）
  - 全程无 `falling back to native PyTorch`。

## 目录

- `优化前/`、`优化后/` — `run.log`、`env_check.txt`、`profile-01.txt`、`trace-01.json.gz`、`perfetto_trace.png`
- `logs/` — 全流程分步日志 `00`–`05` 与 `run_all.log`
- `source/` — `boltz_e2e.py`、`mcequivariance_lite-0.1.0-py3-none-any.whl`、`run_lesson03.sh`

## 复现

```bash
python boltz_e2e.py --no-cueq --profile
python -m pip install ./mcequivariance_lite-0.1.0-py3-none-any.whl
python boltz_e2e.py --cueq --profile
```

说明：Perfetto 打开 trace 时提示 1 个 import error（个别非关键字段格式），不影响时间线与阶段查看；截图已展开 `python` 进程的 `thread 2211` 轨道显示 `boltz2.e2e` / `boltz2.diffusion` / `boltz2.trunk` 等阶段。
