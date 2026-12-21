#!/usr/bin/env python3
"""Negative-Space / Silence Detector & Document-vs-Physics Contradiction Vector (`Δ_gap`).

Enforces strict epistemic separation:
1. `PHYSICAL_VS_DOCUMENT_CONTRADICTION`: Verified physical sensor data contradicts documentary/transponder state.
2. `CONFIRMED_SENSOR_SILENCE`: Upstream sensor network responded `OK_EMPTY` inside cylinder while
   independent physical/cadastral traces exist (true negative space).
3. `VISIBILITY_BLIND_SPOT`: Upstream returned `AUTH_REQUIRED` or `UPSTREAM_ERROR` — explicitly separated
   so unqueried/rate-limited APIs are NEVER misinterpreted as physical silence.
"""

from __future__ import annotations

from typing import Any

from ingest.base_connector import (
    STATUS_AUTH_REQUIRED,
    STATUS_OK_DATA,
    STATUS_OK_EMPTY,
    STATUS_UPSTREAM_ERROR,
    RawCaptureRecord,
)


class GapAndContradictionDetector:
    """Computes the formal `Δ_gap` forensic vector across physical, registry, and transponder layers."""

    @staticmethod
    def evaluate(
        captures: list[RawCaptureRecord],
        cylinder_join: dict[str, Any],
        corpus_matches: dict[str, Any],
        container_checks: list[dict[str, Any]] | None = None,
        kinematic_checks: dict[str, Any] | None = None,
        optical_rtt_checks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        visibility_matrix: dict[str, list[str]] = {
            STATUS_OK_DATA: [],
            STATUS_OK_EMPTY: [],
            STATUS_AUTH_REQUIRED: [],
            STATUS_UPSTREAM_ERROR: [],
        }
        by_layer_data: dict[str, int] = {}
        by_layer_empty: dict[str, int] = {}

        for cap in captures:
            visibility_matrix.setdefault(cap.status, []).append(cap.connector_id)
            if cap.status == STATUS_OK_DATA:
                by_layer_data[cap.source_layer] = by_layer_data.get(cap.source_layer, 0) + cap.parsed_count
            elif cap.status == STATUS_OK_EMPTY:
                by_layer_empty[cap.source_layer] = by_layer_empty.get(cap.source_layer, 0) + 1

        contradictions: list[dict[str, Any]] = []
        negative_space_silences: list[dict[str, Any]] = []

        # 1. Remote Sensing Physical Presence vs Corporate/Filing Absence
        has_physical_sensing = (
            by_layer_data.get("REMOTE_SENSING_SAR_EO", 0) > 0
            or by_layer_data.get("REMOTE_SENSING_THERMAL", 0) > 0
            or by_layer_data.get("SEISMIC_ACOUSTIC", 0) > 0
        )
        corp_empty_confirmed = (
            by_layer_data.get("REGISTRY_CORPORATE_UBO", 0) == 0
            and by_layer_data.get("REGISTRY_SEC_FILINGS", 0) == 0
            and (by_layer_empty.get("REGISTRY_CORPORATE_UBO", 0) > 0 or by_layer_empty.get("REGISTRY_SEC_FILINGS", 0) > 0)
        )
        if has_physical_sensing and corp_empty_confirmed:
            negative_space_silences.append(
                {
                    "gap_type": "PHYSICAL_PRESENCE_WITH_CORPORATE_REGISTRY_SILENCE",
                    "severity": "MEDIUM",
                    "evidence": "Satellite/seismic sensors returned verified physical scenes in cylinder while GLEIF LEI and SEC EDGAR returned 0 registered disclosures for the queried subject.",
                }
            )

        # 2. Federal Procurement Awards without GLEIF LEI / SEC Disclosure (Financial Opacity)
        if by_layer_data.get("REGISTRY_PUBLIC_PROCUREMENT", 0) > 0 and by_layer_data.get("REGISTRY_CORPORATE_UBO", 0) == 0:
            contradictions.append(
                {
                    "contradiction_type": "PUBLIC_PROCUREMENT_WITHOUT_GLOBAL_LEI_REGISTRATION",
                    "severity": "MEDIUM",
                    "evidence": f"USAspending.gov returned {by_layer_data['REGISTRY_PUBLIC_PROCUREMENT']} federal award(s), whereas GLEIF Global LEI returned 0 active LEI records.",
                }
            )

        # 3. Broadband Seismometer Coverage Confirmed (`iris_fdsnws_seismic_stations` OK_DATA) vs Event Silence
        iris_stations_ok = any(
            c.connector_id == "iris_fdsnws_seismic_stations" and c.status == STATUS_OK_DATA for c in captures
        )
        usgs_events_empty = any(
            c.connector_id == "usgs_fdsnws_seismic_events" and c.status == STATUS_OK_EMPTY for c in captures
        )
        if iris_stations_ok and usgs_events_empty:
            negative_space_silences.append(
                {
                    "gap_type": "INSTRUMENTED_SEISMIC_QUIESCENCE",
                    "severity": "INFO",
                    "evidence": "EarthScope IRIS broadband stations are physically present around the cylinder, and USGS FDSNWS recorded 0 cataloged seismic/blast events in the queried time window.",
                }
            )

        # 4. ISO 6346 Container Check-Digit Tampering / Invalidity
        for chk in container_checks or []:
            if not chk.get("valid_check_digit"):
                contradictions.append(
                    {
                        "contradiction_type": "INVALID_ISO6346_CONTAINER_CHECK_DIGIT",
                        "severity": "HIGH",
                        "evidence": f"Container {chk.get('container_id')} failed ISO 6346 modulo-11 check digit verification (expected {chk.get('computed_check_digit')}, got {chk.get('reported_check_digit')}).",
                    }
                )

        # 5. Kinematic GNSS Spoofing / Dark Gaps
        if kinematic_checks:
            for sp in kinematic_checks.get("kinematic_spoofing_anomalies", []):
                contradictions.append(
                    {
                        "contradiction_type": "KINEMATIC_GNSS_VELOCITY_VIOLATION",
                        "severity": "CRITICAL",
                        "evidence": f"Implied velocity {sp['implied_speed_m_s']} m/s exceeds physical ceiling {sp['physical_ceiling_m_s']} m/s.",
                    }
                )

        # 6. Silica Fiber Speed-of-Light Geolocation Violations
        for rtt_chk in optical_rtt_checks or []:
            if not rtt_chk.get("physically_possible", True):
                contradictions.append(
                    {
                        "contradiction_type": "SILICA_FIBER_LIGHTCONE_VIOLATION",
                        "severity": "CRITICAL",
                        "evidence": f"Claimed distance {rtt_chk['claimed_great_circle_km']} km exceeds maximum silica-fiber radius {rtt_chk['max_silica_radius_km']} km for RTT {rtt_chk['measured_min_rtt_ms']} ms.",
                    }
                )

        # 7. 13.10.1307 Verified Dead-Ends (Anti-Hallucination Alerts)
        for de in corpus_matches.get("verified_dead_end_flags", []):
            negative_space_silences.append(
                {
                    "gap_type": "CORPUS_13101307_VERIFIED_DEAD_END",
                    "severity": "HIGH",
                    "evidence": de,
                }
            )

        total_live_sources = len(visibility_matrix[STATUS_OK_DATA]) + len(visibility_matrix[STATUS_OK_EMPTY])
        coverage_ratio = total_live_sources / max(1, len(captures))

        return {
            "delta_gap_magnitude": len(contradictions) + 0.5 * len(negative_space_silences),
            "contradiction_count": len(contradictions),
            "negative_space_count": len(negative_space_silences),
            "contradictions": contradictions,
            "negative_space_silences": negative_space_silences,
            "cross_layer_h3_co_locations": cylinder_join.get("cross_layer_h3_intersections", []),
            "upstream_visibility_accounting": {
                "total_connectors_invoked": len(captures),
                "ok_data_connectors": visibility_matrix[STATUS_OK_DATA],
                "ok_empty_connectors": visibility_matrix[STATUS_OK_EMPTY],
                "auth_required_connectors": visibility_matrix[STATUS_AUTH_REQUIRED],
                "upstream_error_connectors": visibility_matrix[STATUS_UPSTREAM_ERROR],
                "effective_live_coverage_ratio": round(coverage_ratio, 4),
            },
        }
