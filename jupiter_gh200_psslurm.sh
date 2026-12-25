#!/bin/bash
#SBATCH --nodes=256
#SBATCH --ntasks-per-node=4
#SBATCH --gpus-per-node=4
#SBATCH --time=01:00:00
#SBATCH --comment="preps:high_bandwidth_ndr200"
# Target: JSC JUPITER (NVIDIA GH200 / NDR200 IB / ParTec psslurm)
set -euo pipefail
export PSP_UCC=1
export UCX_PROTO_ENABLE=no
srun --cpu-bind=cores ./run_sovereign_gh200.sh
