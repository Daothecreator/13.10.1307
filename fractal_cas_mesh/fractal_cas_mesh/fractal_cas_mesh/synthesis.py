from __future__ import annotations

import base64
import hashlib
import math
import struct
import zlib
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence, Tuple

import mpmath as mp
import numpy as np

from .cas import MerkleNode
from .storage import LocalCASStore


def encode_png_rgba(rgba: np.ndarray) -> bytes:
    """Deterministic pure-stdlib RGBA PNG encoder (zero external image library needed)."""
    if rgba.ndim != 3 or rgba.shape[2] != 4 or rgba.dtype != np.uint8:
        raise ValueError("rgba must be (H, W, 4) uint8 array")
    height, width, _ = rgba.shape

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw_rows = b"".join(b"\x00" + rgba[y].tobytes() for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(raw_rows, level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )


def _palette_from_scalar(field: np.ndarray, interior_mask: Optional[np.ndarray] = None) -> np.ndarray:
    """Deterministic cosine-gradient scientific colormap -> (H, W, 4) uint8 RGBA."""
    h, w = field.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 3] = 255
    norm = field.astype(np.float64)
    vmax = float(norm.max()) if norm.size else 1.0
    if vmax > 0.0:
        t = np.clip(norm / vmax, 0.0, 1.0)
    else:
        t = np.zeros_like(norm)

    r = (0.5 + 0.5 * np.cos(2.0 * np.pi * (t + 0.00))) * 255.0
    g = (0.5 + 0.5 * np.cos(2.0 * np.pi * (t + 0.33))) * 255.0
    b = (0.5 + 0.5 * np.cos(2.0 * np.pi * (t + 0.67))) * 255.0
    rgba[:, :, 0] = np.clip(r, 0, 255).astype(np.uint8)
    rgba[:, :, 1] = np.clip(g, 0, 255).astype(np.uint8)
    rgba[:, :, 2] = np.clip(b, 0, 255).astype(np.uint8)
    if interior_mask is not None:
        rgba[interior_mask, 0] = 10
        rgba[interior_mask, 1] = 14
        rgba[interior_mask, 2] = 26
    return rgba


def _resolve_generator(
    store: LocalCASStore, cid: str, preferred_type: Optional[str] = None
) -> Tuple[str, Dict[str, Any], int]:
    """Load and cryptographically verify either a generative_rule CID or universe_root CID."""
    raw = store.get_raw_block(cid)
    if raw is None:
        raise KeyError(f"CID {cid} not found in local CAS")
    _, _, payload = raw
    node = MerkleNode.from_payload(payload, expected_cid=cid)
    if node.kind == "generative_rule":
        return cid, node.body, len(payload)
    if node.kind == "universe_root":
        gen_cids = list(node.body.get("generator_cids", []))
        candidates: List[Tuple[str, Dict[str, Any], int]] = []
        for gcid in gen_cids:
            graw = store.get_raw_block(gcid)
            if graw is None:
                raise KeyError(f"Referenced generator CID {gcid} missing in local CAS")
            gnode = MerkleNode.from_payload(graw[2], expected_cid=gcid)
            candidates.append((gcid, gnode.body, len(graw[2])))
        if preferred_type == "spatial":
            for item in candidates:
                if item[1].get("type") in ("complex_dynamical", "ifs_attractor", "ifs_affine"):
                    return item
        elif preferred_type == "semantic":
            for item in candidates:
                if item[1].get("type") == "semantic_recursion":
                    return item
        if candidates:
            return candidates[0]
    raise ValueError(f"CID {cid} does not resolve to a compatible generative_rule")


def _mandelbrot_julia_float64(
    family: str,
    cx: float,
    cy: float,
    zoom: float,
    width: int,
    height: int,
    max_iter: int,
    c_real: float,
    c_imag: float,
    escape_r: float,
    power: int,
) -> Tuple[np.ndarray, np.ndarray]:
    span = 3.0 / max(zoom, 1e-12)
    aspect = width / max(1, height)
    xs = cx + np.linspace(-0.5, 0.5, width, dtype=np.float64) * (span * aspect)
    ys = cy + np.linspace(-0.5, 0.5, height, dtype=np.float64) * span
    xr, yi = np.meshgrid(xs, ys)

    if family == "mandelbrot":
        zr = np.zeros_like(xr)
        zi = np.zeros_like(yi)
        cr, ci = xr, yi
    else:
        zr = xr.copy()
        zi = yi.copy()
        cr = np.full_like(xr, c_real)
        ci = np.full_like(yi, c_imag)

    r2_bound = escape_r * escape_r
    iters = np.full(xr.shape, max_iter, dtype=np.int32)
    smooth = np.zeros(xr.shape, dtype=np.float64)
    active = np.ones(xr.shape, dtype=bool)

    for n in range(max_iter):
        if not np.any(active):
            break
        za_r = zr[active]
        za_i = zi[active]
        if power == 2:
            nr = za_r * za_r - za_i * za_i + cr[active]
            ni = 2.0 * za_r * za_i + ci[active]
        else:
            zc = (za_r + 1j * za_i) ** power + (cr[active] + 1j * ci[active])
            nr = zc.real
            ni = zc.imag
        mag2 = nr * nr + ni * ni
        escaped = mag2 > r2_bound
        if np.any(escaped):
            idx = np.flatnonzero(active)[escaped]
            iters.flat[idx] = n + 1
            nu = np.log2(np.maximum(1.0001, 0.5 * np.log(np.maximum(mag2[escaped], r2_bound + 1e-6))))
            smooth.flat[idx] = (n + 1) + 1.0 - nu
            active.flat[idx] = False
        zr[active] = nr[~escaped]
        zi[active] = ni[~escaped]

    interior = iters >= max_iter
    return smooth, interior


def _trace_reference_orbit(
    cr: Any, ci: Any, max_iter: int, ref_escape2: float
) -> Tuple[np.ndarray, np.ndarray, int]:
    ref_r = np.zeros(max_iter, dtype=np.float64)
    ref_i = np.zeros(max_iter, dtype=np.float64)
    zr, zi = mp.mpf(0), mp.mpf(0)
    ref_len = max_iter
    for n in range(max_iter):
        ref_r[n] = float(zr)
        ref_i[n] = float(zi)
        zr2, zi2 = zr * zr, zi * zi
        if zr2 + zi2 > ref_escape2:
            ref_len = n + 1
            break
        zi = 2 * zr * zi + ci
        zr = zr2 - zi2 + cr
    return ref_r, ref_i, ref_len


def _mandelbrot_perturbation_mpmath(
    cx_str: str,
    cy_str: str,
    zoom_str: str,
    width: int,
    height: int,
    max_iter: int,
    escape_r: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Arbitrary-precision mpmath reference orbit + zoom-scaled float64 perturbation deltas."""
    zoom = mp.mpf(zoom_str)
    dps = max(35, int(mp.ceil(mp.log10(max(zoom, mp.mpf(10))))) + 25)
    mp.mp.dps = dps
    cx = mp.mpf(cx_str)
    cy = mp.mpf(cy_str)
    r2_bound = escape_r * escape_r
    ref_escape2 = max(16.0, r2_bound * 4.0)

    s_mp = mp.mpf(3.0) / zoom
    s_float = float(s_mp)
    aspect = width / max(1, height)

    u_ref_r, u_ref_i = 0.0, 0.0
    ref_r, ref_i, ref_len = _trace_reference_orbit(cx, cy, max_iter, ref_escape2)
    if ref_len < max_iter:
        best_len = ref_len
        for ox, oy in [
            (-0.25, 0.0), (0.25, 0.0), (0.0, -0.25), (0.0, 0.25),
            (-0.2, -0.2), (0.2, 0.2), (-0.2, 0.2), (0.2, -0.2),
        ]:
            cand_r, cand_i, cand_len = _trace_reference_orbit(
                cx + s_mp * mp.mpf(ox * aspect),
                cy + s_mp * mp.mpf(oy),
                max_iter,
                ref_escape2,
            )
            if cand_len > best_len:
                ref_r, ref_i, ref_len = cand_r, cand_i, cand_len
                best_len = cand_len
                u_ref_r = ox * aspect
                u_ref_i = oy
                if best_len == max_iter:
                    break

    xs = np.linspace(-0.5, 0.5, width, dtype=np.float64) * aspect - u_ref_r
    ys = np.linspace(-0.5, 0.5, height, dtype=np.float64) - u_ref_i
    uc_r, uc_i = np.meshgrid(xs, ys)
    ur = np.zeros_like(uc_r)
    ui = np.zeros_like(uc_i)

    iters = np.full(uc_r.shape, max_iter, dtype=np.int32)
    smooth = np.zeros(uc_r.shape, dtype=np.float64)
    active = np.ones(uc_r.shape, dtype=bool)

    for n in range(ref_len):
        if not np.any(active):
            break
        Xr = ref_r[n]
        Xi = ref_i[n]
        ur_a = ur[active]
        ui_a = ui[active]
        zr_tot = Xr + s_float * ur_a
        zi_tot = Xi + s_float * ui_a
        mag2 = zr_tot * zr_tot + zi_tot * zi_tot
        escaped = mag2 > r2_bound
        if np.any(escaped):
            idx = np.flatnonzero(active)[escaped]
            iters.flat[idx] = n + 1
            nu = np.log2(np.maximum(1.0001, 0.5 * np.log(np.maximum(mag2[escaped], r2_bound + 1e-6))))
            smooth.flat[idx] = (n + 1) + 1.0 - nu
            active.flat[idx] = False
            if not np.any(active):
                break
        ur_a = ur[active]
        ui_a = ui[active]
        ur2 = ur_a * ur_a - ui_a * ui_a
        ui2 = 2.0 * ur_a * ui_a
        new_ur = 2.0 * (Xr * ur_a - Xi * ui_a) + s_float * ur2 + uc_r[active]
        new_ui = 2.0 * (Xr * ui_a + Xi * ur_a) + s_float * ui2 + uc_i[active]
        ur[active] = new_ur
        ui[active] = new_ui

    interior = iters >= max_iter
    return smooth, interior


def _ifs_right_compose_tile(
    ops: List[Dict[str, Any]],
    cx: float,
    cy: float,
    zoom: float,
    width: int,
    height: int,
    max_active: int = 50000,
) -> Tuple[np.ndarray, np.ndarray]:
    """Deterministic viewport-pruned right-composition IFS synthesizer."""
    norms = [float(np.linalg.svd(np.asarray(op["matrix"], dtype=np.float64), compute_uv=False)[0]) for op in ops]
    offs = [float(np.linalg.norm(np.asarray(op["offset"], dtype=np.float64))) for op in ops]
    R = max(0.5, max(offs) / max(1e-9, 1.0 - max(norms)) * 1.25)

    span = 2.5 / max(zoom, 1e-9)
    aspect = width / max(1, height)
    vx0 = cx - 0.5 * span * aspect
    vx1 = cx + 0.5 * span * aspect
    vy0 = cy - 0.5 * span
    vy1 = cy + 0.5 * span

    base_corners = np.array([[-R, -R], [R, -R], [R, R], [-R, R]], dtype=np.float64)
    mats = [np.asarray(op["matrix"], dtype=np.float64) for op in ops]
    vecs = [np.asarray(op["offset"], dtype=np.float64) for op in ops]

    M = np.eye(2, dtype=np.float64)[None, :, :]
    t = np.zeros((1, 2), dtype=np.float64)
    pixel_w = (vx1 - vx0) / max(1, width)
    pixel_h = (vy1 - vy0) / max(1, height)
    grid = np.zeros((height, width), dtype=np.float64)

    max_depth = min(100, max(24, int(math.ceil(math.log2(max(1.0, zoom)) + 26))))
    for _ in range(max_depth):
        if len(M) == 0:
            break
        corners = np.einsum("cj,nij->nci", base_corners, M) + t[:, None, :]
        xmin = corners[:, :, 0].min(axis=1)
        xmax = corners[:, :, 0].max(axis=1)
        ymin = corners[:, :, 1].min(axis=1)
        ymax = corners[:, :, 1].max(axis=1)

        keep = (xmax >= vx0) & (xmin <= vx1) & (ymax >= vy0) & (ymin <= vy1)
        M, t = M[keep], t[keep]
        xmin, xmax, ymin, ymax = xmin[keep], xmax[keep], ymin[keep], ymax[keep]
        if len(M) == 0:
            break

        done = ((xmax - xmin) <= pixel_w * 0.8) & ((ymax - ymin) <= pixel_h * 0.8)
        if np.any(done):
            mx = 0.5 * (xmin[done] + xmax[done])
            my = 0.5 * (ymin[done] + ymax[done])
            px = ((mx - vx0) / (vx1 - vx0) * width).astype(np.int32)
            py = ((vy1 - my) / (vy1 - vy0) * height).astype(np.int32)
            valid = (px >= 0) & (px < width) & (py >= 0) & (py < height)
            np.add.at(grid, (py[valid], px[valid]), 1.0)

        M, t = M[~done], t[~done]
        if len(M) == 0:
            break
        if len(M) * len(mats) > max_active:
            mx = 0.5 * (xmin[~done] + xmax[~done])
            my = 0.5 * (ymin[~done] + ymax[~done])
            px = ((mx - vx0) / (vx1 - vx0) * width).astype(np.int32)
            py = ((vy1 - my) / (vy1 - vy0) * height).astype(np.int32)
            valid = (px >= 0) & (px < width) & (py >= 0) & (py < height)
            np.add.at(grid, (py[valid], px[valid]), 1.0)
            break
        M_next = np.concatenate([M @ A for A in mats], axis=0)
        t_next = np.concatenate([np.einsum("nij,j->ni", M, b) + t for b in vecs], axis=0)
        M, t = M_next, t_next

    log_density = np.log1p(grid)
    empty_mask = grid <= 0.0
    return log_density, empty_mask


def probe_coordinate(
    store: LocalCASStore,
    cid: str,
    x_str: str,
    y_str: str,
    max_iter: int = 400,
    _resolved: Optional[Tuple[str, Dict[str, Any], int]] = None,
) -> Dict[str, Any]:
    """Exact arbitrary-precision mpmath evaluation at a single coordinate point."""
    gen_cid, rule, rule_bytes = (
        _resolved if _resolved is not None else _resolve_generator(store, cid, preferred_type="spatial")
    )
    gtype = rule["type"]
    if gtype == "complex_dynamical":
        family = rule.get("family", "mandelbrot")
        escape_r = float(rule.get("escape_radius", 2.0))
        power = int(rule.get("power", 2))
        prec = max(40, len(x_str) + len(y_str) + 15)
        mp.mp.dps = prec
        px, py = mp.mpf(x_str), mp.mpf(y_str)
        if family == "mandelbrot":
            z = mp.mpc(0, 0)
            c = mp.mpc(px, py)
        else:
            z = mp.mpc(px, py)
            c = mp.mpc(mp.mpf(str(rule.get("c_real", -0.7))), mp.mpf(str(rule.get("c_imag", 0.27015))))
        escaped_at = None
        for n in range(1, max_iter + 1):
            z = (z ** power) + c
            if abs(z) > escape_r:
                escaped_at = n
                break
        return {
            "generator_cid": gen_cid,
            "rule_bytes": rule_bytes,
            "coordinate": [x_str, y_str],
            "precision_dps": prec,
            "escaped": escaped_at is not None,
            "iterations": escaped_at if escaped_at is not None else max_iter,
            "final_modulus": float(min(abs(z), 1e12)),
        }
    elif gtype in ("ifs_attractor", "ifs_affine"):
        tile = synthesize_spatial_tile(
            store, gen_cid, cx=x_str, cy=y_str, zoom="50", width=32, height=32, max_iter=max_iter
        )
        arr = np.array(tile["field"], dtype=np.float64)
        return {
            "generator_cid": gen_cid,
            "rule_bytes": rule_bytes,
            "coordinate": [x_str, y_str],
            "local_density_mean": float(arr.mean()),
            "local_density_peak": float(arr.max()),
            "tile_sha256": tile["tile_sha256"],
        }
    raise ValueError(f"Unsupported spatial generator type: {gtype}")


def synthesize_spatial_tile(
    store: LocalCASStore,
    cid: str,
    cx: str | float = "0.0",
    cy: str | float = "0.0",
    zoom: str | float = "1.0",
    width: int = 128,
    height: int = 128,
    max_iter: int = 200,
) -> Dict[str, Any]:
    """Statelessly synthesize a coordinate-addressed tile from a compact CAS rule."""
    if width < 8 or width > 1024 or height < 8 or height > 1024:
        raise ValueError("width and height must be between 8 and 1024")
    gen_cid, rule, rule_bytes = _resolve_generator(store, cid, preferred_type="spatial")
    gtype = rule["type"]

    cx_str, cy_str, zoom_str = str(cx), str(cy), str(zoom)
    zoom_mp = mp.mpf(zoom_str)
    zoom_val = float(zoom_mp) if zoom_mp < mp.mpf("1e300") else 1e300

    if gtype == "complex_dynamical":
        family = rule.get("family", "mandelbrot")
        escape_r = float(rule.get("escape_radius", 2.0))
        power = int(rule.get("power", 2))
        c_real = float(rule.get("c_real", -0.7))
        c_imag = float(rule.get("c_imag", 0.27015))
        if family == "mandelbrot" and power == 2 and zoom_val > 1e11:
            precision_mode = "mpmath_perturbation"
            field, mask = _mandelbrot_perturbation_mpmath(
                cx_str, cy_str, zoom_str, width, height, max_iter, escape_r
            )
        else:
            precision_mode = "float64_vectorized"
            field, mask = _mandelbrot_julia_float64(
                family, float(cx_str), float(cy_str), zoom_val, width, height, max_iter, c_real, c_imag, escape_r, power
            )
    elif gtype in ("ifs_attractor", "ifs_affine"):
        precision_mode = "ifs_right_composition_pruning"
        field, mask = _ifs_right_compose_tile(
            rule["operators"], float(cx_str), float(cy_str), zoom_val, width, height
        )
    else:
        raise ValueError(f"Generator {gen_cid} of type {gtype!r} is not spatial")

    rgba = _palette_from_scalar(field, interior_mask=mask)
    png_bytes = encode_png_rgba(rgba)
    tile_sha256 = hashlib.sha256(rgba.tobytes()).hexdigest()

    raw_rgba_bytes = int(width * height * 4)
    raw_field_bytes = int(width * height * 8)
    synthesized_raw_bytes = raw_rgba_bytes + raw_field_bytes
    compression_ratio = round(synthesized_raw_bytes / max(1, rule_bytes), 2)
    log10_virtual = round(2.0 * math.log10(max(1.0, zoom_val)) + math.log10(raw_rgba_bytes), 2)

    return {
        "generator_cid": gen_cid,
        "generator_type": gtype,
        "precision_mode": precision_mode,
        "coordinate": {"cx": cx_str, "cy": cy_str, "zoom": zoom_str},
        "width": width,
        "height": height,
        "max_iter": max_iter,
        "tile_sha256": tile_sha256,
        "png_base64": base64.b64encode(png_bytes).decode("ascii"),
        "field": np.round(field, 4).tolist(),
        "stats": {
            "field_min": float(field.min()),
            "field_max": float(field.max()),
            "field_mean": float(field.mean()),
            "nonzero_ratio": float((~mask).mean()),
        },
        "compression_telemetry": {
            "stored_rule_bytes": rule_bytes,
            "synthesized_raw_bytes": synthesized_raw_bytes,
            "png_bytes": len(png_bytes),
            "compression_ratio": compression_ratio,
            "naive_pyramid_log10_bytes": log10_virtual,
        },
    }


@lru_cache(maxsize=512)
def _branch_orthogonal_matrix(rule_cid: str, branch_idx: int, dim: int) -> np.ndarray:
    """Deterministically synthesize a strict orthogonal Householder product Q_k (Q^T Q = I)."""
    digest = hashlib.sha256(f"{rule_cid}:branch:{branch_idx}:dim:{dim}".encode("utf-8")).digest()
    seed = int.from_bytes(digest[:8], "big")
    rng = np.random.default_rng(seed)
    q = np.eye(dim, dtype=np.float64)
    for _ in range(3):
        u = rng.normal(size=dim)
        norm = float(np.linalg.norm(u))
        if norm > 1e-12:
            u = u / norm
            h = np.eye(dim, dtype=np.float64) - 2.0 * np.outer(u, u)
            q = q @ h
    q.setflags(write=False)
    return q


def unfold_semantic_node(
    store: LocalCASStore,
    cid: str,
    path: Sequence[int] | str = (),
    _resolved: Optional[Tuple[str, Dict[str, Any], int]] = None,
) -> Dict[str, Any]:
    """Deterministically compute a semantic knowledge node and its unit-hypersphere embedding at path."""
    gen_cid, rule, rule_bytes = (
        _resolved if _resolved is not None else _resolve_generator(store, cid, preferred_type="semantic")
    )
    if rule.get("type") != "semantic_recursion":
        raise ValueError(f"Generator {gen_cid} is not semantic_recursion")

    if isinstance(path, str):
        indices = [int(p) for p in path.split(".") if p.strip() != ""]
    else:
        indices = [int(p) for p in path]

    dim = int(rule.get("dim", 8))
    alpha = float(rule.get("contraction_alpha", 0.618))
    branch_factor = int(rule.get("branch_factor", 3))
    labels: List[str] = list(rule.get("labels", [f"facet-{i}" for i in range(branch_factor)]))
    relation_type = str(rule.get("relation_type", "refines"))

    vec = np.asarray(rule.get("seed_vector", [1.0] + [0.0] * (dim - 1)), dtype=np.float64)
    vec = vec / np.linalg.norm(vec)

    pos_x, pos_y = 0.0, 0.0
    scale = 1.0
    lineage: List[str] = ["root"]
    parent_vec = vec.copy()

    for depth_i, b_idx in enumerate(indices):
        if b_idx < 0 or b_idx >= branch_factor:
            raise ValueError(f"Branch index {b_idx} out of range [0, {branch_factor})")
        parent_vec = vec.copy()
        q = _branch_orthogonal_matrix(gen_cid, b_idx, dim)
        rotated = q @ vec
        step = alpha ** (depth_i + 1)
        blended = (1.0 - step) * vec + step * rotated
        norm = float(np.linalg.norm(blended))
        vec = blended / (norm if norm > 1e-12 else 1.0)

        angle = 2.0 * math.pi * (b_idx / branch_factor) + 0.35 * depth_i
        scale *= alpha
        pos_x += scale * math.cos(angle)
        pos_y += scale * math.sin(angle)
        label = labels[b_idx % len(labels)]
        lineage.append(f"{label}#{b_idx}")

    norm_error = abs(float(np.linalg.norm(vec)) - 1.0)
    parent_cos = float(np.dot(parent_vec, vec))
    path_str = ".".join(str(i) for i in indices) if indices else "root"
    node_digest = hashlib.sha256(
        f"{gen_cid}:{path_str}:{vec.tobytes().hex()}".encode("utf-8")
    ).hexdigest()

    return {
        "generator_cid": gen_cid,
        "stored_rule_bytes": rule_bytes,
        "path": path_str,
        "depth": len(indices),
        "lineage": lineage,
        "relation_type": relation_type,
        "spatial_coord": {"x": round(pos_x, 8), "y": round(pos_y, 8), "scale": round(scale, 8)},
        "embedding": [round(float(x), 6) for x in vec],
        "invariant_check": {
            "unit_norm": float(np.linalg.norm(vec)),
            "norm_error": norm_error,
            "parent_cosine_similarity": round(parent_cos, 6),
            "preserved": norm_error < 1e-9,
        },
        "node_digest": node_digest,
    }


def unfold_semantic_subtree(
    store: LocalCASStore,
    cid: str,
    start_path: str = "",
    rel_depth: int = 2,
) -> Dict[str, Any]:
    """Unfold a self-similar subtree from any zoom path without materializing nodes on disk."""
    if rel_depth < 0 or rel_depth > 5:
        raise ValueError("rel_depth must be between 0 and 5 per request")
    resolved = _resolve_generator(store, cid, preferred_type="semantic")
    gen_cid, rule, rule_bytes = resolved
    branch_factor = int(rule.get("branch_factor", 3))
    base_indices = [int(p) for p in start_path.split(".") if p.strip() != ""]

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []

    def _walk(cur_idx: List[int], rem: int) -> None:
        cur_node = unfold_semantic_node(store, gen_cid, cur_idx, _resolved=resolved)
        nodes.append(cur_node)
        if rem <= 0:
            return
        for b in range(branch_factor):
            child_idx = cur_idx + [b]
            child_path = ".".join(str(i) for i in child_idx)
            edges.append(
                {
                    "from": cur_node["path"],
                    "to": child_path,
                    "relation": cur_node["relation_type"],
                }
            )
            _walk(child_idx, rem - 1)

    _walk(base_indices, rel_depth)
    virtual_space_at_max = sum(branch_factor ** d for d in range(len(base_indices) + rel_depth + 1))
    return {
        "generator_cid": gen_cid,
        "stored_rule_bytes": rule_bytes,
        "unfolded_node_count": len(nodes),
        "virtual_tree_capacity_to_depth": virtual_space_at_max,
        "nodes": nodes,
        "edges": edges,
    }


def search_semantic_coordinate_space(
    store: LocalCASStore,
    cid: str,
    query_vector: Sequence[float],
    max_depth: int = 8,
    beam_width: int = 4,
) -> Dict[str, Any]:
    """Beam-search infinite virtual semantic fractal space without storing an index on disk."""
    resolved = _resolve_generator(store, cid, preferred_type="semantic")
    gen_cid, rule, rule_bytes = resolved
    if rule.get("type") != "semantic_recursion":
        raise ValueError(f"Generator {gen_cid} is not semantic_recursion")
    dim = int(rule.get("dim", 8))
    branch_factor = int(rule.get("branch_factor", 3))
    qvec = np.asarray(query_vector, dtype=np.float64)
    if qvec.shape != (dim,):
        raise ValueError(f"query_vector shape {qvec.shape} does not match manifold dim {dim}")
    qnorm = float(np.linalg.norm(qvec))
    if qnorm <= 1e-12:
        raise ValueError("query_vector must be non-zero")
    qvec = qvec / qnorm

    root = unfold_semantic_node(store, gen_cid, [], _resolved=resolved)
    root_sim = float(np.dot(np.asarray(root["embedding"], dtype=np.float64), qvec))
    beam: List[Tuple[float, List[int], Dict[str, Any]]] = [(root_sim, [], root)]
    best = (root_sim, [], root)
    evaluated = 1

    for _ in range(max_depth):
        candidates: List[Tuple[float, List[int], Dict[str, Any]]] = []
        for _, path_idx, _ in beam:
            for b in range(branch_factor):
                c_idx = path_idx + [b]
                c_node = unfold_semantic_node(store, gen_cid, c_idx, _resolved=resolved)
                evaluated += 1
                sim = float(np.dot(np.asarray(c_node["embedding"], dtype=np.float64), qvec))
                item = (sim, c_idx, c_node)
                candidates.append(item)
                if sim > best[0]:
                    best = item
        candidates.sort(key=lambda x: x[0], reverse=True)
        beam = candidates[:beam_width]

    virtual_nodes = (branch_factor ** (max_depth + 1) - 1) // max(1, branch_factor - 1)
    return {
        "generator_cid": gen_cid,
        "stored_rule_bytes": rule_bytes,
        "evaluated_nodes": evaluated,
        "virtual_space_nodes": virtual_nodes,
        "best_cosine_similarity": round(best[0], 6),
        "best_node": best[2],
        "top_beam": [
            {"similarity": round(sim, 6), "path": node["path"], "lineage": node["lineage"]}
            for sim, _, node in beam
        ],
    }
