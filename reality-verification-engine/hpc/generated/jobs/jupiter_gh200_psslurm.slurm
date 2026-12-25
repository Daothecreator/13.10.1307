#!/bin/bash
#SBATCH --job-name=bica_jupiter_gh200
#SBATCH --nodes=256
#SBATCH --ntasks-per-node=4
#SBATCH --gpus-per-node=4
#SBATCH --time=02:00:00
#SBATCH --comment="preps:profile=high_bw_ib"
#SBATCH --output=logs/jupiter_%j.out
# JUPITER (GH200 / NDR200 IB / ParTec psslurm): launch exclusively via srun (mpiexec unsupported)
set -euo pipefail
export PSP_UCC=1
export UCX_PROTO_ENABLE=no
export POLICY_ANCHOR=FLA-POL-2026-ZA01
srun --cpu-bind=cores python3 reality_terminal.py   --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}"   --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
