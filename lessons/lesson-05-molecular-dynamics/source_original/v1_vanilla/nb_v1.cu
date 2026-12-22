// v1：最朴素的非键力计算 kernel。
// 一个线程负责一个原子 i，线程内循环遍历所有其他原子 j 并累加 LJ 力。
// 每个原子对会被计算两次：(i,j) 和 (j,i) 各一次。
//
// 复杂度 O(N^2)。本版本作为正确性与性能的 baseline。
#include "nb_v1.h"

__global__ void ljForceV1Kernel(const float4* __restrict__ pos,
                                float3* __restrict__ force,
                                float* __restrict__ energy,
                                int N, float box, float invBox,
                                float rc2, float eps, float sigma) {
    // 第 1 步：由 block 号和线程号算出本线程负责的原子下标 i。
    // 这是 GPU 并行化的标准写法：每个线程独立处理一个原子，互不通信。
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;   // 最后一组的线程可能越界，直接退出

    // 第 2 步：从全局内存读入本原子的坐标，并用寄存器变量做累加器。
    // fi/ei 在寄存器里累加，循环结束后才写回全局内存，避免反复读写显存。
    float4 pi = pos[i];
    float3 fi = make_float3(0.0f, 0.0f, 0.0f);
    float  ei = 0.0f;

    // 第 3 步：遍历体系中所有原子 j，逐个计算 (i,j) 对相互作用。
    // 这就是 O(N^2) 的来源：N 个线程 × 每个线程循环 N 次。
    for (int j = 0; j < N; j++) {
        if (j == i) continue;   // 跳过自身（r=0 会导致除零）

        // 3a. 读取 j 的坐标并算位移矢量 d = r_i - r_j。
        //     minimum image：周期边界下取最近的镜像。
        float4 pj = pos[j];
        float3 d  = minimumImage(make_float3(pi.x - pj.x, pi.y - pj.y, pi.z - pj.z),
                                 box, invBox);

        // 3b. 距离的平方（避免开平方，全部比较都在 r^2 上进行）。
        float r2 = d.x * d.x + d.y * d.y + d.z * d.z;

        // 3c. 截断判断：只有 r < rc 的对才贡献力和能量。
        if (r2 < rc2) {
            // 3d. 计算 LJ 相互作用：fOverR = F/r，能量 e。
            float fOverR, e;
            ljPair(r2, eps, sigma, fOverR, e);

            // 3e. 把力投影到 x/y/z 方向并累加（力 = fOverR * d）。
            fi.x += fOverR * d.x;
            fi.y += fOverR * d.y;
            fi.z += fOverR * d.z;
            ei   += e;
        }
    }

    // 第 4 步：把累加好的力写回全局内存。
    // 每个线程写自己的 force[i]，互不冲突，不需要原子操作。
    force[i] = fi;

    // 每个无序对 (i,j) 被 (i,j) 和 (j,i) 两个方向各算了一次，
    // 所以能量要乘 0.5；用 atomicAdd 把各线程的能量累加到全局标量上。
    atomicAdd(energy, 0.5f * ei);
}

void ljForceV1(const float4* d_pos, float3* d_force, float* d_energy, const SimParams& p) {
    // 启动配置：128 线程一组，组数按原子数向上取整。
    int threads = 128;
    int blocks  = (p.N + threads - 1) / threads;
    ljForceV1Kernel<<<blocks, threads>>>(d_pos, d_force, d_energy,
                                         p.N, p.box, p.invBox, p.rc2, p.epsilon, p.sigma);
}
