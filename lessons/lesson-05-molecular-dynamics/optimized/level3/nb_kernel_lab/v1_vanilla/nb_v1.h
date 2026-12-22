#pragma once
#include "system.h"

// v1：vanilla 全对遍历 kernel，一个线程负责一个原子，O(N^2)。
void ljForceV1(const float4* d_pos, float3* d_force, float* d_energy, const SimParams& p);
