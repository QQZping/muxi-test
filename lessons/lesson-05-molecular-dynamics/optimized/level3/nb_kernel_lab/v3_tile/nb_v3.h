#pragma once
#include "system.h"

// v3：tile 化的 warp 级 kernel，仿照 OpenMM 的 computeNonbonded 简化而来：
//   - 只算 LJ，无 exclusion、无电荷、无 singlePairs；
//   - TILE_SIZE = warp 大小 = 64；
//   - 邻居列表按 64 原子的 block 粒度构建，用包围球做预筛选；
//     力 kernel 内再逐对判断 r2 < rc2。
#define TILE_SIZE 64

struct TileList {
    int2*   d_tiles       = nullptr;   // 相互作用的 block 对 (x, y)，x >= y
    int*    d_numTiles    = nullptr;   // device 端计数器，力 kernel 直接读取
    float4* d_blockCenter = nullptr;   // 每个 block 的包围球中心（保留）
    float*  d_blockRadius = nullptr;   // 每个 block 的包围球半径（保留）
    float4* d_blockMin    = nullptr;   // [Level-3 opt] 每个 block 的 AABB min xyz
    float4* d_blockMax    = nullptr;   // [Level-3 opt] 每个 block 的 AABB max xyz
    int     numBlocks     = 0;
    int     numTiles      = 0;         // host 端副本，用于配置 kernel 启动参数
};

void buildTileList(const float4* d_pos, const SimParams& p, TileList& tl);
void freeTileList(TileList& tl);
void ljForceV3(const float4* d_pos, float3* d_force, float* d_energy,
               const SimParams& p, const TileList& tl);
