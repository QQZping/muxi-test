#!/bin/bash
set -uo pipefail
cd /data/AI4S-Practice/lesson-05
mkdir -p logs
{
echo "=== mx-smi ==="; mx-smi 2>&1
echo "=== /opt/maca/Version.txt ==="; cat /opt/maca/Version.txt 2>&1
echo "=== mxcc --version ==="; /opt/maca/mxgpu_llvm/bin/mxcc --version 2>&1
echo "=== cu-bridge dirs ==="; ls -d /opt/maca/tools/cu-bridge/include /opt/maca/tools/cu-bridge/lib 2>&1
echo "=== python ==="; python --version 2>&1
echo "=== torch GPU test ==="; python -c 'import torch; print(torch.__version__, flush=True); print((torch.ones(1, device="cuda") + 1).item())' 2>&1
} | tee logs/00_env_check.txt
cd nb_kernel_lab
echo "=== make $(date -Is) ==="
make 2>&1 | tee ../logs/01_make.txt
ls -l nb_lab 2>&1 | tee -a ../logs/01_make.txt
echo "=== ./nb_lab -v 1 $(date -Is) ==="
./nb_lab -v 1 2>&1 | tee ../logs/02_run_v1.txt
echo "=== ./nb_lab -v 2 $(date -Is) ==="
./nb_lab -v 2 2>&1 | tee ../logs/03_run_v2.txt
echo "=== ./nb_lab -v 3 $(date -Is) ==="
./nb_lab -v 3 2>&1 | tee ../logs/04_run_v3.txt
echo "=== ./nb_lab (all + summary) $(date -Is) ==="
./nb_lab 2>&1 | tee ../logs/05_run_all_summary.txt
echo "ALL_DONE $(date -Is)"
