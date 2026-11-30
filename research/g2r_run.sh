#!/bin/bash
# THAM DO 30/11 (agent DYN): regime go2real = dong hoc robot thuc do giai doan 1-3 (dyn/fit_real2.py -> dyn/results/fit2_s123.json,
# mo hinh M7 wgate_ro, moi luot 1 mau bootstrap x sai so thang odom). Cung thiet lap voi research/spd_run.sh (nac 1-3), DEV seed 0-299
# crowd-only, de ghep cap voi results/DEV_spd_L{1,2,3} (regime go2 + cong gia dinh). Tong hop: research/db_analyze.py spd_L1 g2r_L1 ...
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
CF=("p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5")
for L in 1 2 3; do
  cap=$(venv/bin/python -c "import sys; sys.path.insert(0,'deploy'); from speed_level import LEVELS; print(','.join(map(str,LEVELS[$L])))" 2>/dev/null)
  echo "$(date +%T) bat dau nac$L cap $cap"
  DB_CAP=$cap DB_LEVEL=$L venv/bin/python research/go2real_fastsim.py --suite gen --seeds 0-299 --crowd-only --regime go2real \
    --configs "${CF[@]}" --jobs 12 --out results/DEV_g2r_L$L > results/DEV_g2r_L$L.log 2>&1
  echo "$(date +%T) xong nac$L"
done
echo "$(date +%T) HET"
