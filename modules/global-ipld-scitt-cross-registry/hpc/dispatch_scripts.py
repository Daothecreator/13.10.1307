#!/usr/bin/env python3
"""
Generates production supercomputing dispatch scripts with exact hardware/fabric flags
for Frontier, Fugaku, LUMI, El Capitan, Aurora, and JUPITER.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict


SCRIPTS: Dict[str, str] = {
    "frontier_mi250x_slurm.sh": """#!/bin/bash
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
""",
    "fugaku_a64fx_pjm.sh": """#!/bin/bash
#PJM -L "node=64"
#PJM -L "rscgrp=small"
#PJM -L "elapse=02:00:00"
#PJM --mpi "max-proc-per-node=4"
#PJM -S
# Target: RIKEN Fugaku (A64FX ARM / Tofu-D Interconnect / 442 PFLOPS / HBM2)
set -euo pipefail
export OMP_NUM_THREADS=12
export FLIB_FASTOMP=TRUE
export XOS_MMM_L_PAGING_POLICY=demand:demand:demand
mpiexec -n 256 ./pw.x -in si_scf.in > si_scf.out
""",
    "lumi_mi250x_slurm.sh": """#!/bin/bash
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
""",
    "el_capitan_mi300a_flux.sh": """#!/bin/bash
#flux: -N 4
#flux: -n 16
#flux: -g 1
#flux: -t 60m
#DW jobdw capacity=10TiB access_mode=striped type=xfs name=sovereign_rabbit
# Target: LLNL El Capitan (AMD MI300A / Flux + Rabbit NVMe)
set -euo pipefail
export MPICH_GPU_SUPPORT_ENABLED=1
export HSA_XNACK=1
flux run -N 4 -n 16 -g 1 --exclusive -o spindle.push ./run_sovereign_mi300a.sh
""",
    "aurora_pvc_pbs_daos.sh": """#!/bin/bash
#PBS -N sovereign_aurora_daos
#PBS -l select=4:system=aurora
#PBS -l walltime=01:00:00
#PBS -l filesystems=flare:daos_user_fs
# Target: ALCF Aurora (Xeon Max + PVC 1550 / PBS Pro + PALS + DAOS)
set -euo pipefail
export LD_PRELOAD=/usr/lib64/libpil4dfs.so
mpiexec -n 48 -ppn 12 --depth=8 gpu_tile_compact.sh ./run_sovereign_pvc.sh
""",
    "jupiter_gh200_psslurm.sh": """#!/bin/bash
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
""",
}


def write_all_hpc_scripts(jobs_dir: Path) -> Dict[str, int]:
    jobs_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, int] = {}
    for name, body in SCRIPTS.items():
        p = jobs_dir / name
        p.write_text(body, encoding="utf-8")
        p.chmod(0o755)
        written[name] = len(body)
    return written
