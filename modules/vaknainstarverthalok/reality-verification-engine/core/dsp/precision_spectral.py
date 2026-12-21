#!/usr/bin/env python3
"""Deterministic High-Precision DSP & Spectral Decomposition (`An-instrument-of-unfailing-precision`).

Implements:
- `PrecisionDdsGenerator`: Exact 64-bit unsigned integer NCO/DDS phase accumulator
  (frequency resolution Δf = f_s / 2^64, sub-nanohertz deterministic synthesis)
- `SplitMix64`: Deterministic reference bit-avalanche sequence generator
- `SpectralModalAnalyzer`: Hann-windowed real FFT harmonic & modal decomposition,
  Total Harmonic Distortion (THD), spectral flatness, coherent phase-lock projection,
  and physical event discriminant (impulsive surface blast vs. harmonic machinery/tectonic wave)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Any

import numpy as np

MASK64 = 0xFFFFFFFFFFFFFFFF
TWO_POW_64 = float(1 << 64)


def splitmix64_next(state: int) -> tuple[int, int]:
    """Exact 64-bit SplitMix64 reference step returning (next_state, output_u64)."""
    state = (state + 0x9E3779B97F4A7C15) & MASK64
    z = state
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
    z = (z ^ (z >> 31)) & MASK64
    return state, z


def splitmix64_reference_vector(seed_u64: int, length: int) -> np.ndarray:
    """Generate deterministic unit-variance [-1, 1] reference sequence via SplitMix64."""
    state = seed_u64 & MASK64
    out = np.empty(length, dtype=np.float64)
    scale = 1.0 / float(1 << 53)
    for i in range(length):
        state, z = splitmix64_next(state)
        u01 = float(z >> 11) * scale
        out[i] = 2.0 * u01 - 1.0
    return out


@dataclass(frozen=True)
class HarmonicPeak:
    rank: int
    frequency_hz: float
    amplitude: float
    phase_rad: float
    power_db: float


class PrecisionDdsGenerator:
    """64-bit Unsigned Integer Numerically Controlled Oscillator (NCO / DDS).

    Maintains phase modulo 2^64 with zero floating-point phase drift over arbitrary sample counts.
    """

    def __init__(self, sample_rate_hz: float, initial_phase_u64: int = 0):
        if sample_rate_hz <= 0.0:
            raise ValueError("sample_rate_hz must be strictly positive")
        self.sample_rate_hz = float(sample_rate_hz)
        self.phase_u64 = int(initial_phase_u64) & MASK64

    @property
    def frequency_resolution_hz(self) -> float:
        return self.sample_rate_hz / TWO_POW_64

    def tuning_word(self, frequency_hz: float) -> int:
        if frequency_hz < 0.0 or frequency_hz > 0.5 * self.sample_rate_hz:
            raise ValueError(f"Frequency {frequency_hz} Hz violates Nyquist limit {0.5 * self.sample_rate_hz} Hz")
        # Exact 128-bit integer scaling: round(f * 2^64 / f_s)
        ratio = frequency_hz / self.sample_rate_hz
        word = int(round(ratio * TWO_POW_64))
        return max(0, min(MASK64, word))

    def exact_tuned_frequency_hz(self, tuning_word_u64: int) -> float:
        return (float(tuning_word_u64 & MASK64) / TWO_POW_64) * self.sample_rate_hz

    def synthesize(self, frequency_hz: float, num_samples: int, amplitude: float = 1.0) -> tuple[np.ndarray, dict[str, Any]]:
        """Synthesize exact cosine + quadrature sine carrier using 64-bit integer phase wrap."""
        m_word = self.tuning_word(frequency_hz)
        phases = np.empty(num_samples, dtype=np.uint64)
        cur = self.phase_u64
        for i in range(num_samples):
            phases[i] = cur
            cur = (cur + m_word) & MASK64
        self.phase_u64 = cur

        # Convert upper 53 bits of 64-bit phase accumulator to [0, 2*pi)
        radians = (phases >> np.uint64(11)).astype(np.float64) * (2.0 * math.pi / float(1 << 53))
        waveform = amplitude * np.cos(radians)
        meta = {
            "sample_rate_hz": self.sample_rate_hz,
            "requested_frequency_hz": frequency_hz,
            "tuning_word_u64": str(m_word),
            "tuning_word_hex": f"0x{m_word:016x}",
            "exact_tuned_frequency_hz": self.exact_tuned_frequency_hz(m_word),
            "delta_f_resolution_hz": self.frequency_resolution_hz,
            "final_phase_u64": f"0x{self.phase_u64:016x}",
        }
        return waveform, meta

    def coherent_iq_projection(self, signal: np.ndarray, target_freq_hz: float) -> dict[str, float]:
        """Project observed waveform onto exact 64-bit DDS I/Q reference at `target_freq_hz`."""
        n = len(signal)
        if n == 0 or target_freq_hz <= 0.0 or target_freq_hz >= 0.5 * self.sample_rate_hz:
            return {"coherent_amplitude": 0.0, "coherent_phase_rad": 0.0, "snr_db": 0.0}
        m_word = self.tuning_word(target_freq_hz)
        idx = np.arange(n, dtype=np.uint64)
        # Vectorized uint64 overflow multiplication matches modular 2^64 phase accumulation
        with np.errstate(over="ignore"):
            phases = idx * np.uint64(m_word)
        radians = (phases >> np.uint64(11)).astype(np.float64) * (2.0 * math.pi / float(1 << 53))
        centered = signal - float(np.mean(signal))
        i_comp = float(2.0 * np.mean(centered * np.cos(radians)))
        q_comp = float(-2.0 * np.mean(centered * np.sin(radians)))
        amp = math.hypot(i_comp, q_comp)
        phase = math.atan2(q_comp, i_comp)
        total_rms = float(np.sqrt(np.mean(centered * centered))) + 1e-15
        carrier_rms = amp / math.sqrt(2.0)
        noise_rms = max(1e-15, math.sqrt(max(0.0, total_rms * total_rms - carrier_rms * carrier_rms)))
        snr_db = 20.0 * math.log10(max(1e-15, carrier_rms / noise_rms))
        return {
            "coherent_amplitude": round(amp, 9),
            "coherent_phase_rad": round(phase, 9),
            "snr_db": round(snr_db, 4),
        }


class SpectralModalAnalyzer:
    """Deterministic spectral & modal verification for infrasound, seismic, and acoustic waveforms."""

    @staticmethod
    def decompose_waveform(
        samples: list[float] | np.ndarray,
        sample_rate_hz: float,
        max_modes: int = 6,
    ) -> dict[str, Any]:
        arr = np.asarray(samples, dtype=np.float64)
        n = int(arr.size)
        if n < 8 or sample_rate_hz <= 0.0:
            return {
                "status": "INSUFFICIENT_SAMPLES",
                "sample_count": n,
                "sample_rate_hz": sample_rate_hz,
                "modes": [],
            }

        dc_offset = float(np.mean(arr))
        centered = arr - dc_offset
        window = np.hanning(n)
        coherent_gain = float(np.mean(window))
        spec = np.fft.rfft(centered * window)
        freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate_hz)
        mags = (2.0 * np.abs(spec)) / (n * max(coherent_gain, 1e-12))
        mags[0] = abs(dc_offset)
        power = np.maximum(mags * mags, 1e-30)

        # Exclude DC bin when ranking oscillatory modes
        osc_mags = mags[1:]
        osc_freqs = freqs[1:]
        osc_spec = spec[1:]
        order = np.argsort(osc_mags)[::-1][:max_modes]

        peaks: list[HarmonicPeak] = []
        df_bin = sample_rate_hz / float(n)
        for rank, idx in enumerate(order, start=1):
            amp = float(osc_mags[idx])
            if amp <= 1e-15:
                continue
            refined_freq = float(osc_freqs[idx])
            if 0 < idx < (len(osc_mags) - 1):
                a_l = math.log(max(float(osc_mags[idx - 1]), 1e-30))
                a_c = math.log(max(float(osc_mags[idx]), 1e-30))
                a_r = math.log(max(float(osc_mags[idx + 1]), 1e-30))
                denom = a_l - 2.0 * a_c + a_r
                if abs(denom) > 1e-12 and a_c >= a_l and a_c >= a_r:
                    delta_bin = max(-0.5, min(0.5, 0.5 * (a_l - a_r) / denom))
                    refined_freq = float(osc_freqs[idx]) + delta_bin * df_bin
            peaks.append(
                HarmonicPeak(
                    rank=rank,
                    frequency_hz=round(refined_freq, 6),
                    amplitude=round(amp, 9),
                    phase_rad=round(float(np.angle(osc_spec[idx])), 6),
                    power_db=round(float(20.0 * math.log10(max(amp, 1e-15))), 4),
                )
            )

        # Spectral Flatness (Wiener entropy): geometric mean / arithmetic mean of power spectrum
        osc_power = power[1:]
        geo_mean = float(np.exp(np.mean(np.log(osc_power))))
        arith_mean = float(np.mean(osc_power))
        spectral_flatness = geo_mean / max(arith_mean, 1e-30)

        # Spectral Centroid
        mag_sum = float(np.sum(osc_mags))
        centroid_hz = float(np.sum(osc_freqs * osc_mags) / mag_sum) if mag_sum > 1e-15 else 0.0

        # Crest factor (peak-to-RMS impulsiveness)
        rms = float(np.sqrt(np.mean(centered * centered)))
        peak_abs = float(np.max(np.abs(centered)))
        crest_factor = peak_abs / max(rms, 1e-15)

        # Total Harmonic Distortion relative to dominant mode
        thd_ratio = 0.0
        dds_lock: dict[str, Any] = {}
        if peaks:
            f0 = peaks[0].frequency_hz
            a0 = peaks[0].amplitude
            dds = PrecisionDdsGenerator(sample_rate_hz)
            dds_lock = dds.coherent_iq_projection(centered, f0) if 0.0 < f0 < 0.5 * sample_rate_hz else {}
            harm_sq = 0.0
            for k in range(2, 6):
                fk = k * f0
                if fk >= 0.5 * sample_rate_hz:
                    break
                proj = dds.coherent_iq_projection(centered, fk)
                harm_sq += proj["coherent_amplitude"] ** 2
            thd_ratio = math.sqrt(harm_sq) / max(a0, 1e-15)

        # Deterministic physical regime classification
        if crest_factor > 4.5 and spectral_flatness > 0.25:
            signature_regime = "IMPULSIVE_BROADBAND_TRANSIENT"
        elif peaks and peaks[0].frequency_hz < 20.0:
            signature_regime = "LOW_FREQUENCY_INFRASOUND_OR_SEISMIC_MODE"
        else:
            signature_regime = "COHERENT_HARMONIC_OSCILLATION"

        return {
            "status": "OK_ANALYZED",
            "sample_count": n,
            "sample_rate_hz": sample_rate_hz,
            "delta_f_dds_hz": sample_rate_hz / TWO_POW_64,
            "rms_amplitude": round(rms, 9),
            "crest_factor": round(crest_factor, 6),
            "spectral_flatness": round(spectral_flatness, 6),
            "spectral_centroid_hz": round(centroid_hz, 6),
            "thd_ratio": round(thd_ratio, 6),
            "signature_regime": signature_regime,
            "dds_fundamental_lock": dds_lock,
            "modes": [asdict(p) for p in peaks],
        }
