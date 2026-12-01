#!/bin/bash
# C2 (ALGO 01/12): sau A2 -> chinh lop dung (P0 muc 1) -> vet P0 cho Buoc 0 -> vong B.
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
while ps -p 54384 > /dev/null; do sleep 10; done
echo "A2 HET $(date +%T)"
C1S="p3+geo-haz+gcv~t3~nl~cs~stopm:ppl=32;ppl_len=0.5"; B1S="mppi~t3~nl~cs~stopm:ppl=100;ppl_len=0.5"
for g in "gA sig_v=0,m_ppl=0,h_chosen=0.6,h_opt=1.0" "gB sig_v=0,m_ppl=0,h_chosen=0.5,h_opt=0.8" "gC sig_v=0.05,m_ppl=0,h_chosen=0.8,h_opt=1.2"; do
  set -- $g
  C2_GUARD=$2 research/c2/run_matrix.sh c2p0$1 l1 "1" "$C1S" "$B1S"
done
echo "GUARD HET $(date +%T)"
for L in 1 3; do
  cap=$(venv/bin/python -c "import sys; sys.path.insert(0,'deploy'); from speed_level import LEVELS; print(','.join(map(str,LEVELS[$L])))")
  C2_PERC=l1 C2_PR=1.8 C2_POFF=0.3 C2_PON=0.5 C2_TRACE=/home/nhanhuynh/Documents/Go2_assitant/results/c2_traces/trp0_L$L C2_BASE=g2r G2R_LAG=meas DB_CAP=$cap DB_LEVEL=$L venv/bin/python research/c2/c2_fastsim.py --suite gen --seeds 0-299 --crowd-only --regime go2real --configs "p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5" --jobs 12 --out /home/nhanhuynh/Documents/Go2_assitant/results/c2_traces/trp0run_L$L > /dev/null 2>&1
  echo "trace L$L xong $(date +%T)"
done
echo "TRACE HET $(date +%T)"
research/c2/batchB.sh /home/nhanhuynh/Documents/Go2_assitant/results/c2_traces
