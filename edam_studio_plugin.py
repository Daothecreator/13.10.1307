"""Auto-discovered Plugin 1: EDAM Studio (ECOOP 2026) Synthesis & Verification."""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any, Callable, Dict

PLUGIN_MANIFEST = {
    "plugin_id": "edam-studio-core",
    "version": "1.0.0",
    "domain": "EDAM_Synthesis",
    "strap_compartment": "STRAP1:EDAM_STUDIO",
    "description": "Bridges loctet/edam-studio daemon, edam-auto CLI, Z3/Solidity synthesis, Hardhat coverage, and ReSuMo mutation verification.",
}


def _edam_plan_command(args: Dict[str, Any]) -> Dict[str, Any]:
    action = args.get("action", "synth")
    models = args.get("models", ["cop"])
    profile = "--full" if args.get("profile") == "full" else "--fast"
    network_mode = bool(args.get("net", False))
    edam_auto = os.path.expanduser("~/.local/bin/edam-auto")

    if action == "smoke":
        cmd = [edam_auto, "smoke"]
    elif action == "verify":
        stage = args.get("stage", "coverage")
        cmd = [edam_auto, "verify", stage]
        if args.get("zip_file"):
            cmd.append(str(args["zip_file"]))
    elif action == "status":
        cmd = [edam_auto, "status"]
    else:
        cmd = [edam_auto, "synth", profile]
        if network_mode:
            cmd.append("--net")
        cmd.extend(models)

    execute = bool(args.get("execute", False))
    if execute and shutil.which(edam_auto):
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
        return {
            "executed": True,
            "command": cmd,
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }

    return {
        "executed": False,
        "command": cmd,
        "mode": 3 if network_mode else 4,
        "profile": profile,
        "daemon_endpoints": {"gui": "http://127.0.0.1:3000", "api": "http://127.0.0.1:5000"},
    }


def register_tools() -> Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]]:
    return {
        "edam_synth": lambda args: _edam_plan_command({**args, "action": "synth"}),
        "edam_verify": lambda args: _edam_plan_command({**args, "action": "verify"}),
        "edam_smoke": lambda args: _edam_plan_command({**args, "action": "smoke"}),
        "edam_status": lambda args: _edam_plan_command({**args, "action": "status"}),
    }
