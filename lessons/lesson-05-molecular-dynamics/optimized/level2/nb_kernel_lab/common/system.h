#pragma once

// NB-kernel 教学案例公共部分。
// 体系：立方周期盒子中的单组分 Lennard-Jones 流体。
// 约化单位：sigma = epsilon = 1。

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <cuda_runtime.h>

#define CUDA_CHECK(call)                                                        \
    do {                                                                        \
        cudaError_t err_ = (call);                                              \
        if (err_ != cudaSuccess) {                                              \
            fprintf(stderr, "CUDA error %s at %s:%d\n",                         \
                    cudaGetErrorString(err_), __FILE__, __LINE__);              \
            exit(EXIT_FAILURE);                                                 \
        }                                                                       \
    } while (0)

struct SimParams {
    int   N       = 0;      // 原子数
    float box     = 0.0f;   // 立方盒子边长
    float invBox  = 0.0f;
    float rc      = 4.5f;   // LJ 截断半径（单位 sigma，真实原子级体系约 3~5）
    float rc2     = 0.0f;
    float epsilon = 1.0f;
    float sigma   = 1.0f;
};

inline void finalizeParams(SimParams& p) {
    p.rc2    = p.rc * p.rc;
    p.invBox = 1.0f / p.box;
}

// 按 Morton 码（Z 序空间填充曲线）对原子重排序，
// 使编号相邻的原子在空间上也相邻。
// v3 的 tile 算法按编号把原子分成 64 个一组的 block，
// 若编号没有空间局部性，block 的包围球会大到失去筛选意义。
//（真实 MD 软件同样依赖空间排序。）
inline void sortByMorton(std::vector<float4>& pos, const SimParams& p) {
    int N = (int) pos.size();
    int   nc      = std::max(1, (int) floorf(p.box / p.rc));
    float cellLen = p.box / nc;
    std::vector<unsigned int> key(N);
    for (int i = 0; i < N; i++) {
        unsigned int ix = std::min(nc - 1, (int) (pos[i].x / cellLen));
        unsigned int iy = std::min(nc - 1, (int) (pos[i].y / cellLen));
        unsigned int iz = std::min(nc - 1, (int) (pos[i].z / cellLen));
        unsigned int m = 0;
        for (int b = 0; b < 10; b++)
            m |= ((ix >> b) & 1u) << (3 * b)
               | ((iy >> b) & 1u) << (3 * b + 1)
               | ((iz >> b) & 1u) << (3 * b + 2);
        key[i] = m;
    }
    std::vector<int> order(N);
    for (int i = 0; i < N; i++) order[i] = i;
    std::sort(order.begin(), order.end(),
              [&](int a, int b) { return key[a] < key[b]; });
    std::vector<float4> sorted(N);
    for (int i = 0; i < N; i++) sorted[i] = pos[order[i]];
    pos.swap(sorted);
}

// 初始化两相非均匀体系：左半盒稀疏相 rhoA、右半盒致密相 rhoB。
// 总体积按平均密度取盒子，原子先放到格点上再加微小随机扰动。
// 相比均匀流体更接近真实 MD 体系（界面、团聚、蛋白-溶剂分布），
// 不同区域的原子邻居数差异大，也能暴露逐原子邻居列表的负载不均。
inline void initSystem(std::vector<float4>& pos, SimParams& p, int N) {
    const float rhoA = 0.3f, rhoB = 1.3f;
    p.N   = N;
    p.box = cbrtf((float) N / ((rhoA + rhoB) / 2.0f));
    finalizeParams(p);
    if (p.box < 2.0f * p.rc)
        fprintf(stderr, "警告: 盒子边长 %.2f < 2*rc，minimum image 假设不成立\n", p.box);

    int NA = (int) (rhoA * p.box * p.box * p.box / 2.0f);
    int NB = N - NA;
    float spA = cbrtf(1.0f / rhoA);   // 左半盒格距
    float spB = cbrtf(1.0f / rhoB);   // 右半盒格距
    unsigned int rng = 42u;

    pos.resize(N);
    int idx = 0;
    for (int slab = 0; slab < 2; slab++) {
        int    ns   = slab == 0 ? NA : NB;
        float  sp   = slab == 0 ? spA : spB;
        float  x0   = slab == 0 ? 0.0f : p.box / 2.0f;
        float  lenX = p.box / 2.0f;
        // ceil 保证晶格容量 >= ns，否则原子会放到盒子外面形成重叠
        int    cx   = std::max(1, (int) ceilf(lenX / sp));
        int    cy   = std::max(1, (int) ceilf(p.box / sp));
        int    cz   = std::max(1, (int) ceilf(p.box / sp));
        for (int i = 0; i < ns && idx < N; i++, idx++) {
            int ix = i % cx, iy = (i / cx) % cy, iz = i / (cx * cy);
            rng = rng * 1664525u + 1013904223u; float jx = (rng >> 8) / 16777216.0f - 0.5f;
            rng = rng * 1664525u + 1013904223u; float jy = (rng >> 8) / 16777216.0f - 0.5f;
            rng = rng * 1664525u + 1013904223u; float jz = (rng >> 8) / 16777216.0f - 0.5f;
            pos[idx] = make_float4(x0 + (ix + 0.5f + 0.2f * jx) * (lenX / cx),
                                   (iy + 0.5f + 0.2f * jy) * (p.box / cy),
                                   (iz + 0.5f + 0.2f * jz) * (p.box / cz), 0.0f);
        }
    }

    sortByMorton(pos, p);
}

// ---------------- device 端辅助函数 ----------------

// 立方盒子的 minimum image（最小镜像）约定。
// 周期边界下，两个原子的位移应取"最近镜像"的方向：
// 若 d 的某分量超过半个盒子，就平移一个盒长把它拉回 [-box/2, box/2]。
// rintf(x) 是四舍五入到最近整数，d*invBox 算出 d 跨越了几个盒长。
__device__ __forceinline__ float3 minimumImage(float3 d, float box, float invBox) {
    d.x -= box * rintf(d.x * invBox);
    d.y -= box * rintf(d.y * invBox);
    d.z -= box * rintf(d.z * invBox);
    return d;
}

// 截断（不做能量平移）的 LJ 12-6 对相互作用。
//   势能 U(r) = 4*eps*[(sigma/r)^12 - (sigma/r)^6]
//   力的大小 F(r) = -dU/dr = 24*eps*[2*(sigma/r)^12 - (sigma/r)^6] / r
// 输入是 r^2 而不是 r，全程不需要开平方。
// 输出 fOverR = F/r：把 F/r 乘上位移矢量 d（d = r_i - r_j，|d| = r）
// 就得到力的三个分量，省去一次除法。
__device__ __forceinline__ void ljPair(float r2, float eps, float sigma,
                                       float& fOverR, float& energy) {
    float invR2 = 1.0f / r2;              // 1/r^2
    float sr2   = sigma * sigma * invR2;  // (sigma/r)^2
    float sr6   = sr2 * sr2 * sr2;        // (sigma/r)^6，(sigma/r)^12 = sr6^2 不必显式算
    energy  = 4.0f * eps * sr6 * (sr6 - 1.0f);
    fOverR  = 24.0f * eps * sr6 * (2.0f * sr6 - 1.0f) * invR2;
}

// 把一个三分量的力原子加到 force[atom] 上。
// v3 中同一个原子会被多个 warp 同时累加，必须用原子操作避免写冲突。
// float3 没有整体的原子加，只能逐分量做。
__device__ __forceinline__ void atomicAddForce(float3* force, int atom, float3 f) {
    atomicAdd(&force[atom].x, f.x);
    atomicAdd(&force[atom].y, f.y);
    atomicAdd(&force[atom].z, f.z);
}

// ---------------- CPU 参考实现（单精度，O(N^2)，单线程） ----------------
// 既是正确性校验的参考，也是性能对比的 CPU 基线。
// 为公平起见全程 float 计算；能量用 double 累加，
// 只是为了避免上百万次 float 连加的舍入误差淹没校验信号。
inline void cpuReference(const std::vector<float4>& pos, const SimParams& p,
                         std::vector<float3>& force, double& energy) {
    force.assign(p.N, make_float3(0.0f, 0.0f, 0.0f));
    energy = 0.0;
    for (int i = 0; i < p.N; i++) {
        float fx = 0.0f, fy = 0.0f, fz = 0.0f;
        for (int j = i + 1; j < p.N; j++) {
            float dx = pos[i].x - pos[j].x;
            float dy = pos[i].y - pos[j].y;
            float dz = pos[i].z - pos[j].z;
            dx -= p.box * rintf(dx * p.invBox);
            dy -= p.box * rintf(dy * p.invBox);
            dz -= p.box * rintf(dz * p.invBox);
            float r2 = dx * dx + dy * dy + dz * dz;
            if (r2 < p.rc2 && r2 > 0.0f) {
                float invR2 = 1.0f / r2;
                float sr6   = invR2 * invR2 * invR2;   // sigma = 1
                float e     = 4.0f * sr6 * (sr6 - 1.0f);
                float fr    = 24.0f * sr6 * (2.0f * sr6 - 1.0f) * invR2;
                energy += (double) e;
                fx += fr * dx; fy += fr * dy; fz += fr * dz;
                force[j].x -= fr * dx; force[j].y -= fr * dy; force[j].z -= fr * dz;
            }
        }
        force[i].x += fx; force[i].y += fy; force[i].z += fz;
    }
}
