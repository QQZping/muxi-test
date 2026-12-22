// v3：tile 化的 warp 级非键力 kernel（OpenMM 风格简化版）。
//
// v2 留下的问题：一个线程负责一个原子，但每个原子的邻居数不同，
// warp 内 32/64 个线程的循环长度不一致（负载不均），而且读邻居坐标
// 是间接访存（先读下标再读坐标，地址不连续）。这些都是"以线程为
// 单位组织计算"的固有缺陷。
//
// v3 换成"以 warp 为单位组织计算"，仿照 OpenMM 的
// platforms/cuda/src/kernels/nonbonded.cu：
//
// 1. 原子按 TILE_SIZE（= warp 大小，C550 上为 64）分组。
//    一个 "tile" 是一对 block，即 64x64 = 4096 个原子对，
//    一个 warp 负责计算一个 tile——warp 内每个 lane 的工作量
//    完全一致，不存在负载不均。
// 2. 邻居列表按 block 粒度构建：对每一对 block，比较"中心距离减去
//    两个包围球半径"与 rc 的大小，可能相互作用才保留该 tile。
// 3. tile 内部，lane `tgx` 固定持有 atom1 = x*64 + tgx 的数据；
//    y-block 原子的数据通过 __shfl 在 warp 内轮转：64 步之后，
//    每个 lane 都见过 y-block 的所有原子，而累加在 y 原子上的力
//    （f2）恰好轮转回它所属的 lane。全程不使用 shared memory、
//    不需要同步，并且利用牛顿第三定律让每个对只计算一次。
// 4. 对角 tile（x == y）是特例：atom2 的数据本来就在本 warp 里，
//    直接用 __shfl 广播即可。每个有序对计算一次（排除自相互作用），
//    因此能量乘 0.5；atom1 上的力则直接得到完整贡献。
//
#include "nb_v3.h"

// C550 的 warp 有 64 个 lane，因此全 warp 掩码是 64 位。
#define FULL_WARP_MASK 0xffffffffffffffffULL

// __shfl_sync 一次只能交换一个 32/64 位标量，
// 对 float4/float3 需要逐分量交换。下面是一组小封装。
__device__ __forceinline__ float shfl(float v, int src) {
    return __shfl_sync(FULL_WARP_MASK, v, src);
}
__device__ __forceinline__ int shfl(int v, int src) {
    return __shfl_sync(FULL_WARP_MASK, v, src);
}
__device__ __forceinline__ float4 shfl(float4 v, int src) {
    return make_float4(__shfl_sync(FULL_WARP_MASK, v.x, src),
                       __shfl_sync(FULL_WARP_MASK, v.y, src),
                       __shfl_sync(FULL_WARP_MASK, v.z, src),
                       __shfl_sync(FULL_WARP_MASK, v.w, src));
}
__device__ __forceinline__ float3 shfl(float3 v, int src) {
    return make_float3(__shfl_sync(FULL_WARP_MASK, v.x, src),
                       __shfl_sync(FULL_WARP_MASK, v.y, src),
                       __shfl_sync(FULL_WARP_MASK, v.z, src));
}

// ============================================================
// kernel 1：一个 warp 处理一个原子 block，求包围球中心和半径。
// 包围球用于 tile 列表的快速预筛选。
// ============================================================
__global__ void findBlockBoundsKernel(const float4* __restrict__ pos, int N,
                                      float4* __restrict__ blockCenter,
                                      float* __restrict__ blockRadius,
                                      float4* __restrict__ blockMin,
                                      float4* __restrict__ blockMax) {
    int  block = blockIdx.x;
    int  atom  = block * TILE_SIZE + threadIdx.x;   // blockDim.x == TILE_SIZE
    bool valid = atom < N;

    // 第 1 步：每个 lane 读一个原子的坐标。
    // 越界的 lane（原子数不足 64 的尾巴 block）用中性值，
    // 但必须留在 warp 里参与下面的 shuffle 归约。
    float4 p   = valid ? pos[atom] : make_float4(0.0f, 0.0f, 0.0f, 0.0f);
    float3 mn  = make_float3( 1e30f,  1e30f,  1e30f);
    float3 mx  = make_float3(-1e30f, -1e30f, -1e30f);
    if (valid) {
        mn = make_float3(p.x, p.y, p.z);
        mx = mn;
    }

    // 第 2 步：warp 归约求坐标的 min/max（蝶式归约）。
    // __shfl_xor_sync：lane l 与 lane l^off 交换数据，
    // off 从 32 逐步减半，6 轮后所有 lane 都得到全局 min/max。
    for (int off = TILE_SIZE / 2; off > 0; off >>= 1) {
        mn.x = fminf(mn.x, __shfl_xor_sync(FULL_WARP_MASK, mn.x, off));
        mn.y = fminf(mn.y, __shfl_xor_sync(FULL_WARP_MASK, mn.y, off));
        mn.z = fminf(mn.z, __shfl_xor_sync(FULL_WARP_MASK, mn.z, off));
        mx.x = fmaxf(mx.x, __shfl_xor_sync(FULL_WARP_MASK, mx.x, off));
        mx.y = fmaxf(mx.y, __shfl_xor_sync(FULL_WARP_MASK, mx.y, off));
        mx.z = fmaxf(mx.z, __shfl_xor_sync(FULL_WARP_MASK, mx.z, off));
    }

    // 第 3 步：包围球中心取 min/max 的中点，
    // 半径是 block 内原子到中心的最远距离（再做一次 warp 归约求 max）。
    float3 center = make_float3(0.5f * (mn.x + mx.x),
                                0.5f * (mn.y + mx.y),
                                0.5f * (mn.z + mx.z));
    float r2 = 0.0f;
    if (valid) {
        float dx = p.x - center.x, dy = p.y - center.y, dz = p.z - center.z;
        r2 = dx * dx + dy * dy + dz * dz;
    }
    for (int off = TILE_SIZE / 2; off > 0; off >>= 1)
        r2 = fmaxf(r2, __shfl_xor_sync(FULL_WARP_MASK, r2, off));

    // 第 4 步：由 lane 0 把结果写回全局内存。
    if (threadIdx.x == 0) {
        blockCenter[block] = make_float4(center.x, center.y, center.z, 0.0f);
        blockRadius[block] = sqrtf(r2);
        blockMin[block] = make_float4(mn.x, mn.y, mn.z, 0.0f);
        blockMax[block] = make_float4(mx.x, mx.y, mx.z, 0.0f);
    }
}

// [Level-3 opt] exact periodic gap between two axis intervals
__device__ __forceinline__ float axisGap(float amin, float amax,
                                         float bmin, float bmax, float box) {
    float g0 = fmaxf(0.0f, fmaxf(amin - bmax, bmin - amax));
    float gL = fmaxf(0.0f, fmaxf(amin - (bmax - box), (bmin - box) - amax));
    float gR = fmaxf(0.0f, fmaxf(amin - (bmax + box), (bmin + box) - amax));
    return fminf(g0, fminf(gL, gR));
}

// ============================================================
// kernel 2：枚举所有上三角 block 对 (x >= y)，
// [Level-3 opt] 用周期 AABB 最小间距替代包围球和半径的保守判据：
//   仅当 AABB 最小距离 < rc 时保留 tile，剪枝更紧、tile 数更少。
// ============================================================
__global__ void buildTileListKernel(const float4* __restrict__ blockMin,
                                    const float4* __restrict__ blockMax,
                                    int numBlocks, float box, float rc,
                                    int2* __restrict__ tiles,
                                    int* __restrict__ tileCount) {
    // block 对总数（含对角）：numBlocks*(numBlocks+1)/2，grid-stride 循环覆盖。
    long long total  = (long long) numBlocks * (numBlocks + 1) / 2;
    long long stride = (long long) gridDim.x * blockDim.x;
    for (long long idx = blockIdx.x * (long long) blockDim.x + threadIdx.x;
         idx < total; idx += stride) {
        // 第 1 步：把线性索引 idx 反解为上三角对 (x, y)，x >= y。
        // 上三角按行展开的编号公式，与 OpenMM 中相同。
        double nb = (double) numBlocks + 0.5;
        int y = (int) floor(nb - sqrt(nb * nb - 2.0 * (double) idx));
        int x = (int) (idx - (long long) y * numBlocks + (long long) y * (y + 1) / 2);
        if (x < y || x >= numBlocks) {   // 防止浮点舍入误差
            y += (x < y ? -1 : 1);
            x = (int) (idx - (long long) y * numBlocks + (long long) y * (y + 1) / 2);
        }

        // 第 2 步：[Level-3 opt] 周期 AABB 预筛选。
        // 对 x/y/z 各轴求两个区间在 0/±box 平移下的最小间隙，
        // 若三轴间隙平方和 < rc^2 才保留 tile（比球-半径判据更紧）。
        float4 amin = blockMin[x], amax = blockMax[x];
        float4 bmin = blockMin[y], bmax = blockMax[y];
        float gx = axisGap(amin.x, amax.x, bmin.x, bmax.x, box);
        float gy = axisGap(amin.y, amax.y, bmin.y, bmax.y, box);
        float gz = axisGap(amin.z, amax.z, bmin.z, bmax.z, box);
        if (gx * gx + gy * gy + gz * gz < rc * rc) {
            // 第 3 步：追加到 tile 列表。atomicAdd 取得写入位置，
            // 各线程并发追加互不冲突（列表内顺序不确定，但不影响正确性）。
            int t = atomicAdd(tileCount, 1);
            tiles[t] = make_int2(x, y);
        }
    }
}

// ============================================================
// kernel 3：力计算主体。一个 warp 处理一个 tile。
// ============================================================
__global__ void ljForceV3Kernel(const float4* __restrict__ pos,
                                float3* __restrict__ force,
                                float* __restrict__ energy,
                                const int2* __restrict__ tiles,
                                const int* __restrict__ numTiles,
                                int N, float box, float invBox,
                                float rc2, float eps, float sigma) {
    // 第 1 步：算出本线程在 warp 内的 lane 号、全局 warp 号、warp 总数。
    // 之后以 warp 为单位领取 tile（grid-stride 循环）。
    const int lane       = threadIdx.x & (TILE_SIZE - 1);
    const int warp       = (blockIdx.x * blockDim.x + threadIdx.x) / TILE_SIZE;
    const int totalWarps = (blockDim.x * gridDim.x) / TILE_SIZE;
    const int nTiles     = numTiles[0];

    float energyAcc = 0.0f;   // 本线程的能量累加器，最后一次性写回

    for (int t = warp; t < nTiles; t += totalWarps) {
        // 第 2 步：读出本 warp 负责的 tile (x, y)，
        // 每个 lane 持有 x-block 中的一个原子 atom1。
        // 同一 warp 的 64 个 lane 读 pos[x*64 .. x*64+63]，地址连续，
        // 是完美的合并访存（coalesced load）。
        const int2 tile   = tiles[t];
        const int  atom1  = tile.x * TILE_SIZE + lane;
        const bool valid1 = atom1 < N;
        float4 p1 = valid1 ? pos[atom1] : make_float4(0.0f, 0.0f, 0.0f, 0.0f);
        float3 f1 = make_float3(0.0f, 0.0f, 0.0f);   // atom1 的力累加器（寄存器）

        if (tile.x == tile.y) {
            // ---- 对角 tile：两个 block 是同一个 ----
            // atom2 的数据就在本 warp 各 lane 的 p1 里，
            // 不需要读全局内存，用 __shfl 广播即可。
            float etile = 0.0f;
            for (int j = 0; j < TILE_SIZE; j++) {
                // 3a. 第 j 轮：所有 lane 取 lane j 的坐标作为 atom2。
                int    atom2 = tile.x * TILE_SIZE + j;
                float4 p2    = shfl(p1, j);

                // 3b. 跳过自身（atom2 == atom1）和越界原子。
                if (valid1 && atom2 < N && atom2 != atom1) {
                    // 3c. 与 v1/v2 相同的对计算：minimum image、r2、截断、LJ。
                    float3 d  = minimumImage(make_float3(p1.x - p2.x, p1.y - p2.y, p1.z - p2.z),
                                             box, invBox);
                    float  r2 = d.x * d.x + d.y * d.y + d.z * d.z;
                    if (r2 < rc2) {
                        float fOverR, e;
                        ljPair(r2, eps, sigma, fOverR, e);
                        // 3d. 力只累加到 atom1 上。虽然 (i,j) 和 (j,i)
                        // 各算了一遍，但两遍分别累加到 i 和 j 自己的寄存器里，
                        // 所以力天然是正确的，不需要额外处理。
                        f1.x += fOverR * d.x;
                        f1.y += fOverR * d.y;
                        f1.z += fOverR * d.z;
                        etile += e;
                    }
                }
            }
            // 每个无序对被两个方向各算一次，能量乘 0.5。
            energyAcc += 0.5f * etile;
            // 对角 tile 只写 atom1 的力。
            if (valid1)
                atomicAddForce(force, atom1, f1);
        } else {
            // ---- 非对角 tile：y-block 数据在 warp 内轮转 ----
            // 初始时 lane l 持有 y-block 的第 l 个原子（同样是合并访存）。
            const int atom2Home = tile.y * TILE_SIZE + lane;   // 本 lane 拥有的原子
            int   valid2 = atom2Home < N;
            float4 p2 = valid2 ? pos[atom2Home] : make_float4(0.0f, 0.0f, 0.0f, 0.0f);
            float3 f2 = make_float3(0.0f, 0.0f, 0.0f);   // 轮转中的 atom2 的力
            float  etile = 0.0f;

            for (int j = 0; j < TILE_SIZE; j++) {
                // 4a. 第 j 轮：本 lane 的 p2 是 y-block 第 (lane+j)%64 个原子。
                // valid2 跟着 p2 一起轮转，标记当前这个 atom2 是否越界。
                if (valid1 && valid2) {
                    float3 d  = minimumImage(make_float3(p1.x - p2.x, p1.y - p2.y, p1.z - p2.z),
                                             box, invBox);
                    float  r2 = d.x * d.x + d.y * d.y + d.z * d.z;
                    if (r2 < rc2) {
                        float fOverR, e;
                        ljPair(r2, eps, sigma, fOverR, e);
                        // 4b. 利用牛顿第三定律：atom1 受力 +F，atom2 受力 -F。
                        // f1 留在本 lane（atom1 固定），f2 跟着 p2 轮转。
                        // 每个无序对只计算一次——这是相对 v2 省一半算力的关键。
                        f1.x += fOverR * d.x;
                        f1.y += fOverR * d.y;
                        f1.z += fOverR * d.z;
                        f2.x -= fOverR * d.x;
                        f2.y -= fOverR * d.y;
                        f2.z -= fOverR * d.z;
                        etile += e;
                    }
                }
                // 4c. 轮转：每个 lane 从 lane+1 接收数据（src 超过 63 自动回绕）。
                // 坐标、力、有效标记必须一起转。64 轮之后，所有数据
                // 恰好回到属主 lane——f2 也就回到了正确原子对应的 lane 上。
                p2     = shfl(p2, lane + 1);
                f2     = shfl(f2, lane + 1);
                valid2 = shfl(valid2, lane + 1);
            }
            // 每个无序对只算了一次，能量不乘系数。
            energyAcc += etile;

            // 4d. 写回力。atom1 的力在本 lane 寄存器里；
            // atom2 的力（f2）轮转 64 步后已对齐 atom2Home。
            // 同一个原子会出现在多个 tile 中（被不同 warp 计算），
            // 所以必须用 atomicAdd 累加，不能直接写。
            if (valid1)
                atomicAddForce(force, atom1, f1);
            if (atom2Home < N)
                atomicAddForce(force, atom2Home, f2);
        }
    }

    // 第 5 步：把本线程跨 tile 累加的能量一次性加到全局标量。
    // 能量先在 warp 内归约，再由 lane 0 做一次原子加。
    // 否则数百万线程各自 atomicAdd float 会在大能量（正值、无抵消）
    // 场景下把舍入误差放大到 1e-4 量级——这正是 OpenMM 选择定点数累加的原因。
    for (int off = TILE_SIZE / 2; off > 0; off >>= 1)
        energyAcc += __shfl_xor_sync(FULL_WARP_MASK, energyAcc, off);
    if (lane == 0)
        atomicAdd(energy, energyAcc);
}

void buildTileList(const float4* d_pos, const SimParams& p, TileList& tl) {
    // 原子按 64 个一组分 block，组数向上取整。
    tl.numBlocks = (p.N + TILE_SIZE - 1) / TILE_SIZE;

    // kernel 1：计算每个 block 的包围球。
    CUDA_CHECK(cudaMalloc(&tl.d_blockCenter, tl.numBlocks * sizeof(float4)));
    CUDA_CHECK(cudaMalloc(&tl.d_blockRadius, tl.numBlocks * sizeof(float)));
    CUDA_CHECK(cudaMalloc(&tl.d_blockMin, tl.numBlocks * sizeof(float4)));
    CUDA_CHECK(cudaMalloc(&tl.d_blockMax, tl.numBlocks * sizeof(float4)));
    findBlockBoundsKernel<<<tl.numBlocks, TILE_SIZE>>>(d_pos, p.N,
                                                       tl.d_blockCenter, tl.d_blockRadius,
                                                       tl.d_blockMin, tl.d_blockMax);

    // tile 数上界就是全部上三角 block 对，按上界分配显存。
    long long maxTiles = (long long) tl.numBlocks * (tl.numBlocks + 1) / 2;
    CUDA_CHECK(cudaMalloc(&tl.d_tiles, maxTiles * sizeof(int2)));
    CUDA_CHECK(cudaMalloc(&tl.d_numTiles, sizeof(int)));
    CUDA_CHECK(cudaMemset(tl.d_numTiles, 0, sizeof(int)));

    // kernel 2：包围球筛选，构建 tile 列表。
    int threads = 256;
    long long blocks = (maxTiles + threads - 1) / threads;
    if (blocks > 65535) blocks = 65535;
    buildTileListKernel<<<(int) blocks, threads>>>(tl.d_blockMin, tl.d_blockMax,
                                                   tl.numBlocks, p.box, p.rc,
                                                   tl.d_tiles, tl.d_numTiles);
    // 把 tile 数拷回 host，用于力 kernel 的启动配置。
    CUDA_CHECK(cudaMemcpy(&tl.numTiles, tl.d_numTiles, sizeof(int), cudaMemcpyDeviceToHost));
    CUDA_CHECK(cudaGetLastError());
}

void freeTileList(TileList& tl) {
    cudaFree(tl.d_tiles);
    cudaFree(tl.d_numTiles);
    cudaFree(tl.d_blockCenter);
    cudaFree(tl.d_blockRadius);
    cudaFree(tl.d_blockMin);
    cudaFree(tl.d_blockMax);
    tl = TileList();
}

void ljForceV3(const float4* d_pos, float3* d_force, float* d_energy,
               const SimParams& p, const TileList& tl) {
    if (tl.numTiles == 0) return;
    const int threads  = 256;                    // 每个 block 4 个 warp
    int warpsNeeded    = tl.numTiles;            // 理想情况：一个 warp 一个 tile
    int blocks         = (warpsNeeded * TILE_SIZE + threads - 1) / threads;
    if (blocks > 65535) blocks = 65535;          // 其余部分由 grid-stride 循环覆盖
    ljForceV3Kernel<<<blocks, threads>>>(d_pos, d_force, d_energy,
                                         tl.d_tiles, tl.d_numTiles,
                                         p.N, p.box, p.invBox, p.rc2, p.epsilon, p.sigma);
}
