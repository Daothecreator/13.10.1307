#!/bin/bash
#flux: -N 16
#flux: -n 64
#flux: -g 1
#flux: -t 120m
#DW jobdw capacity=2TB access_mode=striped type=xfs name=bica_rabbit_nvme
# El Capitan (MI300A / Flux + Rabbit NVMe)
set -euo pipefail
export MPICH_GPU_SUPPORT_ENABLED=1
export HSA_XNACK=1
export POLICY_ANCHOR=FLA-POL-2026-ZA01
flux run -N 16 -n 64 -g 1 --exclusive -o spindle.push   python3 reality_terminal.py   --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}"   --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
