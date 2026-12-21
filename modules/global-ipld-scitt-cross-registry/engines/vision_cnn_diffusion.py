#!/usr/bin/env python3
"""
1. Deep Vision CNN Pipeline (Tensor Contraction):
   Input: [B, C, H, W] -> Conv2D -> BatchNorm -> ReLU -> MaxPool -> Flatten -> Linear -> Softmax
2. Conditional Molecular / Protein Reverse Diffusion:
   Diffusion(z_t | z_{t-1}, condition=protein_seq) -> 3D C-alpha Coordinates & Molecular Contact Graph
"""
from __future__ import annotations

from typing import Dict, List
import numpy as np


def conv2d_nchw(x: np.ndarray, w: np.ndarray, b: np.ndarray) -> np.ndarray:
    b_sz, c_in, h, w_in = x.shape
    c_out, _, kh, kw = w.shape
    oh, ow = h - kh + 1, w_in - kw + 1
    out = np.zeros((b_sz, c_out, oh, ow), dtype=np.float64)
    for i in range(oh):
        for j in range(ow):
            patch = x[:, :, i:i+kh, j:j+kw]  # [B, C_in, kh, kw]
            out[:, :, i, j] = np.tensordot(patch, w, axes=([1, 2, 3], [1, 2, 3])) + b[None, :]
    return out


def batchnorm2d(x: np.ndarray, eps: float = 1e-5) -> np.ndarray:
    mean = x.mean(axis=(0, 2, 3), keepdims=True)
    var = x.var(axis=(0, 2, 3), keepdims=True)
    return (x - mean) / np.sqrt(var + eps)


def maxpool2d(x: np.ndarray, kernel: int = 2) -> np.ndarray:
    b_sz, c, h, w = x.shape
    oh, ow = h // kernel, w // kernel
    reshaped = x[:, :, :oh*kernel, :ow*kernel].reshape(b_sz, c, oh, kernel, ow, kernel)
    return reshaped.max(axis=(3, 5))


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=-1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=-1, keepdims=True)


def run_deep_vision_cnn(seed: int = 11) -> Dict[str, object]:
    rng = np.random.default_rng(seed)
    x = rng.normal(0.0, 1.0, size=(2, 3, 8, 8))          # [B=2, C=3, H=8, W=8]
    w_conv = rng.normal(0.0, 0.25, size=(4, 3, 3, 3))    # [C_out=4, C_in=3, 3, 3]
    b_conv = np.zeros(4)
    h1 = conv2d_nchw(x, w_conv, b_conv)                  # [2, 4, 6, 6]
    h2 = batchnorm2d(h1)
    h3 = np.maximum(0.0, h2)                             # ReLU
    h4 = maxpool2d(h3, kernel=2)                         # [2, 4, 3, 3]
    flat = h4.reshape(h4.shape[0], -1)                   # [2, 36]
    w_lin = rng.normal(0.0, 0.2, size=(flat.shape[1], 3))
    b_lin = np.zeros(3)
    logits = flat @ w_lin + b_lin                        # [2, 3]
    probs = softmax(logits)
    return {
        "input_shape": list(x.shape),
        "conv_shape": list(h1.shape),
        "pool_shape": list(h4.shape),
        "flatten_shape": list(flat.shape),
        "output_probs": np.round(probs, 6).tolist(),
        "prob_row_sums": [round(float(s), 6) for s in probs.sum(axis=-1)],
    }


AA_HYDROPATHY = {
    "A": 1.8, "C": 2.5, "D": -3.5, "E": -3.5, "F": 2.8,
    "G": -0.4, "H": -3.2, "I": 4.5, "K": -3.9, "L": 3.8,
    "M": 1.9, "N": -3.5, "P": -1.6, "Q": -3.5, "R": -4.5,
    "S": -0.8, "T": -0.7, "V": 4.2, "W": -0.9, "Y": -1.3,
}


def run_protein_reverse_diffusion(
    protein_seq: str = "MKTAYIAKQRQISFVKSHFSRQ", steps: int = 40, seed: int = 23
) -> Dict[str, object]:
    """
    Reverse DDPM sampling conditioned on amino-acid sequence producing 3D C-alpha
    coordinates (Angstroms) with physical peptide bond length (~3.8 A) and contact graph.
    """
    rng = np.random.default_rng(seed)
    n_res = len(protein_seq)
    # Conditioned alpha-helix prior (radius 2.3 A, rise 1.5 A/res, 100 deg/res)
    idx = np.arange(n_res, dtype=np.float64)
    hydro = np.array([AA_HYDROPATHY.get(aa, 0.0) for aa in protein_seq])
    angles = np.deg2rad(100.0 * idx)
    target_prior = np.stack([
        (2.3 + 0.08 * hydro) * np.cos(angles),
        (2.3 + 0.08 * hydro) * np.sin(angles),
        1.5 * idx,
    ], axis=-1)

    betas = np.linspace(1e-3, 0.08, steps)
    alphas = 1.0 - betas
    alpha_bars = np.cumprod(alphas)

    z = rng.normal(0.0, 2.5, size=(n_res, 3))
    for t in reversed(range(steps)):
        a_t = alphas[t]
        ab_t = alpha_bars[t]
        # Score-guided denoising step toward sequence-conditioned physical manifold
        eps_pred = (z - np.sqrt(ab_t) * target_prior) / np.sqrt(max(1.0 - ab_t, 1e-6))
        mean = (1.0 / np.sqrt(a_t)) * (z - ((1.0 - a_t) / np.sqrt(max(1.0 - ab_t, 1e-6))) * eps_pred)
        noise = rng.normal(0.0, np.sqrt(betas[t]), size=z.shape) if t > 0 else 0.0
        z = mean + noise

    # Compute sequential C-alpha bond lengths and 8.0 A contact graph
    bond_lengths = np.linalg.norm(np.diff(z, axis=0), axis=-1)
    dist_mat = np.linalg.norm(z[:, None, :] - z[None, :, :], axis=-1)
    edges = [
        [int(i), int(j)]
        for i in range(n_res)
        for j in range(i + 2, n_res)
        if dist_mat[i, j] < 8.0
    ]
    return {
        "protein_seq": protein_seq,
        "num_residues": n_res,
        "diffusion_steps": steps,
        "mean_ca_bond_angstrom": round(float(np.mean(bond_lengths)), 4),
        "contact_graph_edges_lt_8A": len(edges),
        "sample_coords_first_3": np.round(z[:3], 4).tolist(),
    }


if __name__ == "__main__":
    print("CNN:", run_deep_vision_cnn())
    print("DIFFUSION:", run_protein_reverse_diffusion())
