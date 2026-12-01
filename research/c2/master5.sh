#!/bin/bash
# C2 vong C (ALGO 01/12): chinh tham so C1 cho P0/than nhanh + nho/tam manh hon; B1 them 5 bien the (cung ngan sach).
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
while ps -p 99232 > /dev/null; do sleep 10; done
echo "B HET $(date +%T)"
H="c2+geo-haz+gcv~t3~nl~cs"
research/c2/run_matrix.sh c2C l1 "1 2 3" "$H:ppl=32;ppl_len=0.8" "$H:ppl=32;ppl_len=0.5;g_len=0.25" "$H:ppl=32;ppl_len=0.5;w_geo=80"   "$H:ppl=32;ppl_len=0.5;g_tau=2.0" "c2+geo-haz+gcv+mem+tent~t3~nl~cs:ppl=32;ppl_len=0.5;gw=1.0;mem=2.5"
research/c2/run_matrix.sh b1C l1 "1 2 3" "mppi~t3~nl~cs:ppl=200;ppl_len=0.8" "mppi~t3~nl~cs:ppl=100;ppl_len=1.0" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5;T=36"   "mppi~t3~nl~cs:ppl=100;ppl_len=0.5;K=1200" "mppi~t3~nl~cs:ppl=150;ppl_len=0.8;sig=1.5"
echo "C HET $(date +%T)"
