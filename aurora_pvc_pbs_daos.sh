#!/bin/bash
#PBS -N sovereign_aurora_daos
#PBS -l select=4:system=aurora
#PBS -l walltime=01:00:00
#PBS -l filesystems=flare:daos_user_fs
# Target: ALCF Aurora (Xeon Max + PVC 1550 / PBS Pro + PALS + DAOS)
set -euo pipefail
export LD_PRELOAD=/usr/lib64/libpil4dfs.so
mpiexec -n 48 -ppn 12 --depth=8 gpu_tile_compact.sh ./run_sovereign_pvc.sh
