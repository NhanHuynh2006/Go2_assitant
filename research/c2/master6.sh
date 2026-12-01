#!/bin/bash
cd ~/Documents/Go2_assitant
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
while ps -p 141446 > /dev/null; do sleep 10; done
echo "C HET $(date +%T)"
C2="c2+geo-haz+gcv+mem+tent~t3~nl~cs:ppl=32;ppl_len=0.5;gw=1.0;mem=2.5"
C2S="c2+geo-haz+gcv+mem+tent+stop~t3~nl~cs:ppl=32;ppl_len=0.5;gw=1.0;mem=2.5"
research/c2/run_matrix.sh c2Fp l1 "1 2 3" "$C2S"
research/c2/final_eval.sh "$C2" "$C2S"
