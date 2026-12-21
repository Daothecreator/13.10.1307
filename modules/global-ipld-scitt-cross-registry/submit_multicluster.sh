#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <cluster_key> [nodes=1] [walltime=00:30:00]" >&2
    exit 2
fi

CLUSTER_KEY="$1"
NODES="${2:-1}"
WALLTIME="${3:-00:30:00}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST="${SCRIPT_DIR}/cluster_orchestration.json"

python3 - "${MANIFEST}" "${CLUSTER_KEY}" "${NODES}" "${WALLTIME}" << 'PYEOF'
import json
import sys

manifest_path, cluster_key, nodes, walltime = sys.argv[1:5]
with open(manifest_path, "r", encoding="utf-8") as fh:
    data = json.load(fh)

clusters = data["clusters"]
if cluster_key not in clusters:
    valid = ", ".join(sorted(clusters.keys()))
    sys.stderr.write(f"Unknown cluster '{cluster_key}'. Valid keys: {valid}\n")
    sys.exit(1)

c = clusters[cluster_key]
sched = c["scheduler"]
part = c["default_partition"]
gpus = c["gpus_per_node"]
runtime = c["container_runtime"]
workload = data["workload_name"]

if sched == "slurm":
    print("#!/usr/bin/env bash")
    print(f"#SBATCH --job-name={workload}-{cluster_key}")
    print(f"#SBATCH --partition={part}")
    print(f"#SBATCH --nodes={nodes}")
    print(f"#SBATCH --gpus-per-node={gpus}")
    print(f"#SBATCH --time={walltime}")
    print("set -euo pipefail")
    print(f"export TITAN_COLLECTIVES='{c['collectives']}'")
    print(f"export TITAN_INTERCONNECT='{c['interconnect']}'")
    print(f"srun {runtime} exec titan_hol_fusion.sif python3 /opt/titan/core/hol_deontic_merkle_engine.py")
elif sched == "flux":
    print("#!/usr/bin/env bash")
    print(f"#FLUX --job-name={workload}-{cluster_key}")
    print(f"#FLUX --queue={part}")
    print(f"#FLUX --nodes={nodes}")
    print(f"#FLUX --gpus-per-node={gpus}")
    print(f"#FLUX --time-limit={walltime}")
    print("set -euo pipefail")
    print(f"export TITAN_COLLECTIVES='{c['collectives']}'")
    print(f"export TITAN_STORAGE='{c['storage']}'")
    print(f"flux run -N {nodes} {runtime} exec titan_hol_fusion.sif python3 /opt/titan/core/hol_deontic_merkle_engine.py")
elif sched == "pbs":
    print("#!/usr/bin/env bash")
    print(f"#PBS -N {workload}-{cluster_key}")
    print(f"#PBS -q {part}")
    print(f"#PBS -l select={nodes}:system=aurora")
    print(f"#PBS -l walltime={walltime}")
    print(f"#PBS -l filesystems=daos_user")
    print("set -euo pipefail")
    print(f"export TITAN_COLLECTIVES='{c['collectives']}'")
    print(f"mpiexec -n {nodes} -ppn 1 {runtime} exec titan_hol_fusion.sif python3 /opt/titan/core/hol_deontic_merkle_engine.py")
else:
    sys.stderr.write(f"Unsupported scheduler: {sched}\n")
    sys.exit(1)
PYEOF
