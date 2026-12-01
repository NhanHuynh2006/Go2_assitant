#!/bin/bash
# C2 kiem tra khong thut lui (ALGO 01/12): ung vien C2 o nhan thuc mac dinh (go2real-meas), regime go2 gia dinh (vung chet cong,
# nhu results/DEV_spd_L*), va CHAMP (fastsim ban chup, gioi han dong bang muc 0). Dung: final_eval.sh "<cau hinh C2>" ["<cau hinh C2 + dung>"]
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
C2="$1"; C2S="$2"
research/c2/run_matrix.sh c2Fn none "1 2 3" "$C2" ${C2S:+"$C2S"}
# kiem tai lap: C1 qua bo boc db phai trung results/DEV_spd_L1 (seed 0-30)
DB_MODE=gate DB_CAP=0.6,0.3,1.0 DB_LEVEL=1 C2_BASE=db venv/bin/python research/c2/c2_fastsim.py --suite gen --seeds 0-30 --crowd-only --regime go2 \
  --configs "p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5" --jobs 12 --out results/DEV_c2Fg_check > /dev/null 2>&1
for L in 1 2 3; do
  cap=$(venv/bin/python -c "import sys; sys.path.insert(0,'deploy'); from speed_level import LEVELS; print(','.join(map(str,LEVELS[$L])))")
  DB_MODE=gate DB_CAP=$cap DB_LEVEL=$L C2_BASE=db venv/bin/python research/c2/c2_fastsim.py --suite gen --seeds 0-299 --crowd-only --regime go2 \
    --configs "$C2" --jobs 12 --out results/DEV_c2Fg_L$L > results/DEV_c2Fg_L$L.log 2>&1
  echo "go2 L$L xong $(date +%T)"
done
C2_BASE=plain venv/bin/python research/c2/c2_fastsim.py --suite gen --seeds 0-299 --crowd-only --regime champ \
  --configs "p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5" "$C2" --jobs 12 --out results/DEV_c2Fc_L1 > results/DEV_c2Fc_L1.log 2>&1
echo "champ xong $(date +%T)"
echo FINAL HET
