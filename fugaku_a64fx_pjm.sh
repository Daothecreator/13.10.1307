#!/bin/bash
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
