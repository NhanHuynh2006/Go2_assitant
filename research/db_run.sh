#!/bin/bash
# THAM DO 29/11: vung chet that x C1/B1 (xem research/db_fastsim.py). DEV seed 0-299 crowd-only, regime go2.
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
CF=("p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5")
run() { # ten mode cap lift
  echo "$(date +%T) bat dau $1"
  DB_MODE=$2 DB_CAP=$3 DB_LIFT=$4 venv/bin/python research/db_fastsim.py --suite gen --seeds 0-299 --crowd-only --regime go2 \
    --configs "${CF[@]}" --jobs 14 --out results/DEV_db_$1 > results/DEV_db_$1.log 2>&1
  echo "$(date +%T) xong $1"
}
run none   none 0.3,0.15,0.5 0
run gate   gate 0.3,0.15,0.5 0
run axis   axis 0.3,0.15,0.5 0
run axisL  axis 0.3,0.15,0.5 0.4
run axisH  axis 0.5,0.15,0.8 0
run axisHL axis 0.5,0.15,0.8 0.4
echo "$(date +%T) HET"
