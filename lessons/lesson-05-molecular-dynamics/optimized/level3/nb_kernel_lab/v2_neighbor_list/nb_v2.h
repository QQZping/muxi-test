#pragma once
#include "system.h"

// v2：Verlet 邻居列表（CSR 格式），只构建一次，力计算 kernel
// 力计算复杂度降为 O(N*k)，k 为截断半径内的平均邻居数。
struct NeighborList {
    int* d_offsets   = nullptr;   // N+1 项，前缀和
    int* d_neighbors = nullptr;   // totalPairs 项，邻居原子索引
    int  totalPairs  = 0;
};

void buildNeighborList(const float4* d_pos, const SimParams& p, NeighborList& list);
void freeNeighborList(NeighborList& list);
void ljForceV2(const float4* d_pos, float3* d_force, float* d_energy,
               const SimParams& p, const NeighborList& list);
