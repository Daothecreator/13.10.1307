#!/bin/bash
#SBATCH --job-name=bica_lumi_mi250x
#SBATCH --partition=standard-g
#SBATCH --nodes=4
#SBATCH --ntasks-per-node=8
#SBATCH --gpus-per-node=8
#SBATCH --time=02:00:00
#SBATCH --output=logs/lumi_%j.out
# LUMI (MI250X / Slingshot-11): Trento exact core map + cotainr Conda image
set -euo pipefail
export MPICH_GPU_SUPPORT_ENABLED=1
export POLICY_ANCHOR=FLA-POL-2026-ZA01
srun --cpu-bind=map_cpu:49,57,17,25,1,9,33,41   singularity exec containers/lumi_cotainr_env.sif   python3 reality_terminal.py   --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}"   --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
