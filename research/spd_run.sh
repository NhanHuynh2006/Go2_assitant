#!/bin/bash
# THAM DO 29/11 (nguoi dung yeu cau): nhieu nac toc do toi toc do toi da cua Go2 o dang di thuong (SDK Move vx <= 3.8).
# Bo dieu khien dong bang, chi doi gioi han qua deploy/speed_level.py (dung chung voi cho that) + kep bridge cung muc; vy tang theo nac (nguoi dung 30/11: khong giu 0.15).
# Vung chet "cong" do tren cho that. DEV seed 0-299 crowd-only, regime go2 (vsat 1.5-3.5 m/s).
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
until grep -q HET results/DEV_db_run.log; do sleep 30; done
CF=("p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5")
for L in 1 2 3 4 5 6 7; do
  cap=$(venv/bin/python -c "import sys; sys.path.insert(0,'deploy'); from speed_level import LEVELS; print(','.join(map(str,LEVELS[$L])))")
  echo "$(date +%T) bat dau nac$L cap $cap"
  DB_MODE=gate DB_CAP=$cap DB_LEVEL=$L venv/bin/python research/db_fastsim.py --suite gen --seeds 0-299 --crowd-only --regime go2 \
    --configs "${CF[@]}" --jobs 14 --out results/DEV_spd_L$L > results/DEV_spd_L$L.log 2>&1
  echo "$(date +%T) xong nac$L"
done
echo "$(date +%T) HET"
