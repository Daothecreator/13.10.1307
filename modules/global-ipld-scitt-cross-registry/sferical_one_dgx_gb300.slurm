#!/bin/bash
#SBATCH --job-name=bica_reality_gb300
#SBATCH --nodes=4
#SBATCH --ntasks-per-node=4
#SBATCH --gpus-per-node=4
#SBATCH --cpus-per-task=18
#SBATCH --time=02:00:00
#SBATCH --output=logs/sferical_gb300_%j.out
# NVIDIA DGX SuperPOD (Sferical One / Gefion / BerzeLiUs):
# Slurm select/cons_tres, AutoDetect=nvml, cgroup/v2, NVreg_CoherentGPUMemoryMode=driver
# Container runtime: Apptainer (never Docker on BerzeLiUs); 100 W EMA GPU power guard honored.
set -euo pipefail
export NCCL_DEBUG=INFO
export NVREG_COHERENT_GPU_MEMORY_MODE=driver
export POLICY_ANCHOR=FLA-POL-2026-ZA01
srun apptainer exec --nv containers/reality_verification_engine.sif   python3 /opt/reality-verification-engine/reality_terminal.py   --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}"   --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
