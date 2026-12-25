#!/usr/bin/env python3
"""
Module M1: Symmetric Self-Attestation Contour ("Read = Sensor-Attested Append-Only Write").

Replaces accounts, logins, and passwords with instantaneous ephemeral hardware + physiological
self-attestation at the exact millisecond of interaction:
  1. Ephemeral Hardware Root-of-Trust Identity (no static accounts or user profiles).
  2. Low-Level Kinematic & Biometric Intent Capture:
     - Keystroke dwell & flight timing entropy, backspace/hesitation ratio
     - Pointer/touch pressure, capacitance contact area, and 4–12 Hz hand micro-tremor DFT energy
     - Optional PPG/ECG RR-intervals (HRV RMSSD & Baevsky Stress Index) + EDA skin conductance
  3. Immediate Public WORM Receipt: every query atomically appends a signed receipt into M6
     before any data lookup occurs, exposing ungrounded private-life snooping immediately.
"""
from __future__ import annotations

import hashlib
import math
import os
import platform
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from reality_core.m6_bitemporal_worm import BitemporalMerkleWormLedger, canonical_json_bytes, sha256_hex

UNGROUNDED_PERSON_PATTERNS = [
    re.compile(r"\b(покажи\s+всё\s+о|выгрузи\s+базу|досье\s+на|личная\s+жизнь|кто\s+живёт)\b", re.IGNORECASE),
    re.compile(r"\b(show\s+everything\s+about|dump\s+database|private\s+life\s+of|stalk)\b", re.IGNORECASE),
]


def read_local_hardware_rot_digest() -> str:
    """Derives an anonymous hardware/kernel boot Root-of-Trust digest without storing PII."""
    fragments: List[str] = [platform.system(), platform.machine(), platform.release()]
    for candidate in (
        "/proc/sys/kernel/random/boot_id",
        "/sys/class/dmi/id/product_uuid",
        "/etc/machine-id",
    ):
        p = Path(candidate)
        if p.exists():
            try:
                fragments.append(p.read_text(encoding="utf-8", errors="ignore").strip()[:64])
                break
            except OSError:
                pass
    raw = "|".join(fragments).encode("utf-8")
    return hashlib.sha256(b"M1-HW-ROT-V1|" + raw).hexdigest()


def compute_shannon_interval_entropy(intervals_ms: List[float]) -> float:
    if len(intervals_ms) < 2:
        return 0.0
    # Quantize into 25ms bins up to 1000ms
    bins: Dict[int, int] = {}
    for v in intervals_ms:
        b = min(40, max(0, int(v // 25)))
        bins[b] = bins.get(b, 0) + 1
    total = len(intervals_ms)
    return round(
        -sum((cnt / total) * math.log2(cnt / total) for cnt in bins.values() if cnt > 0),
        6,
    )


def compute_pointer_tremor_band_ratio(pointer_samples: List[Dict[str, float]]) -> Dict[str, float]:
    """
    Computes velocity/acceleration and 4–12 Hz physiological hand micro-tremor spectral energy
    via exact discrete Fourier transform over pointer/touch displacement series.
    Each sample: {"t_ms": float, "x": float, "y": float, "pressure": float, "area": float}
    """
    n = len(pointer_samples)
    if n < 6:
        return {
            "sample_count": n,
            "mean_pressure": round(
                sum(float(s.get("pressure", 0.5)) for s in pointer_samples) / max(1, n), 4
            ) if n else 0.0,
            "tremor_4_12hz_ratio": 0.0,
            "peak_acceleration_px_s2": 0.0,
        }

    dts = []
    speeds = []
    vx_series = []
    vy_series = []
    pressures = [float(s.get("pressure", 0.5)) for s in pointer_samples]
    for i in range(1, n):
        dt_s = max(1e-3, (float(pointer_samples[i]["t_ms"]) - float(pointer_samples[i - 1]["t_ms"])) / 1000.0)
        dx = float(pointer_samples[i]["x"]) - float(pointer_samples[i - 1]["x"])
        dy = float(pointer_samples[i]["y"]) - float(pointer_samples[i - 1]["y"])
        dts.append(dt_s)
        vx_series.append(dx / dt_s)
        vy_series.append(dy / dt_s)
        speeds.append(math.hypot(dx, dy) / dt_s)

    accels = [
        abs(speeds[i] - speeds[i - 1]) / max(1e-3, dts[i])
        for i in range(1, len(speeds))
    ]
    mean_dt = sum(dts) / len(dts)
    fs = 1.0 / max(1e-3, mean_dt)

    # Detrended 2D velocity fluctuations (vx, vy) DFT for 4–12 Hz physiological tremor band
    mean_vx = sum(vx_series) / len(vx_series)
    mean_vy = sum(vy_series) / len(vy_series)
    sx = [v - mean_vx for v in vx_series]
    sy = [v - mean_vy for v in vy_series]
    m = len(sx)
    total_power = 0.0
    tremor_power = 0.0
    for k in range(1, m // 2 + 1):
        freq = (k * fs) / m
        rx = sum(sx[t] * math.cos(2.0 * math.pi * k * t / m) for t in range(m))
        ix = -sum(sx[t] * math.sin(2.0 * math.pi * k * t / m) for t in range(m))
        ry = sum(sy[t] * math.cos(2.0 * math.pi * k * t / m) for t in range(m))
        iy = -sum(sy[t] * math.sin(2.0 * math.pi * k * t / m) for t in range(m))
        pwr = (rx * rx + ix * ix) + (ry * ry + iy * iy)
        total_power += pwr
        if 4.0 <= freq <= 12.0:
            tremor_power += pwr

    ratio = (tremor_power / total_power) if total_power > 1e-9 else 0.0
    return {
        "sample_count": n,
        "estimated_sample_rate_hz": round(fs, 2),
        "mean_pressure": round(sum(pressures) / len(pressures), 4),
        "tremor_4_12hz_ratio": round(ratio, 6),
        "peak_acceleration_px_s2": round(max(accels) if accels else 0.0, 3),
    }


def analyze_inquirer_cardiodynamics(rr_intervals_ms: List[float], eda_us: Optional[float] = None) -> Dict[str, Any]:
    """Computes HRV RMSSD, heart rate, and Baevsky Stress Index when contact/wearable sensor data is present."""
    if len(rr_intervals_ms) < 3:
        return {
            "sensor_attached": False,
            "autonomic_state": "KINEMATIC_ONLY_NO_PPG_ATTACHED",
            "rmssd_ms": None,
            "heart_rate_bpm": None,
            "eda_microsiemens": eda_us,
        }
    diffs_sq = [(rr_intervals_ms[i + 1] - rr_intervals_ms[i]) ** 2 for i in range(len(rr_intervals_ms) - 1)]
    rmssd = math.sqrt(sum(diffs_sq) / len(diffs_sq))
    mean_rr = sum(rr_intervals_ms) / len(rr_intervals_ms)
    hr_bpm = 60000.0 / max(250.0, mean_rr)
    spread_s = max(0.02, (max(rr_intervals_ms) - min(rr_intervals_ms)) / 1000.0)
    mode_s = mean_rr / 1000.0
    # Simplified Baevsky Stress Index proportional to AMo / (2 * Mo * MxDMn)
    stress_index = 50.0 / (2.0 * mode_s * spread_s)

    if rmssd < 18.0 or hr_bpm > 105.0 or (eda_us is not None and eda_us > 8.0):
        state = "ACUTE_SYMPATHETIC_AROUSAL"
    elif rmssd < 28.0 or hr_bpm > 90.0:
        state = "ELEVATED_AUTONOMIC_TENSION"
    else:
        state = "CALM_ANALYTICAL_BASELINE"

    return {
        "sensor_attached": True,
        "autonomic_state": state,
        "rmssd_ms": round(rmssd, 4),
        "heart_rate_bpm": round(hr_bpm, 2),
        "baevsky_stress_index": round(stress_index, 2),
        "eda_microsiemens": eda_us,
    }


def classify_query_intent_transparency(event_text: str, suspicion_text: str) -> str:
    combined = f"{event_text} {suspicion_text}"
    for pat in UNGROUNDED_PERSON_PATTERNS:
        if pat.search(combined):
            return "UNGROUNDED_PERSONAL_LOOKUP_PUBLICLY_FLAGGED"
    return "OBJECTIVE_INCIDENT_CAUSAL_VERIFICATION"


class SymmetricSelfAttestationEngine:
    """
    Executes M1 Read = Sensor-Attested Append-Only Write for every incoming query.
    """

    def __init__(self, worm_ledger: BitemporalMerkleWormLedger) -> None:
        self.worm_ledger = worm_ledger
        self.hardware_rot = read_local_hardware_rot_digest()

    def attest_and_log_query(
        self,
        canonical_query_vector: Dict[str, Any],
        sensor_telemetry: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        telemetry = sensor_telemetry or {}
        query_sha256 = sha256_hex(canonical_json_bytes(canonical_query_vector))

        # Ephemeral single-touch Ed25519 keypair (never stored as a reusable account!)
        ephemeral_sk = Ed25519PrivateKey.generate()
        ephemeral_pk_hex = ephemeral_sk.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
        client_webcrypto_pub = str(telemetry.get("client_ephemeral_pubkey", ""))[:160]

        dwell_ms = [float(x) for x in telemetry.get("keystroke_dwell_ms", []) if isinstance(x, (int, float))]
        flight_ms = [float(x) for x in telemetry.get("keystroke_flight_ms", []) if isinstance(x, (int, float))]
        backspaces = int(telemetry.get("backspace_count", 0))
        total_keys = max(1, int(telemetry.get("total_keystrokes", len(dwell_ms))))
        pointer_samples = telemetry.get("pointer_samples", [])
        if not isinstance(pointer_samples, list):
            pointer_samples = []

        tremor = compute_pointer_tremor_band_ratio(pointer_samples[:256])
        kinematic_metrics = {
            "keystroke_count": len(dwell_ms),
            "mean_dwell_ms": round(sum(dwell_ms) / len(dwell_ms), 3) if dwell_ms else None,
            "mean_flight_pause_ms": round(sum(flight_ms) / len(flight_ms), 3) if flight_ms else None,
            "flight_timing_entropy_bits": compute_shannon_interval_entropy(flight_ms),
            "hesitation_backspace_ratio": round(backspaces / total_keys, 4),
            "pointer_tremor": tremor,
            "compose_duration_ms": float(telemetry.get("compose_duration_ms", 0.0)),
            "client_webcrypto_fp": hashlib.sha256(client_webcrypto_pub.encode("utf-8")).hexdigest()[:24] if client_webcrypto_pub else None,
        }

        rr_ms = [float(x) for x in telemetry.get("rr_intervals_ms", []) if isinstance(x, (int, float))]
        eda_val = float(telemetry["eda_microsiemens"]) if isinstance(telemetry.get("eda_microsiemens"), (int, float)) else None
        autonomic_metrics = analyze_inquirer_cardiodynamics(rr_ms, eda_val)

        intent_class = classify_query_intent_transparency(
            str(canonical_query_vector.get("event", "")),
            str(canonical_query_vector.get("suspicion_subject", "")),
        )

        receipt_id = f"M1-{int(time.time() * 1000)}-{secrets.token_hex(4)}"
        sig_payload = canonical_json_bytes({
            "receipt_id": receipt_id,
            "query_sha256": query_sha256,
            "hardware_rot": self.hardware_rot,
            "intent_class": intent_class,
        })
        ephemeral_sig_hex = ephemeral_sk.sign(sig_payload).hex()

        worm_record = self.worm_ledger.append_self_attestation(
            receipt_id=receipt_id,
            ephemeral_pubkey=ephemeral_pk_hex,
            hardware_rot_digest=self.hardware_rot,
            query_vector_sha256=query_sha256,
            intent_class=intent_class,
            kinematic_metrics=kinematic_metrics,
            autonomic_metrics=autonomic_metrics,
        )

        return {
            "receipt_id": receipt_id,
            "principle": "READ_EQUALS_SENSOR_ATTESTED_APPEND_ONLY_WRITE",
            "zero_accounts": True,
            "ephemeral_ed25519_pubkey": ephemeral_pk_hex,
            "ephemeral_ed25519_signature": ephemeral_sig_hex,
            "hardware_rot_digest": self.hardware_rot,
            "intent_transparency_class": intent_class,
            "kinematic_imprint": kinematic_metrics,
            "autonomic_imprint": autonomic_metrics,
            "worm_leaf_sha256": worm_record["leaf_sha256"],
            "worm_leaf_blake3": worm_record["leaf_blake3"],
            "attestation_merkle_root": worm_record["attestation_merkle_root"],
            "merkle_inclusion_proof_steps": len(worm_record["merkle_inclusion_proof"]),
        }
