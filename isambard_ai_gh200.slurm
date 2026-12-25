#!/bin/bash
#SBATCH --job-name=bica_isambard_gh200
#SBATCH --nodes=8
#SBATCH --ntasks-per-node=4
#SBATCH --gpus-per-node=4
#SBATCH --time=02:00:00
#SBATCH --output=logs/isambard_%j.out
# Isambard-AI (aarch64 GH200 / Slingshot-11): clifton auth + brics/nccl
set -euo pipefail
module load brics/nccl
export NCCL_NET="AWS Libfabric"
export FI_CXI_RDZV_PROTO="alt_read"
export POLICY_ANCHOR=FLA-POL-2026-ZA01
srun --network=disable_rdzv_get python3 reality_terminal.py   --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}"   --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
