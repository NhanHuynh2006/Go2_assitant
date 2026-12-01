#!/bin/bash
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
while ps -p 98425 > /dev/null; do sleep 10; done
echo "GUARD HET $(date +%T)"
for L in 1 3; do
  cap=$(venv/bin/python -c "import sys; sys.path.insert(0,'deploy'); from speed_level import LEVELS; print(','.join(map(str,LEVELS[$L])))")
  C2_PERC=l1 C2_PR=1.8 C2_POFF=0.3 C2_PON=0.5 C2_TRACE=/home/nhanhuynh/Documents/Go2_assitant/results/c2_traces/trp0_L$L C2_BASE=g2r G2R_LAG=meas DB_CAP=$cap DB_LEVEL=$L venv/bin/python research/c2/c2_fastsim.py --suite gen --seeds 0-299 --crowd-only --regime go2real --configs "p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5" "mppi~t3~nl~cs:ppl=100;ppl_len=0.5" --jobs 12 --out /home/nhanhuynh/Documents/Go2_assitant/results/c2_traces/trp0run_L$L > /dev/null 2>&1
  echo "trace L$L xong $(date +%T)"
done
echo "TRACE HET $(date +%T)"
C1S="p3+geo-haz+gcv~t3~nl~cs~stopm:ppl=32;ppl_len=0.5"; B1S="mppi~t3~nl~cs~stopm:ppl=100;ppl_len=0.5"
C2_GUARD=sig_v=0,m_ppl=0,h_chosen=0.6,h_opt=1.0,plan=1 research/c2/run_matrix.sh c2p0gD l1 "2 3" "$C1S" "$B1S"
C2_GUARD=sig_v=0,m_ppl=0,h_chosen=0.6,h_opt=1.0,plan=1 research/c2/run_matrix.sh c2ngD none "1 2 3" "$C1S" "$B1S"
echo "GD HET $(date +%T)"
research/c2/batchB.sh /home/nhanhuynh/Documents/Go2_assitant/results/c2_traces
