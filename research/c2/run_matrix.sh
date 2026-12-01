#!/bin/bash
# C2 (agent ALGO 30/11): chay mot tap cau hinh o cac muc toc do, go2real-meas, DEV seed 0-299 crowd-only.
# Dung: run_matrix.sh <ten_thu_muc> <perc: none|l1> <muc "1 2 3"> <cau hinh...>
# P0 (l1): C2_PR=1.8 C2_POFF=0.3 C2_PON=0.5 (hieu chinh: research/c2/perc_calib.py, xac nhan 1,63 m, ton tai 1,4 s)
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
NAME=$1; PERC=$2; LEVELS=$3; shift 3
for L in $LEVELS; do
  cap=$(venv/bin/python -c "import sys; sys.path.insert(0,'deploy'); from speed_level import LEVELS; print(','.join(map(str,LEVELS[$L])))")
  echo "$(date +%T) $NAME L$L bat dau"
  if [ "$PERC" = l1 ]; then export C2_PERC=l1 C2_PR=1.8 C2_POFF=0.3 C2_PON=0.5; else unset C2_PERC; fi
  C2_GLOG=$PWD/results/DEV_${NAME}_L$L.guard.jsonl C2_BASE=g2r G2R_LAG=meas DB_CAP=$cap DB_LEVEL=$L venv/bin/python research/c2/c2_fastsim.py \
    --suite gen --seeds 0-299 --crowd-only --regime go2real --configs "$@" --jobs 12 --out results/DEV_${NAME}_L$L > results/DEV_${NAME}_L$L.log 2>&1
  echo "$(date +%T) $NAME L$L xong"
done
