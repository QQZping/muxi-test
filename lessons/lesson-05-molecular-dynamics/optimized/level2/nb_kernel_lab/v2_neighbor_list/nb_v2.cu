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

// ---- Level-2 optimization ----
//  [Exercise 1] single-pass fixed-row neighbor list build + compact copy.
//  [Exercise 2] warp-level (64 lanes on C550) energy reduction before one atomicAdd.
#define FULL_WARP_MASK 0xffffffffffffffffULL
#define OPT_ROW_CAP 1024   // max neighbors per atom for this two-phase LJ system (avg ~398)


// ---- [Exercise 4 / self-chosen] GPU cell-list accelerated single-pass build ----
__device__ __forceinline__ int cellIdOf(float4 p, float invCell, int nc) {
    int cx = (int)floorf(p.x * invCell);
    int cy = (int)floorf(p.y * invCell);
    int cz = (int)floorf(p.z * invCell);
    if (cx < 0) cx = 0; if (cx >= nc) cx = nc - 1;
    if (cy < 0) cy = 0; if (cy >= nc) cy = nc - 1;
    if (cz < 0) cz = 0; if (cz >= nc) cz = nc - 1;
    return cx + nc * (cy + nc * cz);
}

__global__ void countCellKernel(const float4* __restrict__ pos, int N,
                                float invCell, int nc, int* __restrict__ cellCount) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    int c = cellIdOf(pos[i], invCell, nc);
    atomicAdd(&cellCount[c], 1);
}

__global__ void fillCellKernel(const float4* __restrict__ pos, int N,
                               float invCell, int nc,
                               int* __restrict__ cellCursor,
                               int* __restrict__ cellAtoms) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    int c = cellIdOf(pos[i], invCell, nc);
    int p = atomicAdd(&cellCursor[c], 1);
    cellAtoms[p] = i;
}

__global__ void buildRowsCellKernel(const float4* __restrict__ pos, int N,
                                    float box, float invBox, float rc2,
                                    float invCell, int nc,
                                    const int* __restrict__ cellStart,
                                    const int* __restrict__ cellAtoms,
                                    int* __restrict__ counts,
                                    int* __restrict__ rows) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    float4 pi = pos[i];
    int cx = (int)floorf(pi.x * invCell);
    int cy = (int)floorf(pi.y * invCell);
    int cz = (int)floorf(pi.z * invCell);
    if (cx < 0) cx = 0; if (cx >= nc) cx = nc - 1;
    if (cy < 0) cy = 0; if (cy >= nc) cy = nc - 1;
    if (cz < 0) cz = 0; if (cz >= nc) cz = nc - 1;
    int cnt = 0;
    for (int dz = -1; dz <= 1; dz++) {
        int nz = (cz + dz + nc) % nc;
        for (int dy = -1; dy <= 1; dy++) {
            int ny = (cy + dy + nc) % nc;
            for (int dx = -1; dx <= 1; dx++) {
                int nx = (cx + dx + nc) % nc;
                int cell = nx + nc * (ny + nc * nz);
                int s = cellStart[cell], e = cellStart[cell + 1];
                for (int p = s; p < e; p++) {
                    int j = cellAtoms[p];
                    if (j == i) continue;
                    float4 pj = pos[j];
                    float3 d = minimumImage(make_float3(pi.x - pj.x, pi.y - pj.y, pi.z - pj.z),
                                            box, invBox);
                    float r2 = d.x * d.x + d.y * d.y + d.z * d.z;
                    if (r2 < rc2) {
                        if (cnt < OPT_ROW_CAP) rows[i * OPT_ROW_CAP + cnt] = j;
                        cnt++;
                    }
                }
            }
        }
    }
    counts[i] = cnt;
}

__global__ void buildRowsKernel(const float4* __restrict__ pos, int N,
                                float box, float invBox, float rc2,
                                int* __restrict__ counts,
                                int* __restrict__ rows) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    float4 pi = pos[i];
    int cnt = 0;
    for (int j = 0; j < N; j++) {
        if (j == i) continue;
        float4 pj = pos[j];
        float3 d  = minimumImage(make_float3(pi.x - pj.x, pi.y - pj.y, pi.z - pj.z),
                                 box, invBox);
        float r2 = d.x * d.x + d.y * d.y + d.z * d.z;
        if (r2 < rc2) {
            if (cnt < OPT_ROW_CAP) rows[i * OPT_ROW_CAP + cnt] = j;
            cnt++;
        }
    }
    counts[i] = cnt;
}

__global__ void compactRowsKernel(const int* __restrict__ counts,
                                  const int* __restrict__ offsets,
                                  const int* __restrict__ rows,
                                  int N, int* __restrict__ neighbors) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    int c = counts[i];
    int src = i * OPT_ROW_CAP;
    int dst = offsets[i];
    for (int k = 0; k < c; k++) neighbors[dst + k] = rows[src + k];
}

__global__ void ljForceV2Kernel(const float4* __restrict__ pos,
                                float3* __restrict__ force,
                                float* __restrict__ energy,
                                const int* __restrict__ offsets,
                                const int* __restrict__ neighbors,
                                int N, float box, float invBox,
                                float rc2, float eps, float sigma) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    bool valid = (i < N);
    float3 fi = make_float3(0.0f, 0.0f, 0.0f);
    float ei = 0.0f;
    if (valid) {
        float4 pi  = pos[i];
        int    end = offsets[i + 1];
        for (int k = offsets[i]; k < end; k++) {
            int    j  = neighbors[k];
            float4 pj = pos[j];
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
        force[i] = fi;
    }
    // warp reduction over 64 lanes (C550 warp size), then one atomicAdd per warp
    float e = valid ? 0.5f * ei : 0.0f;
    for (int off = 32; off > 0; off >>= 1)
        e += __shfl_xor_sync(FULL_WARP_MASK, e, off);
    if ((threadIdx.x & 63) == 0)
        atomicAdd(energy, e);
}


__global__ void countNeighborsCellKernel(const float4* __restrict__ pos, int N,
                                         float box, float invBox, float rc2,
                                         float invCell, int nc,
                                         const int* __restrict__ cellStart,
                                         const int* __restrict__ cellAtoms,
                                         int* __restrict__ counts) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    float4 pi = pos[i];
    int cx = min(max((int)floorf(pi.x * invCell), 0), nc - 1);
    int cy = min(max((int)floorf(pi.y * invCell), 0), nc - 1);
    int cz = min(max((int)floorf(pi.z * invCell), 0), nc - 1);
    int cnt = 0;
    for (int dz = -1; dz <= 1; dz++) {
        int nz = (cz + dz + nc) % nc;
        for (int dy = -1; dy <= 1; dy++) {
            int ny = (cy + dy + nc) % nc;
            for (int dx = -1; dx <= 1; dx++) {
                int nx = (cx + dx + nc) % nc;
                int cell = nx + nc * (ny + nc * nz);
                for (int q = cellStart[cell]; q < cellStart[cell + 1]; q++) {
                    int j = cellAtoms[q];
                    if (j == i) continue;
                    float4 pj = pos[j];
                    float3 d = minimumImage(make_float3(pi.x - pj.x, pi.y - pj.y, pi.z - pj.z), box, invBox);
                    float r2 = d.x * d.x + d.y * d.y + d.z * d.z;
                    if (r2 < rc2) cnt++;
                }
            }
        }
    }
    counts[i] = cnt;
}

__global__ void fillNeighborsCellKernel(const float4* __restrict__ pos, int N,
                                        float box, float invBox, float rc2,
                                        float invCell, int nc,
                                        const int* __restrict__ cellStart,
                                        const int* __restrict__ cellAtoms,
                                        const int* __restrict__ offsets,
                                        int* __restrict__ neighbors) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= N) return;
    float4 pi = pos[i];
    int cx = min(max((int)floorf(pi.x * invCell), 0), nc - 1);
    int cy = min(max((int)floorf(pi.y * invCell), 0), nc - 1);
    int cz = min(max((int)floorf(pi.z * invCell), 0), nc - 1);
    int next = offsets[i];
    for (int dz = -1; dz <= 1; dz++) {
        int nz = (cz + dz + nc) % nc;
        for (int dy = -1; dy <= 1; dy++) {
            int ny = (cy + dy + nc) % nc;
            for (int dx = -1; dx <= 1; dx++) {
                int nx = (cx + dx + nc) % nc;
                int cell = nx + nc * (ny + nc * nz);
                for (int q = cellStart[cell]; q < cellStart[cell + 1]; q++) {
                    int j = cellAtoms[q];
                    if (j == i) continue;
                    float4 pj = pos[j];
                    float3 d = minimumImage(make_float3(pi.x - pj.x, pi.y - pj.y, pi.z - pj.z), box, invBox);
                    float r2 = d.x * d.x + d.y * d.y + d.z * d.z;
                    if (r2 < rc2) neighbors[next++] = j;
                }
            }
        }
    }
}

void buildNeighborList(const float4* d_pos, const SimParams& p, NeighborList& list) {
    int threads = 128;
    int blocks  = (p.N + threads - 1) / threads;

    // --- build GPU cell list (cell size >= rc => 27 neighboring cells cover rc) ---
    int nc = (int)floorf(p.box / p.rc);
    if (nc < 1) nc = 1;
    float invCell = (float)nc / p.box;
    int nCells = nc * nc * nc;
    int* d_cellCount = nullptr; int* d_cellStart = nullptr; int* d_cursor = nullptr;
    int* d_cellAtoms = nullptr;
    CUDA_CHECK(cudaMalloc(&d_cellCount, nCells * sizeof(int)));
    CUDA_CHECK(cudaMemset(d_cellCount, 0, nCells * sizeof(int)));
    countCellKernel<<<blocks, threads>>>(d_pos, p.N, invCell, nc, d_cellCount);
    std::vector<int> cellCount(nCells), cellStart(nCells + 1);
    CUDA_CHECK(cudaMemcpy(cellCount.data(), d_cellCount, nCells * sizeof(int), cudaMemcpyDeviceToHost));
    cellStart[0] = 0;
    for (int c = 0; c < nCells; c++) cellStart[c + 1] = cellStart[c] + cellCount[c];
    CUDA_CHECK(cudaMalloc(&d_cellStart, (nCells + 1) * sizeof(int)));
    CUDA_CHECK(cudaMalloc(&d_cursor, nCells * sizeof(int)));
    CUDA_CHECK(cudaMalloc(&d_cellAtoms, p.N * sizeof(int)));
    CUDA_CHECK(cudaMemcpy(d_cellStart, cellStart.data(), (nCells + 1) * sizeof(int), cudaMemcpyHostToDevice));
    CUDA_CHECK(cudaMemcpy(d_cursor, cellStart.data(), nCells * sizeof(int), cudaMemcpyHostToDevice));
    fillCellKernel<<<blocks, threads>>>(d_pos, p.N, invCell, nc, d_cursor, d_cellAtoms);

    // --- pass A: count neighbors by scanning 27 cells (coalesced CSR layout) ---
    int* d_counts = nullptr;
    CUDA_CHECK(cudaMalloc(&d_counts, p.N * sizeof(int)));
    countNeighborsCellKernel<<<blocks, threads>>>(d_pos, p.N, p.box, p.invBox, p.rc2,
                                                  invCell, nc, d_cellStart, d_cellAtoms, d_counts);
    std::vector<int> counts(p.N), offsets(p.N + 1);
    CUDA_CHECK(cudaMemcpy(counts.data(), d_counts, p.N * sizeof(int), cudaMemcpyDeviceToHost));
    int maxc = 0;
    for (int i = 0; i < p.N; i++) if (counts[i] > maxc) maxc = counts[i];
    (void)maxc;
    offsets[0] = 0;
    for (int i = 0; i < p.N; i++) offsets[i + 1] = offsets[i] + counts[i];
    list.totalPairs = offsets[p.N];

    CUDA_CHECK(cudaMalloc(&list.d_offsets, (p.N + 1) * sizeof(int)));
    CUDA_CHECK(cudaMalloc(&list.d_neighbors, list.totalPairs * sizeof(int)));
    CUDA_CHECK(cudaMemcpy(list.d_offsets, offsets.data(), (p.N + 1) * sizeof(int), cudaMemcpyHostToDevice));
    // --- pass B: fill CSR neighbors by scanning 27 cells ---
    fillNeighborsCellKernel<<<blocks, threads>>>(d_pos, p.N, p.box, p.invBox, p.rc2,
                                                 invCell, nc, d_cellStart, d_cellAtoms,
                                                 list.d_offsets, list.d_neighbors);
    CUDA_CHECK(cudaFree(d_cellCount)); CUDA_CHECK(cudaFree(d_cellStart));
    CUDA_CHECK(cudaFree(d_cursor)); CUDA_CHECK(cudaFree(d_cellAtoms));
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
