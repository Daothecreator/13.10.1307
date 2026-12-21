#!/usr/bin/env python3
"""Local Edge Biometric & Micro-Kinematic Vector Processor (`B(t)`).

Computes deterministic physiological & microlocation features locally inside the edge enclave
without ever exporting raw `B(t)` samples off-device:
- PPG / ECG Inter-Beat Intervals (`ibi_ms`) -> RMSSD, SDNN, pNN50, Heart Rate BPM, Acute Stress Ratio
- 6-Axis IMU (`vx, vy` signed velocity 2D complex/component DFT for exact unrectified tremor frequency
  in 4–12 Hz + 3-axis acceleration shock peak in g)
- Electrodermal Activity (`eda_us`) & Skin Temperature (`skin_temp_c`)
- Hypsometric Barometric Floor Altitude: Δh = -(R * T0 / (g * M)) * ln(P / P0) + UWB/Wi-Fi RTT fusion
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

STANDARD_GRAVITY_M_S2 = 9.80665
GAS_CONST_R = 8.314462618
DRY_AIR_MOLAR_MASS = 0.0289644


class BiometricVectorProcessor:
    """Extracts enclave-internal predicates from physiological & kinematic time-series `B(t)`."""

    @staticmethod
    def compute_hrv_metrics(ibi_ms_series: list[float]) -> dict[str, float]:
        arr = np.asarray(ibi_ms_series, dtype=np.float64)
        if arr.size < 3:
            return {"hr_bpm": 0.0, "rmssd_ms": 0.0, "sdnn_ms": 0.0, "pnn50_pct": 0.0, "acute_stress_score": 0.0}
        diffs = np.diff(arr)
        rmssd = float(np.sqrt(np.mean(diffs * diffs)))
        sdnn = float(np.std(arr, ddof=1))
        pnn50 = float(100.0 * np.mean(np.abs(diffs) > 50.0))
        mean_ibi = float(np.mean(arr))
        hr_bpm = 60000.0 / max(mean_ibi, 1.0)
        # Sympathetic stress elevation when HR rises and vagal RMSSD collapses
        stress_score = min(1.0, max(0.0, (hr_bpm - 65.0) / 75.0 * 0.5 + max(0.0, (45.0 - rmssd) / 45.0) * 0.5))
        return {
            "hr_bpm": round(hr_bpm, 3),
            "rmssd_ms": round(rmssd, 4),
            "sdnn_ms": round(sdnn, 4),
            "pnn50_pct": round(pnn50, 3),
            "acute_stress_score": round(stress_score, 4),
        }

    @staticmethod
    def compute_imu_tremor_and_shock(
        vx_m_s: list[float],
        vy_m_s: list[float],
        accel_xyz_m_s2: list[tuple[float, float, float]] | None = None,
        sample_rate_hz: float = 200.0,
    ) -> dict[str, float]:
        """Compute unrectified 2D signed-velocity DFT tremor peak (preserving true 8 Hz peak without 2f doubling)."""
        vx = np.asarray(vx_m_s, dtype=np.float64)
        vy = np.asarray(vy_m_s, dtype=np.float64)
        tremor_hz = 0.0
        tremor_amp = 0.0
        if vx.size >= 16 and vx.size == vy.size and sample_rate_hz > 0.0:
            vx_c = vx - np.mean(vx)
            vy_c = vy - np.mean(vy)
            win = np.hanning(vx.size)
            spec_x = np.fft.rfft(vx_c * win)
            spec_y = np.fft.rfft(vy_c * win)
            freqs = np.fft.rfftfreq(vx.size, d=1.0 / sample_rate_hz)
            # Combine component power spectra without nonlinear time-domain magnitude rectification
            joint_mag = np.sqrt(np.abs(spec_x) ** 2 + np.abs(spec_y) ** 2) * (2.0 / max(float(np.sum(win)), 1e-9))
            if joint_mag.size > 1:
                idx = int(np.argmax(joint_mag[1:]) + 1)
                tremor_hz = float(freqs[idx])
                tremor_amp = float(joint_mag[idx])

        peak_g = 1.0
        if accel_xyz_m_s2:
            a_arr = np.asarray(accel_xyz_m_s2, dtype=np.float64)
            norms = np.linalg.norm(a_arr, axis=1)
            peak_g = float(np.max(norms) / STANDARD_GRAVITY_M_S2)

        return {
            "dominant_tremor_hz": round(tremor_hz, 4),
            "tremor_velocity_amp_m_s": round(tremor_amp, 6),
            "peak_shock_g": round(peak_g, 4),
        }

    @staticmethod
    def compute_barometric_floor_delta(
        pressure_hpa: float,
        reference_sea_or_ground_hpa: float = 1013.25,
        ambient_temp_c: float = 20.0,
    ) -> dict[str, float]:
        """Hypsometric formula converting barometric pressure ratio into vertical meters & building floor."""
        if pressure_hpa <= 0.0 or reference_sea_or_ground_hpa <= 0.0:
            return {"delta_altitude_m": 0.0, "estimated_floor_index": 0.0}
        t_kelvin = ambient_temp_c + 273.15
        scale_height = (GAS_CONST_R * t_kelvin) / (STANDARD_GRAVITY_M_S2 * DRY_AIR_MOLAR_MASS)
        delta_h = -scale_height * math.log(pressure_hpa / reference_sea_or_ground_hpa)
        return {
            "delta_altitude_m": round(delta_h, 3),
            "estimated_floor_index": round(delta_h / 3.5, 1),
        }

    @classmethod
    def evaluate_enclave_vector(cls, telemetry_bundle: dict[str, Any]) -> dict[str, Any]:
        hrv = cls.compute_hrv_metrics(telemetry_bundle.get("ibi_ms", []))
        imu = cls.compute_imu_tremor_and_shock(
            telemetry_bundle.get("vx_m_s", []),
            telemetry_bundle.get("vy_m_s", []),
            telemetry_bundle.get("accel_xyz_m_s2"),
            float(telemetry_bundle.get("imu_sample_rate_hz", 200.0)),
        )
        baro = cls.compute_barometric_floor_delta(
            float(telemetry_bundle.get("pressure_hpa", 1013.25)),
            float(telemetry_bundle.get("reference_pressure_hpa", 1013.25)),
            float(telemetry_bundle.get("ambient_temp_c", 20.0)),
        )
        return {
            "hrv_summary": hrv,
            "imu_kinematics": imu,
            "barometric_microlocation": baro,
            "uwb_tof_range_m": telemetry_bundle.get("uwb_tof_range_m"),
            "wifi_rtt_80211mc_m": telemetry_bundle.get("wifi_rtt_m"),
        }
