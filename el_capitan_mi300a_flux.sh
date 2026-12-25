#!/bin/bash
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
