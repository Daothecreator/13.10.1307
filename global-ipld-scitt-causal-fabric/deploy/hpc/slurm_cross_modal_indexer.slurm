#!/bin/bash
#SBATCH --job-name=scitt-cross-modal-fabric
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --core-spec=2
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --gres-flags=enforce-binding
#SBATCH --output=scitt_fabric_%j.out
#SBATCH --error=scitt_fabric_%j.err

set -euo pipefail

# Stage hot SQLite WAL operations on node-local NVMe scratch, then archive single uncompressed .tar shard
# to parallel Lustre/DAOS storage to protect POSIX metadata servers from small-file floods.
NODE_SCRATCH="${SLURM_TMPDIR:-/tmp}/scitt_worm_${SLURM_JOB_ID}"
PARALLEL_ARCHIVE_DIR="${ARCHIVE_OUT_DIR:-$PWD/archives}"
mkdir -p "${NODE_SCRATCH}" "${PARALLEL_ARCHIVE_DIR}"

apptainer run \
    --containall \
    --cleanenv \
    --bind "${NODE_SCRATCH}:/var/lib/scitt-worm:rw" \
    apptainer_scitt_fabric.sif \
    pipeline-live --runtime-dir /var/lib/scitt-worm

cp -f "${NODE_SCRATCH}/global_scitt_causal_shard.tar" "${PARALLEL_ARCHIVE_DIR}/global_scitt_causal_shard_${SLURM_JOB_ID}.tar"
cp -f "${NODE_SCRATCH}/live_reconciliation_evidence_report.json" "${PARALLEL_ARCHIVE_DIR}/evidence_report_${SLURM_JOB_ID}.json"
sha256sum "${PARALLEL_ARCHIVE_DIR}/global_scitt_causal_shard_${SLURM_JOB_ID}.tar"
