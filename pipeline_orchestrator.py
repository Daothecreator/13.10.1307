#!/usr/bin/env python3
"""
Closed 7-Step Reality Reconstruction Organism Orchestrator:

  R(E, S) = A_self(M1) (x) [ Phi_opt(M2) ^ Psi_phys(M3) ^ Omega_twin(M4) ^ Gamma_causal(M5, M7) ]_WORM -> L_Merkle(M6)

Executes all 7 sequential/concurrent stages with zero mocks, zero accounts, and full
cryptographic & bitemporal provenance in SQLite3 WAL WORM + DuckDB GeoParquet Lakehouse.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

from reality_core.m1_self_attestation import SymmetricSelfAttestationEngine
from reality_core.m2_subsea_routing import SubseaOpticalAndRoutingEngine
from reality_core.m3_spatiotemporal_physics import SpatioTemporalPhysicsEngine
from reality_core.m4_digital_twin_biometrics import (
    DigitalTwinBioBehavioralMatcher,
    PredicateViolationError,
)
from reality_core.m5_entity_negative_space import EntityGraphAndNegativeSpaceEngine
from reality_core.m6_bitemporal_worm import (
    BitemporalMerkleWormLedger,
    blake3_hex,
    canonical_json_bytes,
    sha256_hex,
)
from reality_core.m7_unified_repos import UnifiedRepositoryCore

ROOT_DIR = Path(__file__).resolve().parent.parent


class RealityOrganismOrchestrator:
    """Master 7-step causal reconstruction organism uniting M0..M7."""

    def __init__(
        self,
        worm_db_path: Optional[Path] = None,
        lakehouse_dir: Optional[Path] = None,
    ) -> None:
        resolved_db = worm_db_path or (ROOT_DIR / "worm" / "reality_bitemporal_worm.db")
        resolved_lh = lakehouse_dir or (resolved_db.parent / "lakehouse")
        self.m6_worm = BitemporalMerkleWormLedger(resolved_db, resolved_lh)
        self.m1_attest = SymmetricSelfAttestationEngine(self.m6_worm)
        self.m2_subsea = SubseaOpticalAndRoutingEngine(self.m6_worm)
        self.m3_physics = SpatioTemporalPhysicsEngine(self.m6_worm)
        self.m4_twins = DigitalTwinBioBehavioralMatcher()
        self.m5_entities = EntityGraphAndNegativeSpaceEngine(self.m6_worm)
        self.m7_repos = UnifiedRepositoryCore(ROOT_DIR)

    def execute_closed_loop(
        self,
        event: str,
        suspicion: str,
        datetime_window: str = "",
        spatial_anchor: str = "",
        object_context: str = "",
        sensor_telemetry: Optional[Dict[str, Any]] = None,
        scene_enclave_telemetry: Optional[List[Dict[str, Any]]] = None,
        cross_modal_evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t_start_ns = time.time_ns()
        event_clean = event.strip()
        suspicion_clean = suspicion.strip()
        if not event_clean or not suspicion_clean:
            raise ValueError("Обязательные поля: событие (event) и предмет подозрения (suspicion).")

        observed_utc = datetime.now(timezone.utc).isoformat()
        canonical_vector = {
            "event": event_clean,
            "suspicion_subject": suspicion_clean,
            "datetime_filter": datetime_window.strip() or None,
            "location_filter": spatial_anchor.strip() or None,
            "object_filter": object_context.strip() or None,
            "observed_at_utc": observed_utc,
        }
        vec_bytes = canonical_json_bytes(canonical_vector)
        vector_sha256 = sha256_hex(vec_bytes)
        vector_blake3 = blake3_hex(vec_bytes)

        # STEP 1 (M0 + M1): Immediate Symmetric Self-Attestation (Read = Append-Only WORM Write)
        # Executed unconditionally BEFORE any predicate check or data retrieval!
        m1_receipt = self.m1_attest.attest_and_log_query(canonical_vector, sensor_telemetry)
        receipt_id = m1_receipt["receipt_id"]

        # Enforce M4 Zero-Knowledge Causal Predicate Gate (rejects bulk surveillance / person dumps,
        # while M1 receipt of the attempted bulk query remains permanently sealed in M6 WORM!)
        self.m4_twins.enforce_causal_predicate_only(f"{event_clean} {suspicion_clean}")

        # STEP 2 & STEP 4 (M0 -> M3 + M7): Parallel Decomposition via Unified Repos (M7) & Spatial/Physical Fusion (M3)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_m7 = pool.submit(
                self.m7_repos.normalize_and_decompose_query,
                event_clean,
                suspicion_clean,
                spatial_anchor.strip(),
                object_context.strip(),
            )
            f_m3 = pool.submit(
                self.m3_physics.execute_physical_telemetry_fusion,
                spatial_anchor.strip(),
                datetime_window.strip(),
                event_clean,
                object_context.strip(),
                receipt_id,
            )
            m7_decomposition = f_m7.result()
            m3_fusion = f_m3.result()

        lat = m3_fusion["spatial_anchor"].get("lat")
        lon = m3_fusion["spatial_anchor"].get("lon")
        dggs = m3_fusion["spatial_anchor"].get("dggs") or {}
        h3_r9 = dggs.get("uber_h3", {}).get("r9")
        h3_r15 = dggs.get("uber_h3", {}).get("r15")
        s2_lvl16 = dggs.get("google_s2", {}).get("level_16", {}).get("id_uint64")
        mgrs_code = dggs.get("mgrs_1m")
        olc_code = dggs.get("olc_plus_code")
        t1_ns, t2_ns = m3_fusion["chronometry"]["cylinder_window_ns"]

        # STEP 3 (M2): Resonant Subsea Optical & Global Routing Sweep
        m2_routing = self.m2_subsea.execute_resonance_sweep(
            event_clean, suspicion_clean, lat, lon, receipt_id
        )

        # STEP 5 (M4) & STEP 6 (M5): Parallel Digital-Twin ZK Predicate Evaluation & Entity/Gap Investigation
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_m4 = pool.submit(
                self.m4_twins.execute_bridge_evaluation,
                event_clean,
                suspicion_clean,
                h3_r9,
                t1_ns,
                t2_ns,
                scene_enclave_telemetry,
            )
            f_m5 = pool.submit(
                self.m5_entities.execute_entity_and_gap_investigation,
                event_clean,
                suspicion_clean,
                object_context.strip(),
                m2_routing,
                m3_fusion,
                receipt_id,
                cross_modal_evidence,
            )
            m4_bridge = f_m4.result()
            m5_investigation = f_m5.result()

        # STEP 7 (M6 + M0): Seal Reconstructed Causal Chain into Bitemporal WORM & GeoParquet Lakehouse
        sealed_fact = self.m6_worm.record_bitemporal_fact(
            entity_key=f"reconstruction:{vector_sha256[:16]}",
            layer_code="R_CLOSED_ORGANISM",
            predicate="reconstructed_causal_event",
            value={
                "event": event_clean,
                "suspicion": suspicion_clean,
                "receipt_id": receipt_id,
                "resolved_selector": m5_investigation["resolved_search_selector"],
                "negative_space_anomalies": m5_investigation["negative_space_and_scm"]["negative_space_anomalies_count"],
                "zafla_272_matches": m5_investigation["mandate_vs_reality_zafla_272"]["matched_definitions_count"],
            },
            valid_from_ns=t1_ns,
            valid_to_ns=t2_ns,
            source_uri=f"worm://reality/{receipt_id}",
            lat=lat,
            lon=lon,
            h3_r9=h3_r9,
            h3_r15=h3_r15,
            s2_cell_id=s2_lvl16,
            mgrs_code=mgrs_code,
            olc_plus_code=olc_code,
        )
        lakehouse_snapshot = self.m6_worm.seal_merkle_snapshot_and_geoparquet()
        worm_integrity = self.m6_worm.verify_worm_integrity()
        elapsed_ms = round((time.time_ns() - t_start_ns) / 1e6, 2)

        return {
            "causal_vector": canonical_vector,
            "vector_sha256": vector_sha256,
            "vector_blake3": vector_blake3,
            "execution_elapsed_ms": elapsed_ms,
            # Top-level compatibility aliases + full M1..M7 closed-loop output
            "subsea_optical_coupling": {
                "cables": m2_routing["subsea_optical_topology"]["cables"],
                "nearest_landing_stations": m2_routing["subsea_optical_topology"]["nearest_landing_stations"],
                "transit_telemetry": m2_routing["bgp_backbone_as12956"],
            },
            "spatial_resolution": m3_fusion["spatial_anchor"],
            "open_digital_stream_matches": m2_routing["open_streams"]["gdelt_global_stream"],
            "modules": {
                "M1_self_attestation": m1_receipt,
                "M2_subsea_and_global_routing": m2_routing,
                "M3_spatiotemporal_and_physics": m3_fusion,
                "M4_digital_twin_zk_bridge": m4_bridge,
                "M5_entity_graph_and_negative_space": m5_investigation,
                "M6_bitemporal_worm_and_lakehouse": {
                    "sealed_fact": sealed_fact,
                    "lakehouse_snapshot": lakehouse_snapshot,
                    "worm_integrity": worm_integrity,
                },
                "M7_unified_repository_core": m7_decomposition,
            },
        }
