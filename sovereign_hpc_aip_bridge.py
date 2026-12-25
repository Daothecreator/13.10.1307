#!/usr/bin/env python3
"""Sovereign HPC & Palantir Foundry/AIP Bridge (`FLA-POL-2026-ZA01`).

Implements non-simulated production job-script generation across 7 supercomputing
fabrics (Sferical One / Gefion / BerzeLiUs DGX GB300, Isambard-AI GH200, LUMI MI250X,
JUPITER GH200 psslurm, El Capitan MI300A Flux+Rabbit, Frontier MI250X Slurm+Orion,
Aurora PVC 1550 PBS+DAOS), Palantir Foundry/AIP OSv2 Ontology & REST v2/v3 specs,
and the SQLite3 WORM Full-Liability Execution Gate (`hpc/zafla_liability_gate.py`).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.crypto.bica_seal import POLICY_ANCHOR, PROTOCOL_ID, cidv1_blake2b_256, jcs_canonicalize, sha256_hex


HPC_TEMPLATES: dict[str, str] = {
    "sferical_one_dgx_gb300.slurm": """#!/bin/bash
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
srun apptainer exec --nv containers/reality_verification_engine.sif \
  python3 /opt/reality-verification-engine/reality_terminal.py \
  --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}" \
  --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
""",
    "isambard_ai_gh200.slurm": """#!/bin/bash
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
srun --network=disable_rdzv_get python3 reality_terminal.py \
  --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}" \
  --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
""",
    "lumi_mi250x.slurm": """#!/bin/bash
#SBATCH --job-name=bica_lumi_mi250x
#SBATCH --partition=standard-g
#SBATCH --nodes=4
#SBATCH --ntasks-per-node=8
#SBATCH --gpus-per-node=8
#SBATCH --time=02:00:00
#SBATCH --output=logs/lumi_%j.out
# LUMI (MI250X / Slingshot-11): Trento exact core map + cotainr Conda image
set -euo pipefail
export MPICH_GPU_SUPPORT_ENABLED=1
export POLICY_ANCHOR=FLA-POL-2026-ZA01
srun --cpu-bind=map_cpu:49,57,17,25,1,9,33,41 \
  singularity exec containers/lumi_cotainr_env.sif \
  python3 reality_terminal.py \
  --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}" \
  --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
""",
    "jupiter_gh200_psslurm.slurm": """#!/bin/bash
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
srun --cpu-bind=cores python3 reality_terminal.py \
  --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}" \
  --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
""",
    "el_capitan_mi300a.flux": """#!/bin/bash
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
flux run -N 16 -n 64 -g 1 --exclusive -o spindle.push \
  python3 reality_terminal.py \
  --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}" \
  --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
""",
    "frontier_mi250x.slurm": """#!/bin/bash
#SBATCH --job-name=bica_frontier_mi250x
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=8
#SBATCH --cpus-per-task=7
#SBATCH -S 8
#SBATCH --time=02:00:00
#SBATCH --output=logs/frontier_%j.out
# Frontier (MI250X / Slurm + Orion Lustre)
set -euo pipefail
mkdir -p "$MEMBERWORK/bica_archive_out"
lfs setstripe -p capacity -c 8 "$MEMBERWORK/bica_archive_out"
export OMP_NUM_THREADS=7
export POLICY_ANCHOR=FLA-POL-2026-ZA01
OMP_NUM_THREADS=7 srun -N1 -n8 -c7 --gpus-per-task=1 --gpu-bind=closest \
  python3 reality_terminal.py \
  --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}" \
  --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
""",
    "aurora_pvc_pbs_daos.pbs": """#!/bin/bash
#PBS -N bica_aurora_pvc
#PBS -l select=4:system=aurora
#PBS -l walltime=02:00:00
#PBS -l filesystems=flare:daos_user_fs
#PBS -j oe
# Aurora (Xeon Max + PVC 1550 / PBS Pro + Cray PALS + DAOS)
set -euo pipefail
export LD_PRELOAD=/usr/lib64/libpil4dfs.so
export POLICY_ANCHOR=FLA-POL-2026-ZA01
mpiexec -ppn 12 --depth=8 gpu_tile_compact.sh \
  python3 reality_terminal.py \
  --cli-event "${BICA_EVENT:-Global archive spatiotemporal correlation}" \
  --cli-subject "${BICA_SUBJECT:-GlobalArchiveCatalog}"
""",
}


def build_foundry_aip_osv2_spec(catalog_path: Path) -> dict[str, Any]:
    """Generate Palantir Foundry / AIP OSv2 Ontology, REST v2/v3, Arrow Flight SQL & Compute Module spec."""
    cat = json.loads(catalog_path.read_text(encoding="utf-8"))
    return {
        "schema": "Palantir-Foundry-AIP-OSv2-OntologySpec",
        "policy_anchor": POLICY_ANCHOR,
        "protocol_id": PROTOCOL_ID,
        "rest_api_v2_base_template": "https://{tenant}.palantirfoundry.com/api/v2/ontologies/{ontologyRid}",
        "arrow_flight_sql_endpoint_template": "grpc+tls://{tenant}.palantirfoundry.com:443",
        "catalog_provenance": {
            "catalog_sha256": cat["catalog_sha256"],
            "catalog_cid_blake2b": cat["catalog_cid_blake2b"],
            "total_entries": cat["total_entries"],
            "boundary_summary": cat["boundary_summary"],
        },
        "object_types": [
            {
                "apiName": "GlobalArchiveNode",
                "primaryKey": "entry_id",
                "properties": [
                    "entry_id", "category_id", "category_name", "source_name",
                    "physical_facility", "network_fabric_or_path", "technical_architecture",
                    "access_boundary", "sha256", "cid_blake2b",
                ],
            },
            {
                "apiName": "PhysicalFacilityAnchor",
                "primaryKey": "facility_h3_key",
                "properties": ["entry_id", "dms_raw", "lat", "lon", "h3_res15_hex", "h3_res9_u64", "s2_level14_token", "mgrs_1m", "olc_plus_code"],
            },
            {
                "apiName": "EvidenceArchivePackage",
                "primaryKey": "query_id",
                "properties": ["query_id", "merkle_root_sha256", "worm_seal_hash", "ed25519_sig", "sphincs_sig", "zip_sha256"],
            },
        ],
        "action_types": [
            {
                "apiName": "registerVerifiedEvidenceArchive",
                "httpMethod": "POST",
                "endpoint": "/actions/registerVerifiedEvidenceArchive/apply",
                "precondition": "WORM_SYMMETRIC_RECEIPT_COMMITTED_AND_DUAL_SEAL_VERIFIED",
            }
        ],
        "python_transform_meta_yaml": {
            "transform_name": "global_archive_catalog_osv2_sync",
            "input_dataset": "/BiCA/raw/global_archive_catalog_json",
            "output_datasets": [
                "/BiCA/ontology/global_archive_nodes_parquet",
                "/BiCA/ontology/physical_facility_anchors_parquet",
            ],
            "compute_profile": "RUBIX_SPARK_DETERMINISTIC",
        },
    }


def export_hpc_and_aip_bundle(engine_root: Path, output_dir: Path) -> dict[str, Any]:
    """Write all 7 HPC job scripts and Palantir Foundry/AIP OSv2 ontology spec to output_dir."""
    jobs_dir = output_dir / "jobs"
    aip_dir = output_dir / "foundry_aip"
    jobs_dir.mkdir(parents=True, exist_ok=True)
    aip_dir.mkdir(parents=True, exist_ok=True)

    written: list[dict[str, Any]] = []
    for fname, content in sorted(HPC_TEMPLATES.items()):
        fpath = jobs_dir / fname
        fpath.write_text(content, encoding="utf-8")
        raw = fpath.read_bytes()
        written.append({"file": f"jobs/{fname}", "sha256": sha256_hex(raw), "cid_blake2b": cidv1_blake2b_256(raw)})

    osv2 = build_foundry_aip_osv2_spec(engine_root / "data" / "global_archive_catalog.json")
    osv2_path = aip_dir / "foundry_osv2_ontology.json"
    osv2_path.write_text(json.dumps(osv2, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    raw_o = osv2_path.read_bytes()
    written.append({"file": "foundry_aip/foundry_osv2_ontology.json", "sha256": sha256_hex(raw_o), "cid_blake2b": cidv1_blake2b_256(raw_o)})

    return {
        "policy_anchor": POLICY_ANCHOR,
        "protocol_id": PROTOCOL_ID,
        "hpc_fabric_count": len(HPC_TEMPLATES),
        "artifacts": written,
    }
