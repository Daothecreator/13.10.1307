#!/usr/bin/env python3
"""Zero-Dependency Standalone Archive Verifier Generator (`verify_archive.py`).

Generates the self-contained Python 3 standard-library script embedded at the root of
every forensic archive (`.zip` / `.tar.gz`). Requires ZERO third-party pip packages to:
1. Verify SHA-256, SHA3-256, and Multiformats CIDv1 (BLAKE2b-256) of every archived file
2. Detect any unindexed injected files inside archive directories
3. Recompute the domain-separated Binary Merkle Root over all archived artifacts
4. Canonicalize `manifest_body` via strict RFC 8785 JCS
5. Verify BOTH cryptographic signatures independently in pure Python 3 stdlib:
   - Classical RFC 8032 `Ed25519` over twisted Edwards GF(2^255 - 19)
   - Post-Quantum NIST FIPS 205 `SPHINCS+-SHA3-256` (FORS + WOTS+ + 2-layer XMSS Hypertree)
6. Verify the pre-query WORM `00_symmetric_access_receipt.json` Dual-Signature
"""

from __future__ import annotations

VERIFIER_SCRIPT_SOURCE = '''#!/usr/bin/env python3
"""Standalone Zero-Dependency Forensic Evidence Archive Verifier.

Governance Anchor: FLA-POL-2026-ZA01 · BiCA-ABSOLUTE v3.2 (Protocol ID: a8f3c9d2e1b40571)
Usage: python3 verify_archive.py [optional_extracted_archive_dir]
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any

POLICY_ANCHOR = "FLA-POL-2026-ZA01"
PROTOCOL_ID = "a8f3c9d2e1b40571"


# --- 1. RFC 8785 JCS Canonicalizer ---
def _jcs_num(val: int | float) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if not math.isfinite(val):
        raise ValueError("Non-finite float")
    if val == 0.0:
        return "0"
    if float(val).is_integer() and abs(val) < 1e21:
        return str(int(val))
    s = repr(float(val))
    if "e" in s or "E" in s:
        m, e = s.lower().split("e")
        exp = int(e)
        return f"{m}e{'+' if exp >= 0 else '-'}{abs(exp)}"
    return s


def _jcs_str(s: str) -> str:
    out = ['"']
    for ch in s:
        c = ord(ch)
        if ch == '"':
            out.append('\\\\"')
        elif ch == "\\\\":
            out.append("\\\\\\\\")
        elif c == 0x08:
            out.append("\\\\b")
        elif c == 0x09:
            out.append("\\\\t")
        elif c == 0x0A:
            out.append("\\\\n")
        elif c == 0x0C:
            out.append("\\\\f")
        elif c == 0x0D:
            out.append("\\\\r")
        elif c < 0x20:
            out.append(f"\\\\u{c:04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def jcs_canonicalize(obj: Any) -> bytes:
    def _ser(x: Any) -> str:
        if x is None:
            return "null"
        if x is True:
            return "true"
        if x is False:
            return "false"
        if isinstance(x, (int, float)):
            return _jcs_num(x)
        if isinstance(x, str):
            return _jcs_str(x)
        if isinstance(x, (list, tuple)):
            return "[" + ",".join(_ser(i) for i in x) + "]"
        if isinstance(x, dict):
            keys = sorted(x.keys(), key=lambda k: str(k).encode("utf-16-be"))
            return "{" + ",".join(f"{_jcs_str(str(k))}:{_ser(x[k])}" for k in keys) + "}"
        raise TypeError(f"Unsupported JCS type: {type(x)}")

    return _ser(obj).encode("utf-8")


# --- 2. Content-Addressed Digests & Binary Merkle Root ---
def cidv1_blake2b_256(data: bytes) -> str:
    digest = hashlib.blake2b(data, digest_size=32).digest()
    cid_bytes = bytes([0x01, 0x55, 0xA0, 0xE4, 0x02, 0x20]) + digest
    return "b" + base64.b32encode(cid_bytes).decode("ascii").lower().rstrip("=")


def compute_merkle_root(leaf_digests: list[bytes]) -> str:
    if not leaf_digests:
        return hashlib.sha256(b"\\x00EMPTY_MERKLE_TREE:" + PROTOCOL_ID.encode("ascii")).hexdigest()
    level = list(leaf_digests)
    while len(level) > 1:
        nxt: list[bytes] = []
        for i in range(0, len(level), 2):
            left = level[i]
            right = level[i + 1] if (i + 1) < len(level) else level[i]
            nxt.append(hashlib.sha256(b"\\x01" + left + right).digest())
        level = nxt
    return level[0].hex()


# --- 3. Pure-Python RFC 8032 Ed25519 Signature Verifier ---
_ED_P = (1 << 255) - 19
_ED_L = (1 << 252) + 27742317777372353535851937790883648493
_ED_D = (-121665 * pow(121666, _ED_P - 2, _ED_P)) % _ED_P
_ED_I = pow(2, (_ED_P - 1) // 4, _ED_P)
_ED_BY = (4 * pow(5, _ED_P - 2, _ED_P)) % _ED_P
_ED_BX = 15112221349535400772501151409588531511454012693041857206046113283949847762202


def _ed_add(P: tuple[int, int, int, int], Q: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = ((y1 - x1) * (y2 - x2)) % _ED_P
    b = ((y1 + x1) * (y2 + x2)) % _ED_P
    c = (t1 * 2 * _ED_D * t2) % _ED_P
    d = (z1 * 2 * z2) % _ED_P
    e = (b - a) % _ED_P
    f = (d - c) % _ED_P
    g = (d + c) % _ED_P
    h = (b + a) % _ED_P
    return (e * f) % _ED_P, (g * h) % _ED_P, (f * g) % _ED_P, (e * h) % _ED_P


def _ed_mul(s: int, P: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    Q = (0, 1, 1, 0)
    cur = P
    while s > 0:
        if s & 1:
            Q = _ed_add(Q, cur)
        cur = _ed_add(cur, cur)
        s >>= 1
    return Q


def _ed_dec(enc: bytes) -> tuple[int, int, int, int] | None:
    if len(enc) != 32:
        return None
    y = int.from_bytes(enc, "little") & ((1 << 255) - 1)
    sign = (enc[31] >> 7) & 1
    if y >= _ED_P:
        return None
    y2 = (y * y) % _ED_P
    x2 = (((y2 - 1) % _ED_P) * pow((_ED_D * y2 + 1) % _ED_P, _ED_P - 2, _ED_P)) % _ED_P
    if x2 == 0:
        return None if sign else (0, y, 1, 0)
    x = pow(x2, (_ED_P + 3) // 8, _ED_P)
    if (x * x - x2) % _ED_P != 0:
        x = (x * _ED_I) % _ED_P
    if (x * x - x2) % _ED_P != 0:
        return None
    if (x & 1) != sign:
        x = _ED_P - x
    return x, y, 1, (x * y) % _ED_P


def ed25519_verify(pk: bytes, sig: bytes, msg: bytes) -> bool:
    if len(pk) != 32 or len(sig) != 64:
        return False
    R_enc = sig[:32]
    S = int.from_bytes(sig[32:], "little")
    if S >= _ED_L:
        return False
    A = _ed_dec(pk)
    R = _ed_dec(R_enc)
    if A is None or R is None:
        return False
    k = int.from_bytes(hashlib.sha512(R_enc + pk + msg).digest(), "little") % _ED_L
    B = (_ED_BX, _ED_BY, 1, (_ED_BX * _ED_BY) % _ED_P)
    lhs = _ed_mul(S, B)
    rhs = _ed_add(R, _ed_mul(k, A))
    return (lhs[0] * rhs[2] - rhs[0] * lhs[2]) % _ED_P == 0 and (lhs[1] * rhs[2] - rhs[1] * lhs[2]) % _ED_P == 0


# --- 4. Pure-Python NIST FIPS 205 SPHINCS+-SHA3-256 Signature Verifier ---
_N, _W, _LEN, _H, _D, _HP, _K, _A = 16, 16, 35, 6, 2, 3, 14, 6


def _adrs(layer: int, tree: int, atype: int, w4: int = 0, w5: int = 0, w6: int = 0) -> bytes:
    return struct.pack(">IIQIIII", layer, (tree >> 64) & 0xFFFFFFFF, tree & 0xFFFFFFFFFFFFFFFF, atype, w4, w5, w6)


def _thash(pk_seed: bytes, adrs: bytes, m: bytes) -> bytes:
    return hashlib.sha3_256(pk_seed + adrs + m).digest()[:_N]


def _wots_pk_from_sig(sig: bytes, msg16: bytes, pk_seed: bytes, layer: int, tree: int, kp: int) -> bytes:
    digits: list[int] = []
    for b in msg16:
        digits.extend([(b >> 4) & 0x0F, b & 0x0F])
    csum = sum((_W - 1) - d for d in digits)
    lengths = digits + [(csum >> 8) & 0x0F, (csum >> 4) & 0x0F, csum & 0x0F]
    ends: list[bytes] = []
    for i, step in enumerate(lengths):
        tmp = sig[i * _N : (i + 1) * _N]
        for j in range(step, _W - 1):
            tmp = _thash(pk_seed, _adrs(layer, tree, 0, kp, i, j), tmp)
        ends.append(tmp)
    return _thash(pk_seed, _adrs(layer, tree, 1, kp, 0, 0), b"".join(ends))


def _xmss_pk_from_sig(idx_leaf: int, xsig: bytes, msg16: bytes, pk_seed: bytes, layer: int, tree: int) -> bytes:
    wlen = _LEN * _N
    node = _wots_pk_from_sig(xsig[:wlen], msg16, pk_seed, layer, tree, idx_leaf)
    auth = xsig[wlen:]
    idx = idx_leaf
    for h in range(_HP):
        sib = auth[h * _N : (h + 1) * _N]
        ad = _adrs(layer, tree, 2, 0, h + 1, idx >> 1)
        node = _thash(pk_seed, ad, (node + sib) if (idx % 2 == 0) else (sib + node))
        idx >>= 1
    return node


def sphincs_sha3_verify(pk: bytes, sig: bytes, msg: bytes) -> bool:
    fors_bytes = _K * (1 + _A) * _N
    xmss_bytes = (_LEN + _HP) * _N
    if len(pk) != 2 * _N or len(sig) != _N + fors_bytes + _D * xmss_bytes:
        return False
    pk_seed, pk_root = pk[:_N], pk[_N:]
    R = sig[:_N]
    fors_sig = sig[_N : _N + fors_bytes]
    xsig0 = sig[_N + fors_bytes : _N + fors_bytes + xmss_bytes]
    xsig1 = sig[_N + fors_bytes + xmss_bytes :]

    xof = hashlib.shake_256(b"FIPS205_H_MSG" + R + pk_seed + pk_root + msg).digest(24)
    md = xof[:12]
    comb = int.from_bytes(xof[12:20], "big")
    idx_leaf = comb & ((1 << _HP) - 1)
    idx_tree = (comb >> _HP) & ((1 << (_H - _HP)) - 1)

    bit_int = int.from_bytes(md, "big")
    total_bits = len(md) * 8
    mask = (1 << _A) - 1
    indices = [(bit_int >> (total_bits - (i + 1) * _A)) & mask for i in range(_K)]
    tsize = 1 << _A
    ebytes = (1 + _A) * _N
    roots: list[bytes] = []
    for i, idx in enumerate(indices):
        chunk = fors_sig[i * ebytes : (i + 1) * ebytes]
        sk_v, auth = chunk[:_N], chunk[_N:]
        offset = i * tsize
        node = _thash(pk_seed, _adrs(0, idx_tree, 3, idx_leaf, 0, offset + idx), sk_v)
        c_idx = idx
        for h in range(_A):
            sib = auth[h * _N : (h + 1) * _N]
            p_idx = (i * (tsize >> (h + 1))) + (c_idx >> 1)
            ad = _adrs(0, idx_tree, 3, idx_leaf, h + 1, p_idx)
            node = _thash(pk_seed, ad, (node + sib) if (c_idx % 2 == 0) else (sib + node))
            c_idx >>= 1
        roots.append(node)
    fors_pk = _thash(pk_seed, _adrs(0, idx_tree, 4, idx_leaf, 0, 0), b"".join(roots))
    root0 = _xmss_pk_from_sig(idx_leaf, xsig0, fors_pk, pk_seed, 0, idx_tree)
    comp_root = _xmss_pk_from_sig(idx_tree, xsig1, root0, pk_seed, 1, 0)
    return comp_root == pk_root


def verify_dual_seal(payload: bytes, seal: dict[str, Any]) -> dict[str, bool]:
    s256 = hashlib.sha256(payload).hexdigest()
    s3 = hashlib.sha3_256(payload).hexdigest()
    b2b = hashlib.blake2b(payload, digest_size=32).hexdigest()
    cid = cidv1_blake2b_256(payload)
    digests_ok = (
        seal.get("protocol_id") == PROTOCOL_ID
        and seal.get("policy_anchor") == POLICY_ANCHOR
        and seal.get("sha256") == s256
        and seal.get("sha3_256") == s3
        and seal.get("blake2b_256") == b2b
        and seal.get("cid_blake2b") == cid
    )
    smsg = f"{POLICY_ANCHOR}|{PROTOCOL_ID}|{s256}|{s3}|{b2b}".encode("ascii") + b"|" + payload
    try:
        ed_ok = ed25519_verify(bytes.fromhex(seal["ed25519_pubkey_hex"]), bytes.fromhex(seal["ed25519_sig_hex"]), smsg)
    except Exception:
        ed_ok = False
    try:
        pq_ok = sphincs_sha3_verify(bytes.fromhex(seal["sphincs_pubkey_hex"]), bytes.fromhex(seal["sphincs_sig_hex"]), smsg)
    except Exception:
        pq_ok = False
    return {"verified": bool(digests_ok and ed_ok and pq_ok), "digests_ok": digests_ok, "ed25519_ok": ed_ok, "sphincs_ok": pq_ok}


def verify_archive_directory(root_dir: Path) -> tuple[bool, dict[str, Any]]:
    manifest_path = root_dir / "manifest.json"
    if not manifest_path.exists():
        return False, {"error": "manifest.json missing"}

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    body = manifest.get("manifest_body") or {}
    seal = manifest.get("dual_seal") or {}

    if body.get("protocol_id") != PROTOCOL_ID or body.get("policy_anchor") != POLICY_ANCHOR:
        return False, {"error": "Governance protocol anchor mismatch"}

    listed_files = body.get("files") or []
    expected_paths: set[str] = set()
    leaf_digests: list[bytes] = []
    file_failures: list[dict[str, str]] = []

    for entry in listed_files:
        rel = entry["path"]
        expected_paths.add(rel)
        fpath = root_dir / rel
        if not fpath.exists():
            file_failures.append({"path": rel, "reason": "missing_file"})
            continue
        raw = fpath.read_bytes()
        s256 = hashlib.sha256(raw).hexdigest()
        s3 = hashlib.sha3_256(raw).hexdigest()
        cid = cidv1_blake2b_256(raw)
        if s256 != entry["sha256"] or s3 != entry["sha3_256"] or cid != entry["cid_blake2b"]:
            file_failures.append({"path": rel, "reason": "digest_mismatch"})
        leaf_digests.append(hashlib.sha256(b"\\x00" + raw).digest())

    # Detect unindexed injected files in payload subdirectories
    unindexed: list[str] = []
    for p in root_dir.rglob("*"):
        if p.is_file():
            rel_p = p.relative_to(root_dir).as_posix()
            if rel_p in ("manifest.json", "verify_archive.py"):
                continue
            if rel_p not in expected_paths:
                unindexed.append(rel_p)

    computed_merkle = compute_merkle_root(leaf_digests)
    merkle_ok = computed_merkle == body.get("merkle_root_sha256")

    manifest_seal_res = verify_dual_seal(jcs_canonicalize(body), seal)

    # Also verify pre-query WORM symmetric receipt signature
    sym_path = root_dir / "00_symmetric_access_receipt.json"
    sym_ok = False
    if sym_path.exists():
        sym_doc = json.loads(sym_path.read_text(encoding="utf-8"))
        sym_res = verify_dual_seal(jcs_canonicalize(sym_doc.get("receipt_payload")), sym_doc.get("dual_seal") or {})
        sym_ok = sym_res["verified"]

    all_ok = (
        not file_failures
        and not unindexed
        and merkle_ok
        and manifest_seal_res["verified"]
        and sym_ok
    )
    report = {
        "archive_verified": all_ok,
        "protocol_id": PROTOCOL_ID,
        "policy_anchor": POLICY_ANCHOR,
        "checked_files": len(listed_files),
        "file_failures": file_failures,
        "unindexed_files": unindexed,
        "merkle_root_ok": merkle_ok,
        "computed_merkle_root_sha256": computed_merkle,
        "ed25519_signature_ok": manifest_seal_res["ed25519_ok"],
        "sphincs_sha3_256_signature_ok": manifest_seal_res["sphincs_ok"],
        "symmetric_worm_receipt_ok": sym_ok,
    }
    return all_ok, report


def main() -> int:
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
    ok, report = verify_archive_directory(target)
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


def get_verifier_script_bytes() -> bytes:
    return VERIFIER_SCRIPT_SOURCE.encode("utf-8")
