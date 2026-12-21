#!/bin/bash
#SBATCH -A GEO001
#SBATCH -J sovereign_alphafold_vasp
#SBATCH -p batch
#SBATCH -N 4
#SBATCH -t 02:00:00
#SBATCH -S 8
#SBATCH -o frontier_%j.out
# Target: OLCF Frontier (AMD MI250X / Slingshot-11 / Orion Lustre)
set -euo pipefail
module load PrgEnv-amd rocm/6.2.0 cray-mpich
mkdir -p "$MEMBERWORK/sovereign_run"
lfs setstripe -p capacity -c 8 "$MEMBERWORK/sovereign_run"
export OMP_NUM_THREADS=7
export MPICH_GPU_SUPPORT_ENABLED=1
srun -N4 -n32 -c7 --gpus-per-task=1 --gpu-bind=closest ./run_sovereign_workload.sh
