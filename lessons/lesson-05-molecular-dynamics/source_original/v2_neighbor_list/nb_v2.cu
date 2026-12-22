// v2：截断半径 + Verlet 邻居列表。
//
// 与 v1 的区别：v1 中每个线程要扫描全部 N 个原子，其中绝大多数
// 都超出截断半径、对力没有贡献。v2 先构建一张邻居列表，力 kernel
// 只遍历真正可能相互作用的原子，复杂度从 O(N^2) 降为 O(N*k)，
// k 是截断半径内的平均邻居数（本体系中约 60，远小于 N）。
//
// 邻居列表用 CSR 格式存储（和稀疏矩阵的 CSR 一样）：
//   原子 i 的邻居是 d_neighbors[d_offsets[i] .. d_offsets[i+1])
// 每个有序对 (i,j) 会存两次（i 的列表和 j 的列表各一次），
// 因此力 kernel 不需要原子加，但每个对会被计算两次。
//
// 本版本是最基础实现，以下优化点留给学员探索：
//   【练习 1】邻居列表构建：单 pass 构建（定长行存储或 atomic 预留段），
//             省去统计/前缀和/填充三遍流程；
//   【练习 2】能量累加：warp 内先归约再由 lane 0 做一次 atomicAdd，
//             原子操作数降为；
//   【练习 3】牛顿第三定律：邻居列表只存 j>i 的对，力计算减半
//             （但要引入 atomicAdd 累加对方原子的力，对比其利弊）
#include "nb_v2.h"

// ---- 构建第一遍：统计每个原子有多少个邻居 ----
__global__ void countNeighborsKernel(const float4* __restrict__ pos, int N,
                                     float box, float invBox, float rc2,
                                     int* __restrict__ counts) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    float4 pi = pos[i];
    int count = 0;
    // 扫描全部原子，截断半径内的计数加一。O(N^2)，但只做简单的距离判断。
    for (int j = 0; j < N; j++) {
        if (j == i) continue;
        float4 pj = pos[j];
        float3 d  = minimumImage(make_float3(pi.x - pj.x, pi.y - pj.y, pi.z - pj.z),
                                 box, invBox);
        float r2 = d.x * d.x + d.y * d.y + d.z * d.z;
        if (r2 < rc2) count++;
    }
    counts[i] = count;
}

// ---- 构建第二遍：把邻居下标写进 CSR 数组 ----
// offsets 已经由前缀和算好，本线程从 offsets[i] 开始顺序写入自己的邻居。
__global__ void fillNeighborsKernel(const float4* __restrict__ pos, int N,
                                    float box, float invBox, float rc2,
                                    const int* __restrict__ offsets,
                                    int* __restrict__ neighbors) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    float4 pi = pos[i];
    int next = offsets[i];   // 本原子在 neighbors 数组中的写入起点
    // 与第一遍相同的扫描，这次把满足条件的 j 记录下来。
    // 各线程写自己独占的一段区间，互不冲突，不需要原子操作。
    for (int j = 0; j < N; j++) {
        if (j == i) continue;
        float4 pj = pos[j];
        float3 d  = minimumImage(make_float3(pi.x - pj.x, pi.y - pj.y, pi.z - pj.z),
                                 box, invBox);
        float r2 = d.x * d.x + d.y * d.y + d.z * d.z;
        if (r2 < rc2) neighbors[next++] = j;
    }
}

// ---- 力计算：只遍历邻居列表 ----
__global__ void ljForceV2Kernel(const float4* __restrict__ pos,
                                float3* __restrict__ force,
                                float* __restrict__ energy,
                                const int* __restrict__ offsets,
                                const int* __restrict__ neighbors,
                                int N, float box, float invBox,
                                float rc2, float eps, float sigma) {
    // 第 1 步：仍然是一个线程负责一个原子 i。
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;

    float4 pi  = pos[i];
    float3 fi  = make_float3(0.0f, 0.0f, 0.0f);
    float  ei  = 0.0f;
    int    end = offsets[i + 1];

    // 第 2 步：只遍历 i 的邻居段，而不是全部 N 个原子。
    // 邻居数 k ~ 60，循环次数从 N 降到 k，这就是加速的主要来源。
    // 【练习 3】每个对会被 (i,j) 和 (j,i) 各算一次，能否只存 j>i 的对？
    // 提示：反向的力需要 atomicAdd 累加，注意权衡。
    // 注意此时各线程的循环长度不同（邻居数有多有少），
    // 这会带来 warp 内负载不均和访存发散——正是 v3 要解决的问题。
    for (int k = offsets[i]; k < end; k++) {
        // 2a. 取出邻居下标，再按它去读坐标（间接访存，不如 v1 规整）。
        int    j  = neighbors[k];
        float4 pj = pos[j];

        // 2b. 以下与 v1 完全相同：minimum image、r2、截断判断、LJ 计算、累加。
        float3 d  = minimumImage(make_float3(pi.x - pj.x, pi.y - pj.y, pi.z - pj.z),
                                 box, invBox);
        float r2 = d.x * d.x + d.y * d.y + d.z * d.z;
        if (r2 < rc2) {
            float fOverR, e;
            ljPair(r2, eps, sigma, fOverR, e);
            fi.x += fOverR * d.x;
            fi.y += fOverR * d.y;
            fi.z += fOverR * d.z;
            ei   += e;
        }
    }

    // 第 3 步：写回结果。与 v1 一样，每对算了两次，能量乘 0.5。
    force[i] = fi;
    atomicAdd(energy, 0.5f * ei);
}

void buildNeighborList(const float4* d_pos, const SimParams& p, NeighborList& list) {
    int threads = 128;
    int blocks  = (p.N + threads - 1) / threads;

    // 第一遍：统计每个原子的邻居数。
    // 【练习 1】能否一遍完成？提示：定长行存储，或用 atomicAdd 预留段。
    int* d_counts = nullptr;
    CUDA_CHECK(cudaMalloc(&d_counts, p.N * sizeof(int)));
    countNeighborsKernel<<<blocks, threads>>>(d_pos, p.N, p.box, p.invBox, p.rc2, d_counts);

    // 在 host 上做前缀和，得到 CSR 的 offsets 数组。
    // 实现简单，对这个规模完全够用（GPU 上前缀和也是一种练法）。
    std::vector<int> counts(p.N), offsets(p.N + 1);
    CUDA_CHECK(cudaMemcpy(counts.data(), d_counts, p.N * sizeof(int), cudaMemcpyDeviceToHost));
    offsets[0] = 0;
    for (int i = 0; i < p.N; i++)
        offsets[i + 1] = offsets[i] + counts[i];
    list.totalPairs = offsets[p.N];

    // 按前缀和的结果分配显存，再跑第二遍把邻居下标填进去。
    CUDA_CHECK(cudaMalloc(&list.d_offsets, (p.N + 1) * sizeof(int)));
    CUDA_CHECK(cudaMalloc(&list.d_neighbors, list.totalPairs * sizeof(int)));
    CUDA_CHECK(cudaMemcpy(list.d_offsets, offsets.data(), (p.N + 1) * sizeof(int),
                          cudaMemcpyHostToDevice));
    fillNeighborsKernel<<<blocks, threads>>>(d_pos, p.N, p.box, p.invBox, p.rc2,
                                             list.d_offsets, list.d_neighbors);
    CUDA_CHECK(cudaFree(d_counts));
    CUDA_CHECK(cudaGetLastError());
}

void freeNeighborList(NeighborList& list) {
    cudaFree(list.d_offsets);
    cudaFree(list.d_neighbors);
    list = NeighborList();
}

void ljForceV2(const float4* d_pos, float3* d_force, float* d_energy,
               const SimParams& p, const NeighborList& list) {
    int threads = 128;
    int blocks  = (p.N + threads - 1) / threads;
    ljForceV2Kernel<<<blocks, threads>>>(d_pos, d_force, d_energy,
                                         list.d_offsets, list.d_neighbors,
                                         p.N, p.box, p.invBox, p.rc2, p.epsilon, p.sigma);
}
