#!/bin/bash
#SBATCH --account=project_465000001
#SBATCH --partition=standard-g
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=8
#SBATCH --gpus-per-node=8
#SBATCH --time=01:00:00
# Target: LUMI-G (AMD MI250X / Slingshot-11 / Trento CPU binding / cotainr)
set -euo pipefail
export MPICH_GPU_SUPPORT_ENABLED=1
export OMP_NUM_THREADS=7
srun --cpu-bind=map_cpu:49,57,17,25,1,9,33,41 singularity exec sovereign_env.sif ./run_pinn_dft.sh
