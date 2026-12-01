#!/bin/bash
# C2 vong B (agent ALGO 30/11): ung vien C2 tren go2real-meas + P0, muc 1-3; B1 chinh lai cung ngan sach.
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
S=$1
mkdir -p $S
# kiem khoi: moi co moi, 20 the gioi, phai khong co EXC
rm -rf $S/smkB
C2_PERC=l1 C2_PR=1.8 C2_POFF=0.3 C2_PON=0.5 C2_BASE=g2r G2R_LAG=meas DB_CAP=1.0,0.5,1.5 DB_LEVEL=3 venv/bin/python research/c2/c2_fastsim.py --suite gen --seeds 0-25 --crowd-only --regime go2real \
  --configs "c2+geo-haz+gcv+mem~t3~nl~cs:ppl=32;ppl_len=0.5" "c2+geo-haz+gcv+tent~t3~nl~cs:ppl=32;ppl_len=0.5" "c2+geo-haz+gcv+esc~t3~nl~cs:ppl=32;ppl_len=0.5" \
  "c2+geo-haz+gcv+cal~t3~nl~cs:ppl=32;ppl_len=0.5" "c2+geo-haz+gcv+vis~t3~nl~cs:ppl=32;ppl_len=0.5" "c2+geo-haz+gcv+mem+tent+stop~t3~nl~cs:ppl=32;ppl_len=0.5" --jobs 12 --out $S/smkB > /dev/null 2>&1
if cat $S/smkB/w*.csv | grep -q ",EXC"; then echo "SMOKE EXC"; grep -h -A3 Traceback $S/smkB/err_*.log | head -20; echo HET; exit 1; fi
echo "smoke ok $(date +%T)"
research/c2/run_matrix.sh c2B l1 "1 2 3" \
  "c2+geo-haz+gcv+mem~t3~nl~cs:ppl=32;ppl_len=0.5" "c2+geo-haz+gcv+tent~t3~nl~cs:ppl=32;ppl_len=0.5" "c2+geo-haz+gcv+esc~t3~nl~cs:ppl=32;ppl_len=0.5" \
  "c2+geo-haz+gcv+cal~t3~nl~cs:ppl=32;ppl_len=0.5" "c2+geo-haz+gcv+vis~t3~nl~cs:ppl=32;ppl_len=0.5"
research/c2/run_matrix.sh b1B l1 "1 2 3" \
  "mppi~t3~nl~cs:ppl=32;ppl_len=0.5" "mppi~t3~nl~cs:ppl=150;ppl_len=0.5" "mppi~t3~nl~cs:ppl=100;ppl_len=0.8" \
  "mppi~t3~nl~cs:ppl=100;ppl_len=0.3" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5;sig=1.5"
echo HET
