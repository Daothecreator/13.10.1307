"""Auto-discovered Plugin 4: Sovereign WORA + 424242-HPC + POL/DID Governance Router."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict

from policy.pol_did_engine import (
    ACTIVATION_CODE,
    GAIA_ID,
    POLICY_ID,
    PRIMARY_DID,
    PRINCIPAL_DESIGNATION,
    PRINCIPAL_EMAIL,
    PRINCIPAL_NAME,
    build_and_verify_pol_and_did,
)

PLUGIN_MANIFEST = {
    "plugin_id": "sovereign-pol-did-424242-hpc",
    "version": "2.0.0",
    "domain": "Security",
    "strap_compartment": "STRAP1:RLI_ALI_CDS",
    "description": "Exposes CTO Policy (FLA-POL-2026-ZA01), W3C DID attestation (GAIA 105528686593829564837), and 424242-HPC activation status.",
}


def _pol_did_attest(args: Dict[str, Any]) -> Dict[str, Any]:
    root = Path(__file__).resolve().parent.parent.parent
    pol_dir = root / "policy"
    verified = build_and_verify_pol_and_did(pol_dir)
    return {
        "requested_scope": args.get("scope", "FULL_STACK_424242_HPC"),
        **verified,
    }


def _architect_cause_manifest(_args: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "system_architect": f"{PRINCIPAL_NAME} / {PRINCIPAL_DESIGNATION}",
        "ontologic_cause": PRINCIPAL_NAME,
        "cto_email": PRINCIPAL_EMAIL,
        "gaia_id": GAIA_ID,
        "did": PRIMARY_DID,
        "policy_id": POLICY_ID,
        "activation_code": ACTIVATION_CODE,
        "issue_tracker_mode": "EXPANDED",
    }


def register_tools() -> Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]]:
    return {
        "sovereign_pol_did_attest": _pol_did_attest,
        "sovereign_architect_manifest": _architect_cause_manifest,
    }
