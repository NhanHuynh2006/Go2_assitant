#!/bin/bash
# THAM DO 30/11 (coordinator): nhu g2r_lag_run.sh nhung G2R_LAG=meas = tre/tau DO tu buoc lenh (dyn/step_latency.py).
# Kiem do nhay: twist odom phan ung qua nhanh (~30 ms) nen tre/tau khop tu odom co the lac quan.
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
true
CF=("p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5")
for L in 1 2 3; do
  cap=$(venv/bin/python -c "import sys; sys.path.insert(0,'deploy'); from speed_level import LEVELS; print(','.join(map(str,LEVELS[$L])))" 2>/dev/null)
  echo "$(date +%T) bat dau nac$L cap $cap"
  G2R_LAG=meas DB_CAP=$cap DB_LEVEL=$L venv/bin/python research/go2real_fastsim.py --suite gen --seeds 0-299 --crowd-only --regime go2real \
    --configs "${CF[@]}" --jobs 12 --out results/DEV_g2rmeas_L$L > results/DEV_g2rmeas_L$L.log 2>&1
  echo "$(date +%T) xong nac$L"
done
echo "$(date +%T) HET"
