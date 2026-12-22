// NB-kernel 教学案例：三个版本的 LJ 非键力计算 kernel。
//
//   v1  vanilla 全对遍历，O(N^2)
//   v2  截断 + Verlet 邻居列表（CSR 格式）
//   v3  tile 化 warp 级 kernel（OpenMM 风格），TILE_SIZE = warp = 64
//
// 用法：./nb_lab [-v 1|2|3] [-n N] [-iters K] [-nocheck]
#include <chrono>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <vector>

#include "system.h"
#include "timer.h"
#include "nb_v1.h"
#include "nb_v2.h"
#include "nb_v3.h"

static void usage(const char* prog) {
    printf("用法: %s [-v 1|2|3] [-n N] [-iters K] [-nocheck]\n", prog);
    printf("  -v        kernel 版本（默认：依次运行全部版本）\n");
    printf("  -n        原子数（默认 40960）\n");
    printf("  -iters    力 kernel 计时重复次数（默认 10）\n");
    printf("  -nocheck  跳过 CPU 参考（同时也就没有 CPU 性能基线）\n");
}

// 先预热 2 次，再计时 iters 次，返回平均毫秒数。
template <typename F>
static float timeKernel(F&& fn, int iters) {
    GpuTimer t;
    fn();
    fn();
    CUDA_CHECK(cudaGetLastError());
    t.begin();
    for (int i = 0; i < iters; i++)
        fn();
    return t.end() / iters;
}

// 与 CPU 参考结果对比，返回是否通过。
static bool compareWithCpu(const SimParams& p,
                           const std::vector<float3>& force, float energy,
                           const std::vector<float3>& refForce, double refEnergy) {
    double maxAbs = 0.0, maxRel = 0.0;
    for (int i = 0; i < p.N; i++) {
        double dx = fabs(force[i].x - refForce[i].x);
        double dy = fabs(force[i].y - refForce[i].y);
        double dz = fabs(force[i].z - refForce[i].z);
        double mag = sqrt(refForce[i].x * refForce[i].x + refForce[i].y * refForce[i].y +
                          refForce[i].z * refForce[i].z);
        maxAbs = fmax(maxAbs, fmax(dx, fmax(dy, dz)));
        if (mag > 1.0)
            maxRel = fmax(maxRel, sqrt(dx * dx + dy * dy + dz * dz) / mag);
    }
    double eRel = fabs(energy - refEnergy) / fabs(refEnergy);
    printf("  力最大绝对误差 = %.3e，最大相对误差 = %.3e，能量 = %.6f（参考 %.6f，相对误差 %.2e）\n",
           maxAbs, maxRel, energy, refEnergy, eRel);
    // 判定用相对误差：单精度下累加顺序不同造成的噪声在 1e-4 量级
    bool ok = (maxRel < 1e-3) && (eRel < 1e-4);
    printf("  校验: %s\n", ok ? "通过" : "失败");
    return ok;
}

int main(int argc, char** argv) {
    int  version = 0;
    int  N       = 40960;
    int  iters   = 10;
    bool check   = true;

    for (int i = 1; i < argc; i++) {
        if      (!strcmp(argv[i], "-v"))       version = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-n"))       N       = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-iters"))   iters   = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-nocheck")) check   = false;
        else { usage(argv[0]); return 1; }
    }

    int devWarpSize = 0;
    CUDA_CHECK(cudaDeviceGetAttribute(&devWarpSize, cudaDevAttrWarpSize, 0));
    if (devWarpSize != TILE_SIZE)
        printf("警告: 当前 GPU 的 warp 大小为 %d，而 TILE_SIZE 为 %d（v3 要求 warp 为 64）\n",
               devWarpSize, TILE_SIZE);

    // 两相非均匀体系：左半稀疏相、右半致密相，更接近真实 MD 体系
    SimParams p;
    std::vector<float4> pos;
    initSystem(pos, p, N);
    printf("两相非均匀体系: 稀疏相 rho = 0.30，致密相 rho = 1.30，rc = %.2f\n", p.rc);
    printf("N = %d，盒子边长 = %.3f（sigma = epsilon = 1）\n", p.N, p.box);

    // ---------------- CPU 基线：只跑一次，既校验又计时 ----------------
    double cpuMs = -1.0;
    std::vector<float3> refForce;
    double refEnergy = 0.0;
    if (check) {
        printf("\n=== CPU 基线（单线程、单精度、O(N^2)）===\n");
        auto t0 = std::chrono::steady_clock::now();
        cpuReference(pos, p, refForce, refEnergy);
        auto t1 = std::chrono::steady_clock::now();
        cpuMs = std::chrono::duration<double, std::milli>(t1 - t0).count();
        printf("力计算: %.1f ms/步\n", cpuMs);
    }

    float4* d_pos;
    float3* d_force;
    float*  d_energy;
    CUDA_CHECK(cudaMalloc(&d_pos,    p.N * sizeof(float4)));
    CUDA_CHECK(cudaMalloc(&d_force,  p.N * sizeof(float3)));
    CUDA_CHECK(cudaMalloc(&d_energy, sizeof(float)));
    CUDA_CHECK(cudaMemcpy(d_pos, pos.data(), p.N * sizeof(float4), cudaMemcpyHostToDevice));

    std::vector<float3> force(p.N);
    float energy = 0.0f;
    double tV1 = -1.0, tV2 = -1.0, tV3 = -1.0;
    double bV2 = -1.0, bV3 = -1.0;   // 邻居/tile 列表构建耗时

    auto fetchAndCheck = [&](const char* name) {
        CUDA_CHECK(cudaMemcpy(force.data(), d_force, p.N * sizeof(float3), cudaMemcpyDeviceToHost));
        CUDA_CHECK(cudaMemcpy(&energy, d_energy, sizeof(float), cudaMemcpyDeviceToHost));
        if (check && !compareWithCpu(p, force, energy, refForce, refEnergy))
            printf("  （%s 计算结果有误）\n", name);
    };

    // ---------------- v1 ----------------
    if (version == 0 || version == 1) {
        printf("\n=== v1: vanilla 全对遍历 ===\n");
        tV1 = timeKernel([&] {
            CUDA_CHECK(cudaMemsetAsync(d_energy, 0, sizeof(float)));
            ljForceV1(d_pos, d_force, d_energy, p);
        }, iters);
        printf("力 kernel: %.3f ms/步\n", tV1);
        fetchAndCheck("v1");
    }

    // ---------------- v2 ----------------
    if (version == 0 || version == 2) {
        printf("\n=== v2: 截断 + 邻居列表 ===\n");
        NeighborList list;
        GpuTimer t;
        t.begin();
        buildNeighborList(d_pos, p, list);
        float buildMs = t.end();
        bV2 = buildMs;
        printf("邻居列表: %d 对（平均 %.1f 个邻居/原子），构建耗时 %.3f ms\n",
               list.totalPairs, (double) list.totalPairs / p.N, buildMs);
        tV2 = timeKernel([&] {
            CUDA_CHECK(cudaMemsetAsync(d_energy, 0, sizeof(float)));
            ljForceV2(d_pos, d_force, d_energy, p, list);
        }, iters);
        printf("力 kernel: %.3f ms/步\n", tV2);
        fetchAndCheck("v2");
        freeNeighborList(list);
    }

    // ---------------- v3 ----------------
    if (version == 0 || version == 3) {
        printf("\n=== v3: tile 化 warp 级 kernel ===\n");
        TileList tl;
        GpuTimer t;
        t.begin();
        buildTileList(d_pos, p, tl);
        float buildMs = t.end();
        bV3 = buildMs;
        printf("tile 列表: %d 个 %dx%d tile，共 %d 个 block，构建耗时 %.3f ms\n",
               tl.numTiles, TILE_SIZE, TILE_SIZE, tl.numBlocks, buildMs);
        tV3 = timeKernel([&] {
            CUDA_CHECK(cudaMemsetAsync(d_energy, 0, sizeof(float)));
            CUDA_CHECK(cudaMemsetAsync(d_force, 0, p.N * sizeof(float3)));
            ljForceV3(d_pos, d_force, d_energy, p, tl);
        }, iters);
        printf("力 kernel: %.3f ms/步\n", tV3);
        fetchAndCheck("v3");
        freeTileList(tl);
    }

    // ---------------- 汇总 ----------------
    if (version == 0) {
        // 按每 20 步重建一次邻居/tile 列表统计：
        // 总耗时 = 1 x 构建 + 20 x 力 kernel（等价于带 skin 复用列表的真实 MD）
        const int REUSE = 20;
        printf("\n=== 汇总（每 %d 步重建一次列表）===\n", REUSE);
        printf("%-12s %10s %10s %14s %12s %12s\n", "版本", "构建", "力 kernel",
               "20 步总耗时", "平均每步", "相对 CPU");
        if (cpuMs > 0) {
            double total = REUSE * cpuMs;
            printf("%-12s %10s %10.1f %14.1f %12.1f %11.1fx\n", "CPU 基线", "-", cpuMs,
                   total, cpuMs, 1.0);
        }
        if (tV1 > 0) {
            double total = REUSE * tV1;
            printf("%-12s %10s %10.3f %14.1f %12.3f %11.1fx\n", "v1 vanilla", "-", tV1,
                   total, total / REUSE, cpuMs / (total / REUSE));
        }
        if (tV2 > 0) {
            double total = bV2 + REUSE * tV2;
            printf("%-12s %10.3f %10.3f %14.1f %12.3f %11.1fx\n", "v2 邻居列表", bV2, tV2,
                   total, total / REUSE, cpuMs / (total / REUSE));
        }
        if (tV3 > 0) {
            double total = bV3 + REUSE * tV3;
            printf("%-12s %10.3f %10.3f %14.1f %12.3f %11.1fx\n", "v3 tile warp", bV3, tV3,
                   total, total / REUSE, cpuMs / (total / REUSE));
        }
        if (tV2 > 0 && tV3 > 0)
            printf("v3 相对 v2: 力 kernel %.1fx，20 步总耗时 %.1fx\n",
                   tV2 / tV3, (bV2 + REUSE * tV2) / (bV3 + REUSE * tV3));
    }

    cudaFree(d_pos);
    cudaFree(d_force);
    cudaFree(d_energy);
    return 0;
}
