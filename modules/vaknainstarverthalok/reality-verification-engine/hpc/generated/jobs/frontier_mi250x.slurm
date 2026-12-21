#!/bin/bash
#SBATCH --job-name=bica_frontier_mi250x
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=8
#SBATCH --cpus-per-task=7
#SBATCH -S 8
#SBATCH --time=02:00:00
#SBATCH --output=logs/frontier_%j.out
# Frontier (MI250X / Slurm + Orion Lustre)
set -euo pipefail
mkdir -p "$MEMBERWORK/bica_archive_out"
lfs setstripe -p capacity -c 8 "$MEMBERWORK/bica_archive_out"
export OMP_NUM_THREADS=7
export POLICY_ANCHOR=FLA-POL-2026-ZA01
OMP_NUM_THREADS=7 srun -N1 -n8 -c7 --gpus-per-task=1 --gpu-bind=closest   python3 reality_terminal.py   --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}"   --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
