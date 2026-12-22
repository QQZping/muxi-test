#!/bin/bash
set -uo pipefail
cd /data/AI4S-Practice/lesson-03
mkdir -p outputs logs
ENVCHECK='
import boltz, torch, triton
print("Boltz-2 Version:", boltz.__version__)
print("Torch Version:", torch.__version__)
print("Triton Version:", triton.__version__)
print("GPU Ready:", torch.cuda.is_available())
'
echo "=== [1/4] environment check (before) $(date -Is) ==="
python -c "$ENVCHECK" 2>&1 | tee logs/00_env_check_before.txt
echo "=== [2/4] baseline: python boltz_e2e.py --no-cueq --profile $(date -Is) ==="
python boltz_e2e.py --no-cueq --profile 2>&1 | tee logs/01_vanilla_run.txt
echo "=== [3/4] install mcequivariance_lite wheel + env check (after) $(date -Is) ==="
python -m pip install ./mcequivariance_lite-0.1.0-py3-none-any.whl 2>&1 | tee logs/02_install_mceq.txt
python -c "$ENVCHECK" 2>&1 | tee logs/03_env_check_after.txt
echo "=== [4/4] optimized: python boltz_e2e.py --cueq --profile $(date -Is) ==="
python boltz_e2e.py --cueq --profile 2>&1 | tee logs/04_cueq_run.txt
echo "=== outputs ==="
find outputs -maxdepth 2 -type f | sort | tee logs/05_outputs_list.txt
echo "ALL_DONE $(date -Is)"
