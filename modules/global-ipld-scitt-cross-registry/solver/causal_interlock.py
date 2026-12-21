#!/usr/bin/env python3
"""Causal Liability Enforcement, SCITT Alerting Certificates, MTC Revocation & eBPF-LSM Interlock.

Implements Phase 5 Section 5.3 ("Causal Liability Enforcement"):
1. Signed Operational Declaration Registry (RFC 9943 SCITT Transparent Statements)
2. Multi-Modal Physical Reconciliation Gate (comparing `y_declared` vs `y_phys` across >= `min_modalities`
   orthogonal physical streams with `k`-of-`n` Witness Quorum verification)
3. Deterministic Operational Interlock & Capability Revocation:
   - Emits SCITT Alerting Certificate (`COSE_Sign1` registered in the witnessed RFC 9162 Merkle log)
   - Executes PLANTS MTC Index-Range Revocation on the non-conforming node's capability certificate
   - Generates eBPF-LSM `smt_policy_map` quarantine update (`operator_uid -> 2U` `ISOLATED_QUARANTINE`,
     matching `BPFCompiler.lean` & `unified_sentinel_main.cpp`)
4. Irrevocable Causal Attribution Graph (IPLD DAG-CBOR block linking Declaration CID, STAC Sensor CIDs,
   Solver Posterior CID, Alerting Certificate CID, and WORM Hash Chain Tip).
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

from fabric.ed25519_rfc8032 import Ed25519KeyPair
from fabric.ipld_dag_cbor import CIDLink, encode_ipld_block
from fabric.rfc9162_merkle import MerkleTreeCertificate
from fabric.scitt_rfc9943 import (
    SCITTTransparencyService,
    SCITTTransparentReceipt,
    create_scitt_signed_statement,
)
from fabric.telemetry_sls import utc_now_iso, validate_ontology_entity
from solver.tarantola_solver import (
    CrossModalInverseSolution,
    OrthogonalObservationChannel,
    PhysicalConservationConstraint,
    TarantolaCrossModalSolver,
)


EBPF_POLICY_ALLOW = 1
EBPF_POLICY_ISOLATED_QUARANTINE = 2


@dataclass(frozen=True)
class SignedOperationalDeclaration:
    """Machine-readable operator commitment registered in SCITT prior to operation."""

    declaration_id: str
    operator_did: str
    operator_uid: int
    domain_scope: str
    parameter_names: list[str]
    declared_envelope: list[float]
    prior_uncertainties: list[float]
    mtc_cert_cid: str
    mtc_leaf_index: int
    valid_from_utc: str
    valid_until_utc: str
    ipld_cid: str
    scitt_receipt: SCITTTransparentReceipt

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CausalInterlockVerdict:
    """Immutable verdict & enforcement artifact emitted by the Multi-Modal Reconciliation Gate."""

    reconciliation_id: str
    evaluated_at_utc: str
    operator_did: str
    operator_uid: int
    declaration_cid: str
    solver_solution_cid: str
    mahalanobis_delta: float
    critical_threshold_epsilon: float
    corroborated_modalities: list[str]
    min_required_modalities: int
    witness_quorum_verified: bool
    divergence_interlock_triggered: bool
    ebpf_lsm_policy_state: int
    mtc_revoked: bool
    alerting_certificate_cid: str | None
    alerting_scitt_receipt: dict[str, Any] | None
    causal_attribution_graph_cid: str
    solution_summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CausalLiabilityInterlockEngine:
    """Couples physical multi-modal Tarantola discrepancy solving directly to SCITT/MTC/eBPF-LSM enforcement."""

    def __init__(
        self,
        scitt_service: SCITTTransparencyService,
        critical_epsilon_sigma: float = 3.0,
        min_orthogonal_modalities: int = 2,
    ):
        self.scitt = scitt_service
        self.critical_epsilon_sigma = float(critical_epsilon_sigma)
        self.min_orthogonal_modalities = int(min_orthogonal_modalities)
        self.solver = TarantolaCrossModalSolver()
        self.interlock_authority_key = Ed25519KeyPair.from_domain_label(
            "authority:causal-interlock-enforcer",
            "FLA-POL-2026-ZA01:INTERLOCK-V1",
        )
        self.scitt.register_issuer_pubkey(
            self.interlock_authority_key.key_id,
            self.interlock_authority_key.public_key_bytes,
        )

    def register_operational_declaration(
        self,
        declaration_id: str,
        operator_key: Ed25519KeyPair,
        operator_did: str,
        operator_uid: int,
        domain_scope: str,
        parameter_names: list[str],
        declared_envelope: list[float],
        prior_uncertainties: list[float],
        valid_from_utc: str,
        valid_until_utc: str,
    ) -> tuple[SignedOperationalDeclaration, MerkleTreeCertificate, bytes, bytes]:
        """Issue PLANTS MTC capability token and log COSE-signed operational envelope in SCITT."""
        self.scitt.register_issuer_pubkey(operator_key.key_id, operator_key.public_key_bytes)
        mtc = self.scitt.merkle_log.issue_mtc(
            subject_id=operator_did,
            subject_pubkey_hex=operator_key.public_key_hex,
            capability_scope=domain_scope,
            issued_at_utc=valid_from_utc,
            expires_at_utc=valid_until_utc,
        )

        decl_doc = {
            "id": declaration_id,
            "schema": "scitt-operational-declaration-v1",
            "operator_did": operator_did,
            "operator_uid": int(operator_uid),
            "domain_scope": domain_scope,
            "parameter_names": list(parameter_names),
            "declared_envelope": [float(x) for x in declared_envelope],
            "prior_uncertainties": [float(x) for x in prior_uncertainties],
            "mtc_certificate_link": CIDLink.from_cid(mtc.cert_cid),
            "mtc_leaf_index": mtc.leaf_index,
            "valid_from_utc": valid_from_utc,
            "valid_until_utc": valid_until_utc,
        }
        validate_ontology_entity(
            decl_doc,
            primary_key_field="id",
            required_string_fields=("schema", "operator_did", "domain_scope"),
        )
        decl_cid, decl_cbor, _ = encode_ipld_block(decl_doc)

        signed_stmt = create_scitt_signed_statement(
            issuer_key=operator_key,
            issuer_did=operator_did,
            subject_feed=f"declaration:{domain_scope}:{declaration_id}",
            payload_bytes=decl_cbor,
        )
        transparent_stmt, receipt = self.scitt.register_signed_statement(
            signed_stmt,
            payload_ipld_cid=decl_cid,
            issuer_pubkey_32b=operator_key.public_key_bytes,
        )

        decl_obj = SignedOperationalDeclaration(
            declaration_id=declaration_id,
            operator_did=operator_did,
            operator_uid=int(operator_uid),
            domain_scope=domain_scope,
            parameter_names=list(parameter_names),
            declared_envelope=[float(x) for x in declared_envelope],
            prior_uncertainties=[float(x) for x in prior_uncertainties],
            mtc_cert_cid=mtc.cert_cid,
            mtc_leaf_index=mtc.leaf_index,
            valid_from_utc=valid_from_utc,
            valid_until_utc=valid_until_utc,
            ipld_cid=decl_cid,
            scitt_receipt=receipt,
        )
        return decl_obj, mtc, decl_cbor, transparent_stmt

    def evaluate_and_enforce(
        self,
        reconciliation_id: str,
        declaration: SignedOperationalDeclaration,
        channels: list[OrthogonalObservationChannel],
        constraints: list[PhysicalConservationConstraint] | None = None,
        worm_head_hash_hex: str = "a8f3c9d2e1b40571",
    ) -> tuple[CausalInterlockVerdict, list[tuple[str, bytes, str]]]:
        """Run constrained Tarantola solver and execute automated capability revocation if Delta > epsilon_crit.

        Returns `(verdict, generated_ipld_blocks)` where `generated_ipld_blocks` is a list of
        `(cid_v1, dag_cbor_bytes, block_kind)` ready for atomic WORM commit.
        """
        now_iso = utc_now_iso()
        generated_blocks: list[tuple[str, bytes, str]] = []

        solution: CrossModalInverseSolution = self.solver.solve(
            parameter_names=declaration.parameter_names,
            declared_state=declaration.declared_envelope,
            prior_sigma_diag=declaration.prior_uncertainties,
            channels=channels,
            constraints=constraints,
        )

        sol_ipld_doc = {
            "id": f"solution:{reconciliation_id}",
            "schema": "tarantola-cross-modal-solution-v1",
            "declaration_link": CIDLink.from_cid(declaration.ipld_cid),
            "evaluated_at_utc": now_iso,
            **solution.to_dict(),
        }
        sol_cid, sol_cbor, _ = encode_ipld_block(sol_ipld_doc)
        generated_blocks.append((sol_cid, sol_cbor, "TARANTOLA_POSTERIOR_SOLUTION"))

        # Check SCITT Witness Quorum on the declaration receipt + orthogonal modality count
        quorum_status = self.scitt.witness_pool.verify_cosignatures(
            declaration.scitt_receipt.log_id,
            declaration.scitt_receipt.tree_size,
            declaration.scitt_receipt.tree_head_hex,
            declaration.scitt_receipt.witness_cosignatures,
        )
        quorum_ok = bool(quorum_status["quorum_met"])
        modality_quorum_ok = solution.corroborated_modality_count >= self.min_orthogonal_modalities

        trigger_interlock = bool(
            quorum_ok
            and modality_quorum_ok
            and (solution.mahalanobis_discrepancy_delta > self.critical_epsilon_sigma)
        )

        alert_cid: str | None = None
        alert_rcpt_dict: dict[str, Any] | None = None
        mtc_revoked = False
        ebpf_policy = EBPF_POLICY_ALLOW

        if trigger_interlock:
            ebpf_policy = EBPF_POLICY_ISOLATED_QUARANTINE
            alert_doc = {
                "id": f"alert:{reconciliation_id}",
                "schema": "scitt-alerting-certificate-v1",
                "issued_at_utc": now_iso,
                "operator_did": declaration.operator_did,
                "operator_uid": declaration.operator_uid,
                "declaration_link": CIDLink.from_cid(declaration.ipld_cid),
                "solution_link": CIDLink.from_cid(sol_cid),
                "mahalanobis_delta": solution.mahalanobis_discrepancy_delta,
                "critical_threshold_epsilon": self.critical_epsilon_sigma,
                "corroborated_modalities": solution.corroborated_modalities,
                "revoked_mtc_index_range": [declaration.mtc_leaf_index, declaration.mtc_leaf_index],
                "ebpf_lsm_policy_action": "ISOLATED_QUARANTINE",
                "ebpf_policy_code": EBPF_POLICY_ISOLATED_QUARANTINE,
            }
            alert_cid, alert_cbor, _ = encode_ipld_block(alert_doc)
            generated_blocks.append((alert_cid, alert_cbor, "SCITT_ALERTING_CERTIFICATE"))

            alert_stmt = create_scitt_signed_statement(
                issuer_key=self.interlock_authority_key,
                issuer_did="did:web:scitt.zero-azimuth.org:causal-interlock",
                subject_feed=f"revocation:{declaration.operator_did}",
                payload_bytes=alert_cbor,
            )
            _, alert_rcpt = self.scitt.register_signed_statement(
                alert_stmt,
                payload_ipld_cid=alert_cid,
                issuer_pubkey_32b=self.interlock_authority_key.public_key_bytes,
            )
            alert_rcpt_dict = alert_rcpt.to_dict()

            self.scitt.merkle_log.revoke_mtc_range(
                start_index=declaration.mtc_leaf_index,
                end_index=declaration.mtc_leaf_index,
                subject_id=declaration.operator_did,
                reason_code="CORROBORATED_CROSS_MODAL_PHYSICAL_DIVERGENCE",
                evidence_cid=alert_cid,
                revoked_at_utc=now_iso,
            )
            mtc_revoked = True

        # 4. Build Irrevocable Causal Attribution Graph DAG-CBOR Node
        sensor_links = [
            CIDLink.from_cid(ch.stac_item_cid)
            for ch in channels
            if ch.witness_quorum_verified and ch.stac_item_cid.startswith("b")
        ]
        attribution_doc: dict[str, Any] = {
            "id": f"attribution:{reconciliation_id}",
            "schema": "irrevocable-causal-attribution-graph-v1",
            "evaluated_at_utc": now_iso,
            "operator_did": declaration.operator_did,
            "operator_uid": declaration.operator_uid,
            "declaration_link": CIDLink.from_cid(declaration.ipld_cid),
            "declaration_receipt_link": CIDLink.from_cid(declaration.scitt_receipt.receipt_cid),
            "mtc_certificate_link": CIDLink.from_cid(declaration.mtc_cert_cid),
            "corroborating_stac_links": sensor_links,
            "tarantola_solution_link": CIDLink.from_cid(sol_cid),
            "worm_prev_head_sha256": worm_head_hash_hex,
            "divergence_interlock_triggered": trigger_interlock,
            "mahalanobis_delta": solution.mahalanobis_discrepancy_delta,
            "ebpf_lsm_policy_code": ebpf_policy,
        }
        if alert_cid is not None:
            attribution_doc["alerting_certificate_link"] = CIDLink.from_cid(alert_cid)

        attr_cid, attr_cbor, _ = encode_ipld_block(attribution_doc)
        generated_blocks.append((attr_cid, attr_cbor, "CAUSAL_ATTRIBUTION_GRAPH"))

        verdict = CausalInterlockVerdict(
            reconciliation_id=reconciliation_id,
            evaluated_at_utc=now_iso,
            operator_did=declaration.operator_did,
            operator_uid=declaration.operator_uid,
            declaration_cid=declaration.ipld_cid,
            solver_solution_cid=sol_cid,
            mahalanobis_delta=solution.mahalanobis_discrepancy_delta,
            critical_threshold_epsilon=self.critical_epsilon_sigma,
            corroborated_modalities=solution.corroborated_modalities,
            min_required_modalities=self.min_orthogonal_modalities,
            witness_quorum_verified=quorum_ok,
            divergence_interlock_triggered=trigger_interlock,
            ebpf_lsm_policy_state=ebpf_policy,
            mtc_revoked=mtc_revoked,
            alerting_certificate_cid=alert_cid,
            alerting_scitt_receipt=alert_rcpt_dict,
            causal_attribution_graph_cid=attr_cid,
            solution_summary=solution.to_dict(),
        )
        return verdict, generated_blocks
