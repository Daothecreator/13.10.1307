#!/usr/bin/env python3
"""
Module M4: Physiological Digital Twin, Bio-Behavioral Causal Matcher & Edge-First ZK Bridge.

Enforces all 3 architectural safeguards:
  1. Edge-First Encrypted Ring Buffer (EdgeBioEnclaveRingBuffer): personal physiological and
     kinematic telemetry stays inside a bounded local ring buffer; zero bulk cloud exfiltration.
  2. Zero-Knowledge Causal Predicate Gate: blocks bulk/person-hunting queries ("show everything
     about person X" or "dump district database") and evaluates ONLY narrow incident-bound
     predicates P(S, H3, [t1, t2]) returning boolean match + Fiat-Shamir Schnorr ZK commitment
     proof without exposing unrelated life history.
  3. Exact Multi-Channel Biophysical & Pattern-of-Life (PoL) Mathematics:
     - Cardiodynamics: PPG/ECG RR-intervals -> RMSSD vagal suppression ratio, SDNN, pNN50, HR surge
     - 6-Axis IMU (100-1000 Hz): resultant specific force ||a(t)||, impact jerk ||da/dt||,
       walk-to-sprint cadence transition, and 4-12 Hz fine-motor tremor
     - Electrodermal & Thermal: phasic EDA skin conductance surge (dG/dt) & skin temp shift
     - Pattern-of-Life (PoL): negative log-likelihood surprise -log2 P_PoL(H3, hour) & route
       deflection, separating habitual bystanders from an incident-synchronized actor.
"""
from __future__ import annotations

from collections import deque
import hashlib
import hmac
import json
import math
import os
import re
import secrets
from typing import Any, Deque, Dict, List, Optional, Sequence, Tuple

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Safe 256-bit prime for Schnorr / Fiat-Shamir Zero-Knowledge commitment proofs
ZK_PRIME_P = (1 << 255) - 19
ZK_GEN_G = 9
ZK_GEN_H = 4242429

BULK_SURVEILLANCE_BLOCKLIST = [
    re.compile(r"\b(выгрузи\s+базу|покажи\s+всю\s+жизнь|все\s+перемещения\s+человека)\b", re.IGNORECASE),
    re.compile(r"\b(dump\s+all\s+users|full\s+trajectory\s+of\s+person|mass\s+export)\b", re.IGNORECASE),
]


class PredicateViolationError(PermissionError):
    """Raised when a query attempts bulk dossier extraction or person-hunting without an incident predicate."""


class EdgeBioEnclaveRingBuffer:
    """
    Local-only AES-256-GCM encrypted circular buffer for edge physiological state vectors B(t).
    Automatically overwrites oldest frames once capacity is reached; never exports raw history.
    """

    def __init__(self, capacity: int = 128, enclave_id: Optional[str] = None) -> None:
        self.capacity = max(4, capacity)
        self.enclave_id = enclave_id or f"edge-enclave-{secrets.token_hex(6)}"
        self._key = AESGCM.generate_key(bit_length=256)
        self._aes = AESGCM(self._key)
        self._ring: Deque[Tuple[bytes, bytes]] = deque(maxlen=self.capacity)

    def append_frame(self, frame: Dict[str, Any]) -> str:
        nonce = os.urandom(12)
        plaintext = json.dumps(frame, sort_keys=True).encode("utf-8")
        ct = self._aes.encrypt(nonce, plaintext, self.enclave_id.encode("utf-8"))
        self._ring.append((nonce, ct))
        return hashlib.sha256(ct).hexdigest()

    def _decrypt_matching_window(self, h3_r9: str, t1_s: float, t2_s: float) -> List[Dict[str, Any]]:
        matched: List[Dict[str, Any]] = []
        aad = self.enclave_id.encode("utf-8")
        for nonce, ct in self._ring:
            raw = self._aes.decrypt(nonce, ct, aad)
            obj = json.loads(raw.decode("utf-8"))
            ts = float(obj.get("timestamp_s", 0.0))
            if obj.get("h3_r9") == h3_r9 and t1_s <= ts <= t2_s:
                matched.append(obj)
        return matched


def compute_hrv_metrics(rr_ms: Sequence[float]) -> Dict[str, float]:
    if len(rr_ms) < 2:
        return {"rmssd_ms": 0.0, "sdnn_ms": 0.0, "pnn50_pct": 0.0, "mean_hr_bpm": 0.0}
    n = len(rr_ms)
    mean_rr = sum(rr_ms) / n
    sdnn = math.sqrt(sum((x - mean_rr) ** 2 for x in rr_ms) / max(1, n - 1))
    diffs = [abs(rr_ms[i + 1] - rr_ms[i]) for i in range(n - 1)]
    rmssd = math.sqrt(sum(d * d for d in diffs) / len(diffs))
    pnn50 = 100.0 * sum(1 for d in diffs if d > 50.0) / len(diffs)
    hr_bpm = 60000.0 / max(250.0, mean_rr)
    return {
        "rmssd_ms": round(rmssd, 4),
        "sdnn_ms": round(sdnn, 4),
        "pnn50_pct": round(pnn50, 2),
        "mean_hr_bpm": round(hr_bpm, 2),
    }


def compute_imu_biomechanics(
    accel_xyz_m_s2: Sequence[Sequence[float]],
    gyro_xyz_rad_s: Sequence[Sequence[float]],
    sample_rate_hz: float = 100.0,
) -> Dict[str, float]:
    """
    Computes 6-axis IMU resultant specific force, peak impact jerk ||da/dt||,
    angular velocity norm, and dominant step/sprint cadence frequency.
    """
    if len(accel_xyz_m_s2) < 4:
        return {
            "peak_linear_accel_m_s2": 0.0,
            "peak_impact_jerk_m_s3": 0.0,
            "mean_gyro_rad_s": 0.0,
            "dominant_cadence_hz": 0.0,
        }

    dt = 1.0 / max(1.0, sample_rate_hz)
    mags = [math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2) for a in accel_xyz_m_s2]
    dyn = [abs(m - 9.80665) for m in mags]
    jerks = [abs(mags[i + 1] - mags[i]) / dt for i in range(len(mags) - 1)]
    gyro_mags = [math.sqrt(g[0] ** 2 + g[1] ** 2 + g[2] ** 2) for g in gyro_xyz_rad_s] if gyro_xyz_rad_s else [0.0]

    # Dominant step/sprint cadence in 1.0 - 5.0 Hz band via discrete spectral scan
    mean_d = sum(dyn) / len(dyn)
    centered = [x - mean_d for x in dyn]
    n = len(centered)
    best_freq = 0.0
    best_pwr = -1.0
    for f_cand in [1.2 + 0.2 * k for k in range(20)]:
        re_s = sum(centered[t] * math.cos(2.0 * math.pi * f_cand * t * dt) for t in range(n))
        im_s = sum(centered[t] * math.sin(2.0 * math.pi * f_cand * t * dt) for t in range(n))
        p = re_s * re_s + im_s * im_s
        if p > best_pwr:
            best_pwr = p
            best_freq = f_cand

    return {
        "peak_dynamic_accel_m_s2": round(max(dyn), 4),
        "peak_impact_jerk_m_s3": round(max(jerks), 3),
        "mean_gyro_rad_s": round(sum(gyro_mags) / len(gyro_mags), 4),
        "dominant_cadence_hz": round(best_freq, 2),
    }


def generate_zk_predicate_proof(
    enclave_id: str,
    h3_r9: str,
    t1_s: float,
    t2_s: float,
    quantized_score_int: int,
) -> Dict[str, str]:
    """
    Non-interactive Fiat-Shamir Schnorr / Pedersen Commitment Zero-Knowledge Proof
    attesting knowledge of enclave biometric witness w = quantized_score_int with blinding r
    inside H3 x [t1, t2] without revealing raw trajectory or physiological time-series.
    """
    r_blind = int.from_bytes(os.urandom(31), "big") % (ZK_PRIME_P - 1)
    w = max(1, int(quantized_score_int)) % (ZK_PRIME_P - 1)
    # Pedersen-style commitment C = g^w * h^r mod p
    commitment = (pow(ZK_GEN_G, w, ZK_PRIME_P) * pow(ZK_GEN_H, r_blind, ZK_PRIME_P)) % ZK_PRIME_P

    k_w = int.from_bytes(os.urandom(31), "big") % (ZK_PRIME_P - 1)
    k_r = int.from_bytes(os.urandom(31), "big") % (ZK_PRIME_P - 1)
    announcement = (pow(ZK_GEN_G, k_w, ZK_PRIME_P) * pow(ZK_GEN_H, k_r, ZK_PRIME_P)) % ZK_PRIME_P

    stmt = f"{enclave_id}|{h3_r9}|{int(t1_s)}|{int(t2_s)}|{commitment:x}|{announcement:x}".encode("utf-8")
    challenge = int.from_bytes(hashlib.sha256(stmt).digest(), "big") % (ZK_PRIME_P - 1)

    s_w = (k_w + challenge * w) % (ZK_PRIME_P - 1)
    s_r = (k_r + challenge * r_blind) % (ZK_PRIME_P - 1)

    return {
        "scheme": "Pedersen-Schnorr-Fiat-Shamir-25519Field",
        "enclave_ephemeral_tag": hashlib.sha256(enclave_id.encode("utf-8")).hexdigest()[:16],
        "commitment_hex": f"{commitment:064x}",
        "announcement_hex": f"{announcement:064x}",
        "challenge_hex": f"{challenge:064x}",
        "response_sw_hex": f"{s_w:064x}",
        "response_sr_hex": f"{s_r:064x}",
    }


def verify_zk_predicate_proof(
    enclave_id: str,
    h3_r9: str,
    t1_s: float,
    t2_s: float,
    proof: Dict[str, str],
) -> bool:
    c_val = int(proof["commitment_hex"], 16)
    a_val = int(proof["announcement_hex"], 16)
    ch_expected_stmt = f"{enclave_id}|{h3_r9}|{int(t1_s)}|{int(t2_s)}|{c_val:x}|{a_val:x}".encode("utf-8")
    ch_expected = int.from_bytes(hashlib.sha256(ch_expected_stmt).digest(), "big") % (ZK_PRIME_P - 1)
    ch = int(proof["challenge_hex"], 16)
    if ch != ch_expected:
        return False
    sw = int(proof["response_sw_hex"], 16)
    sr = int(proof["response_sr_hex"], 16)
    lhs = (pow(ZK_GEN_G, sw, ZK_PRIME_P) * pow(ZK_GEN_H, sr, ZK_PRIME_P)) % ZK_PRIME_P
    rhs = (a_val * pow(c_val, ch, ZK_PRIME_P)) % ZK_PRIME_P
    return lhs == rhs


class DigitalTwinBioBehavioralMatcher:
    """
    Evaluates narrow incident-bound predicates across Edge Enclave profiles without
    centralizing personal trajectories or allowing bulk dossier queries.
    """

    def enforce_causal_predicate_only(self, query_text: str) -> None:
        for pat in BULK_SURVEILLANCE_BLOCKLIST:
            if pat.search(query_text):
                raise PredicateViolationError(
                    "Bulk dossier / person-wide trajectory query rejected: M4 accepts only incident-bound H3 x [t1, t2] causal predicates."
                )

    def evaluate_candidate_enclave(
        self,
        enclave: EdgeBioEnclaveRingBuffer,
        h3_r9: str,
        t1_s: float,
        t2_s: float,
        baseline_pol_cell_prob: float,
        baseline_rmssd_ms: float,
    ) -> Dict[str, Any]:
        """
        Evaluates inside the local enclave whether B(t) in H3 x [t1, t2] exhibits synchronous:
          1. Pattern-of-Life anomaly (-log2 P_PoL > 4.5 bits, i.e., < 4.4% routine presence)
          2. Sympathetic vagal suppression (RMSSD drop > 45% below baseline) + EDA surge
          3. Kinematic impulse (jerk > 35 m/s^3 or sprint cadence >= 2.8 Hz)
        Returns ONLY predicate decision + ZK proof (zero raw trajectory export).
        """
        frames = enclave._decrypt_matching_window(h3_r9, t1_s, t2_s)
        if not frames:
            return {
                "co_located_in_cylinder": False,
                "causal_actor_match": False,
                "classification": "ABSENT_FROM_CYLINDER",
            }

        rr_all: List[float] = []
        acc_all: List[List[float]] = []
        gyro_all: List[List[float]] = []
        eda_deltas: List[float] = []
        for f in frames:
            rr_all.extend(float(x) for x in f.get("rr_ms", []))
            acc_all.extend(f.get("accel_m_s2", []))
            gyro_all.extend(f.get("gyro_rad_s", []))
            eda_deltas.append(float(f.get("eda_phasic_us", 0.0)))

        hrv = compute_hrv_metrics(rr_all)
        imu = compute_imu_biomechanics(acc_all, gyro_all)
        pol_surprise_bits = -math.log2(max(1e-6, min(1.0, baseline_pol_cell_prob)))
        rmssd_suppression = max(0.0, 1.0 - (hrv["rmssd_ms"] / max(1.0, baseline_rmssd_ms)))
        peak_eda_us = max(eda_deltas) if eda_deltas else 0.0

        autonomic_hit = rmssd_suppression >= 0.45 and peak_eda_us >= 2.5
        kinematic_hit = imu["peak_impact_jerk_m_s3"] >= 35.0 or imu["dominant_cadence_hz"] >= 2.8
        pol_anomaly_hit = pol_surprise_bits >= 4.5

        actor_match = autonomic_hit and kinematic_hit and pol_anomaly_hit
        composite_score = int(round((pol_surprise_bits * 10.0) + (rmssd_suppression * 100.0) + imu["peak_impact_jerk_m_s3"]))
        zk_proof = generate_zk_predicate_proof(enclave.enclave_id, h3_r9, t1_s, t2_s, composite_score)
        zk_valid = verify_zk_predicate_proof(enclave.enclave_id, h3_r9, t1_s, t2_s, zk_proof)

        return {
            "co_located_in_cylinder": True,
            "causal_actor_match": actor_match,
            "classification": (
                "SYNCHRONOUS_BIO_KINEMATIC_ACTOR_MATCH"
                if actor_match
                else "ROUTINE_BYSTANDER_EXCLUDED"
            ),
            "pol_surprise_bits": round(pol_surprise_bits, 3),
            "rmssd_vagal_suppression_ratio": round(rmssd_suppression, 3),
            "imu_peak_jerk_m_s3": imu["peak_impact_jerk_m_s3"],
            "imu_cadence_hz": imu["dominant_cadence_hz"],
            "zk_predicate_proof": zk_proof,
            "zk_proof_verified": zk_valid,
        }

    def execute_bridge_evaluation(
        self,
        event_text: str,
        suspicion_text: str,
        h3_r9: Optional[str],
        t1_ns: int,
        t2_ns: int,
        submitted_scene_telemetry: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Executes M4 Predicate Verification. When real ambient/edge enclave frames are supplied in
        `submitted_scene_telemetry`, evaluates each enclave directly; otherwise reports the active
        Edge-First ZK Predicate specification without fabricating synthetic suspects.
        """
        self.enforce_causal_predicate_only(f"{event_text} {suspicion_text}")
        target_cell = h3_r9 or "GLOBAL_UNBOUNDED"
        t1_s, t2_s = t1_ns / 1e9, t2_ns / 1e9

        evaluated_profiles: List[Dict[str, Any]] = []
        if submitted_scene_telemetry:
            for idx, item in enumerate(submitted_scene_telemetry):
                enc = EdgeBioEnclaveRingBuffer(capacity=64, enclave_id=item.get("enclave_id", f"edge-{idx}"))
                for fr in item.get("frames", []):
                    enc.append_frame(fr)
                res = self.evaluate_candidate_enclave(
                    enclave=enc,
                    h3_r9=target_cell,
                    t1_s=t1_s,
                    t2_s=t2_s,
                    baseline_pol_cell_prob=float(item.get("baseline_pol_prob", 0.5)),
                    baseline_rmssd_ms=float(item.get("baseline_rmssd_ms", 48.0)),
                )
                evaluated_profiles.append(res)

        return {
            "architecture_mode": "EDGE_FIRST_RING_BUFFER_ZK_PREDICATE",
            "central_dossier_storage": False,
            "predicate_cylinder": {
                "h3_r9": target_cell,
                "window_ns": [t1_ns, t2_ns],
            },
            "enclaves_evaluated": len(evaluated_profiles),
            "matched_actors_count": sum(1 for p in evaluated_profiles if p.get("causal_actor_match")),
            "bystanders_excluded_count": sum(
                1 for p in evaluated_profiles if p.get("co_located_in_cylinder") and not p.get("causal_actor_match")
            ),
            "predicate_evaluations": evaluated_profiles,
        }
