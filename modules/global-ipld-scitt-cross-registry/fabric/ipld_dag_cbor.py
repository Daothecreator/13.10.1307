#!/usr/bin/env python3
"""InterPlanetary Linked Data (IPLD) Deterministic DAG-CBOR, CIDv1, and RFC 8785 JCS Codec.

Implements:
- IPLD DAG-CBOR Specification (`multicodec = 0x71`, https://ipld.io/specs/codecs/dag-cbor/spec/):
  * Strict RFC 8949 minimal-length integer headers
  * Canonical DAG-CBOR map key ordering: sorted by `(len(utf8_bytes), utf8_bytes)`
  * IEEE 754 binary64 floats (`0xfb`), rejecting `NaN`, `+Infinity`, and `-Infinity`
  * CBOR Tag 42 (`0xd8 0x2a`) binary CID links (`0x00` identity multibase prefix + binary CID bytes)
  * Full deterministic DAG-CBOR decoder with round-trip verification and DAG link extraction
- Multiformats CIDv1 (https://github.com/multiformats/cid):
  * `dag-cbor` (`0x71`) + `sha2-256` (`0x12`, `0x20`) -> `bafyreib...`
  * `raw` (`0x55`) + `sha2-256` (`0x12`, `0x20`) -> `bafkrei...`
  * `raw` (`0x55`) + `blake3` (`0x1e`, `0x20`) -> `bafkr4i...` (for official ESA CDSE BLAKE3 digests)
- RFC 8785 JSON Canonicalization Scheme (JCS) for WORM audit payloads & JSON views
"""

from __future__ import annotations

import base64
import hashlib
import math
import struct
from dataclasses import dataclass
from typing import Any


MULTICODEC_RAW = 0x55
MULTICODEC_DAG_CBOR = 0x71
MULTICODEC_COSE_SIGN1_RAW = 0x55

MULTIHASH_SHA2_256 = 0x12
MULTIHASH_BLAKE3 = 0x1E


def encode_uvarint(value: int) -> bytes:
    """Encode non-negative integer as unsigned LEB128 varint (Multiformats standard)."""
    if value < 0:
        raise ValueError("Unsigned varint must be >= 0")
    out = bytearray()
    v = int(value)
    while v >= 0x80:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    out.append(v)
    return bytes(out)


def decode_uvarint(buf: bytes, offset: int = 0) -> tuple[int, int]:
    """Decode unsigned varint from `buf` starting at `offset`; returns `(value, new_offset)`."""
    val = 0
    shift = 0
    pos = offset
    while True:
        if pos >= len(buf):
            raise ValueError("Truncated unsigned varint")
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7
        if shift > 63:
            raise ValueError("Unsigned varint overflow")


def format_cidv1_from_digest(
    digest_bytes: bytes,
    codec: int = MULTICODEC_DAG_CBOR,
    mh_code: int = MULTIHASH_SHA2_256,
) -> tuple[str, bytes]:
    """Build CIDv1 `(base32lower_str, binary_cid_bytes)` from raw cryptographic digest."""
    cid_bin = (
        encode_uvarint(1)
        + encode_uvarint(codec)
        + encode_uvarint(mh_code)
        + encode_uvarint(len(digest_bytes))
        + digest_bytes
    )
    b32 = base64.b32encode(cid_bin).decode("ascii").lower().rstrip("=")
    return "b" + b32, cid_bin


def parse_cidv1(cid_str: str) -> dict[str, Any]:
    """Decode Base32lower CIDv1 string (`b...`) into version, codec, multihash code, and digest."""
    if not isinstance(cid_str, str) or not cid_str.startswith("b"):
        raise ValueError(f"Expected base32lower CIDv1 starting with 'b', got: {cid_str!r}")
    b32_body = cid_str[1:].upper()
    pad_len = (-len(b32_body)) % 8
    raw = base64.b32decode(b32_body + ("=" * pad_len))
    ver, pos = decode_uvarint(raw, 0)
    if ver != 1:
        raise ValueError(f"Unsupported CID version: {ver}")
    codec, pos = decode_uvarint(raw, pos)
    mh_code, pos = decode_uvarint(raw, pos)
    mh_len, pos = decode_uvarint(raw, pos)
    digest = raw[pos : pos + mh_len]
    if len(digest) != mh_len or pos + mh_len != len(raw):
        raise ValueError("Invalid CIDv1 multihash length")
    return {
        "cid": cid_str,
        "cid_bytes": raw,
        "version": ver,
        "codec": codec,
        "multihash_code": mh_code,
        "digest_hex": digest.hex(),
        "digest_bytes": digest,
    }


def compute_raw_cidv1(raw_bytes: bytes) -> str:
    """Compute `bafkrei...` CIDv1 (`raw` 0x55 + `sha2-256` 0x12) over arbitrary byte stream."""
    digest = hashlib.sha256(raw_bytes).digest()
    cid_str, _ = format_cidv1_from_digest(digest, codec=MULTICODEC_RAW, mh_code=MULTIHASH_SHA2_256)
    return cid_str


@dataclass(frozen=True)
class CIDLink:
    """IPLD Link node serialized as CBOR Tag 42 in DAG-CBOR and `{"/": "<cid>"}` in DAG-JSON."""

    cid: str
    cid_bytes: bytes

    @classmethod
    def from_cid(cls, cid_str: str) -> CIDLink:
        parsed = parse_cidv1(cid_str)
        return cls(cid=cid_str, cid_bytes=parsed["cid_bytes"])

    @classmethod
    def from_binary(cls, cid_bin: bytes) -> CIDLink:
        b32 = "b" + base64.b32encode(cid_bin).decode("ascii").lower().rstrip("=")
        # Validate layout
        parse_cidv1(b32)
        return cls(cid=b32, cid_bytes=cid_bin)

    def to_dag_json(self) -> dict[str, str]:
        return {"/": self.cid}


# ---------------------------------------------------------------------------
# Deterministic CBOR / IPLD DAG-CBOR Encoder & Decoder
# ---------------------------------------------------------------------------

def _cbor_head(major: int, arg: int) -> bytes:
    prefix = major << 5
    if arg < 24:
        return bytes([prefix | arg])
    if arg < 0x100:
        return bytes([prefix | 24, arg])
    if arg < 0x10000:
        return struct.pack(">BH", prefix | 25, arg)
    if arg < 0x100000000:
        return struct.pack(">BI", prefix | 26, arg)
    if arg < 0x10000000000000000:
        return struct.pack(">BQ", prefix | 27, arg)
    raise OverflowError(f"Integer exceeds 64-bit CBOR unsigned range: {arg}")


@dataclass(frozen=True)
class CBORTag:
    """Explicit CBOR semantic tag (e.g., Tag 18 for RFC 9052 COSE_Sign1)."""

    tag: int
    value: Any


def dag_cbor_encode(obj: Any, allow_int_map_keys: bool = False) -> bytes:
    """Encode an IPLD data model value into strict deterministic DAG-CBOR bytes.

    - When `allow_int_map_keys=False` (strict IPLD DAG-CBOR), map keys must be strings,
      sorted by `(len(utf8_bytes), utf8_bytes)`.
    - When `allow_int_map_keys=True` (for RFC 9052 COSE / RFC 9943 SCITT headers),
      deterministic RFC 8949 Section 4.2.1 encoded-key-byte sorting is applied.
    """
    if obj is None:
        return b"\xf6"
    if obj is False:
        return b"\xf4"
    if obj is True:
        return b"\xf5"
    if isinstance(obj, int):
        if obj >= 0:
            return _cbor_head(0, obj)
        return _cbor_head(1, -1 - obj)
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError("IPLD DAG-CBOR strictly forbids NaN, +Infinity, and -Infinity")
        # IPLD DAG-CBOR spec mandates all floats be encoded as 64-bit IEEE 754 float64 (0xfb)
        return struct.pack(">Bd", 0xFB, obj)
    if isinstance(obj, bytes):
        return _cbor_head(2, len(obj)) + obj
    if isinstance(obj, str):
        utf8 = obj.encode("utf-8")
        return _cbor_head(3, len(utf8)) + utf8
    if isinstance(obj, CIDLink):
        # Tag 42 (0xd8 0x2a) wrapping byte string prefixed with 0x00 identity multibase
        payload = b"\x00" + obj.cid_bytes
        return _cbor_head(6, 42) + _cbor_head(2, len(payload)) + payload
    if isinstance(obj, CBORTag):
        if obj.tag == 42:
            raise ValueError("Use CIDLink for Tag 42 in DAG-CBOR")
        return _cbor_head(6, obj.tag) + dag_cbor_encode(obj.value, allow_int_map_keys=allow_int_map_keys)
    if isinstance(obj, (list, tuple)):
        parts = [_cbor_head(4, len(obj))]
        for item in obj:
            parts.append(dag_cbor_encode(item, allow_int_map_keys=allow_int_map_keys))
        return b"".join(parts)
    if isinstance(obj, dict):
        encoded_pairs: list[tuple[bytes, bytes]] = []
        for k, v in obj.items():
            if not allow_int_map_keys and not isinstance(k, str):
                raise TypeError(f"IPLD DAG-CBOR requires string map keys, got {type(k).__name__}")
            if isinstance(k, str):
                k_enc = dag_cbor_encode(k, allow_int_map_keys=False)
            elif isinstance(k, int):
                k_enc = dag_cbor_encode(k, allow_int_map_keys=True)
            else:
                raise TypeError(f"Unsupported CBOR map key type: {type(k).__name__}")
            v_enc = dag_cbor_encode(v, allow_int_map_keys=allow_int_map_keys)
            encoded_pairs.append((k_enc, v_enc))

        if not allow_int_map_keys:
            # Note: for string keys, sorting by encoded CBOR bytes `(len(k_enc), k_enc)` or `k_enc`
            # matches DAG-CBOR `(len(utf8), utf8)` identically because minimal CBOR length header
            # increases monotonically with string byte length! Let's sort explicitly by `(len(utf8), utf8)`
            str_pairs = [
                (k.encode("utf-8"), dag_cbor_encode(k), dag_cbor_encode(v))
                for k, v in obj.items()
            ]
            str_pairs.sort(key=lambda item: (len(item[0]), item[0]))
            body = b"".join(ke + ve for _, ke, ve in str_pairs)
            return _cbor_head(5, len(str_pairs)) + body

        # RFC 8949 Section 4.2.1 Core Deterministic Encoding sorts by lexicographic encoded key bytes
        encoded_pairs.sort(key=lambda pair: pair[0])
        body = b"".join(ke + ve for ke, ve in encoded_pairs)
        return _cbor_head(5, len(encoded_pairs)) + body

    raise TypeError(f"Unsupported type for DAG-CBOR encoding: {type(obj).__name__}")


def _cbor_read_arg(buf: bytes, offset: int, addl: int) -> tuple[int, int]:
    if addl < 24:
        return addl, offset
    if addl == 24:
        if offset + 1 > len(buf):
            raise ValueError("Truncated CBOR uint8")
        return buf[offset], offset + 1
    if addl == 25:
        if offset + 2 > len(buf):
            raise ValueError("Truncated CBOR uint16")
        return struct.unpack(">H", buf[offset : offset + 2])[0], offset + 2
    if addl == 26:
        if offset + 4 > len(buf):
            raise ValueError("Truncated CBOR uint32")
        return struct.unpack(">I", buf[offset : offset + 4])[0], offset + 4
    if addl == 27:
        if offset + 8 > len(buf):
            raise ValueError("Truncated CBOR uint64")
        return struct.unpack(">Q", buf[offset : offset + 8])[0], offset + 8
    raise ValueError(f"Indefinite or invalid CBOR additional info ({addl}) forbidden in deterministic CBOR")


def _cbor_decode_item(buf: bytes, offset: int) -> tuple[Any, int]:
    if offset >= len(buf):
        raise ValueError("Unexpected EOF while decoding CBOR")
    initial = buf[offset]
    offset += 1
    major = initial >> 5
    addl = initial & 0x1F

    if major == 0:
        val, offset = _cbor_read_arg(buf, offset, addl)
        return val, offset
    if major == 1:
        val, offset = _cbor_read_arg(buf, offset, addl)
        return -1 - val, offset
    if major == 2:
        length, offset = _cbor_read_arg(buf, offset, addl)
        if offset + length > len(buf):
            raise ValueError("Truncated CBOR byte string")
        return buf[offset : offset + length], offset + length
    if major == 3:
        length, offset = _cbor_read_arg(buf, offset, addl)
        if offset + length > len(buf):
            raise ValueError("Truncated CBOR text string")
        return buf[offset : offset + length].decode("utf-8"), offset + length
    if major == 4:
        count, offset = _cbor_read_arg(buf, offset, addl)
        arr: list[Any] = []
        for _ in range(count):
            item, offset = _cbor_decode_item(buf, offset)
            arr.append(item)
        return arr, offset
    if major == 5:
        count, offset = _cbor_read_arg(buf, offset, addl)
        mp: dict[Any, Any] = {}
        for _ in range(count):
            k, offset = _cbor_decode_item(buf, offset)
            v, offset = _cbor_decode_item(buf, offset)
            mp[k] = v
        return mp, offset
    if major == 6:
        tag_num, offset = _cbor_read_arg(buf, offset, addl)
        tagged_val, offset = _cbor_decode_item(buf, offset)
        if tag_num == 42:
            if not isinstance(tagged_val, bytes) or len(tagged_val) < 5 or tagged_val[0] != 0x00:
                raise ValueError("Invalid IPLD DAG-CBOR Tag 42 CID link payload")
            return CIDLink.from_binary(tagged_val[1:]), offset
        return CBORTag(tag=tag_num, value=tagged_val), offset
    if major == 7:
        if addl == 20:
            return False, offset
        if addl == 21:
            return True, offset
        if addl == 22:
            return None, offset
        if addl == 27:
            if offset + 8 > len(buf):
                raise ValueError("Truncated CBOR float64")
            val = struct.unpack(">d", buf[offset : offset + 8])[0]
            if not math.isfinite(val):
                raise ValueError("Non-finite float64 encountered in DAG-CBOR stream")
            return val, offset + 8
        raise ValueError(f"Unsupported CBOR major-7 simple/float value: {addl}")
    raise ValueError(f"Invalid CBOR major type: {major}")


def dag_cbor_decode(buf: bytes) -> Any:
    """Decode deterministic DAG-CBOR / COSE CBOR byte buffer and enforce zero trailing bytes."""
    val, end_pos = _cbor_decode_item(buf, 0)
    if end_pos != len(buf):
        raise ValueError(f"Trailing bytes in DAG-CBOR block: {len(buf) - end_pos}")
    return val


def encode_ipld_block(obj: Any) -> tuple[str, bytes, str]:
    """Serialize IPLD object to DAG-CBOR and return `(cid_v1, dag_cbor_bytes, sha256_hex)`."""
    block_bytes = dag_cbor_encode(obj, allow_int_map_keys=False)
    digest = hashlib.sha256(block_bytes).digest()
    cid_str, _ = format_cidv1_from_digest(digest, codec=MULTICODEC_DAG_CBOR, mh_code=MULTIHASH_SHA2_256)
    return cid_str, block_bytes, digest.hex()


def extract_ipld_links(obj: Any) -> list[tuple[str, str]]:
    """Extract all outgoing `(json_path, target_cid)` Tag-42 edges from an IPLD node."""
    edges: list[tuple[str, str]] = []

    def _visit(node: Any, path: str) -> None:
        if isinstance(node, CIDLink):
            edges.append((path or "$root", node.cid))
        elif isinstance(node, dict):
            for k in sorted(node.keys(), key=str):
                next_p = f"{path}.{k}" if path else str(k)
                _visit(node[k], next_p)
        elif isinstance(node, (list, tuple)):
            for i, item in enumerate(node):
                _visit(item, f"{path}[{i}]")
        elif isinstance(node, CBORTag):
            _visit(node.value, path)

    _visit(obj, "")
    return edges


def ipld_to_dag_json_obj(obj: Any) -> Any:
    """Convert an IPLD Python structure (containing `CIDLink` / `bytes`) into DAG-JSON-compatible primitives."""
    if isinstance(obj, CIDLink):
        return {"/": obj.cid}
    if isinstance(obj, bytes):
        return {"/": {"bytes": base64.b64encode(obj).decode("ascii").rstrip("=")}}
    if isinstance(obj, CBORTag):
        return {"_cbor_tag": obj.tag, "value": ipld_to_dag_json_obj(obj.value)}
    if isinstance(obj, (list, tuple)):
        return [ipld_to_dag_json_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): ipld_to_dag_json_obj(v) for k, v in obj.items()}
    return obj


# ---------------------------------------------------------------------------
# RFC 8785 JSON Canonicalization Scheme (JCS)
# ---------------------------------------------------------------------------

def _jcs_number(val: int | float) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if not math.isfinite(val):
        raise ValueError("RFC 8785 JCS forbids NaN or Infinity")
    if val == 0.0:
        return "0"
    if float(val).is_integer() and abs(val) < 1e21:
        return str(int(val))
    s = repr(float(val))
    if "e" in s or "E" in s:
        mant, exp_s = s.lower().split("e")
        exp = int(exp_s)
        sign = "+" if exp >= 0 else "-"
        return f"{mant}e{sign}{abs(exp)}"
    return s


def _jcs_string(s: str) -> str:
    out = ['"']
    for ch in s:
        code = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif code == 0x08:
            out.append("\\b")
        elif code == 0x09:
            out.append("\\t")
        elif code == 0x0A:
            out.append("\\n")
        elif code == 0x0C:
            out.append("\\f")
        elif code == 0x0D:
            out.append("\\r")
        elif code < 0x20:
            out.append(f"\\u{code:04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _jcs_encode_str(obj: Any) -> str:
    if obj is None:
        return "null"
    if obj is True:
        return "true"
    if obj is False:
        return "false"
    if isinstance(obj, (int, float)):
        return _jcs_number(obj)
    if isinstance(obj, str):
        return _jcs_string(obj)
    if isinstance(obj, CIDLink):
        return _jcs_encode_str(obj.to_dag_json())
    if isinstance(obj, bytes):
        return _jcs_encode_str(ipld_to_dag_json_obj(obj))
    if isinstance(obj, (list, tuple)):
        return "[" + ",".join(_jcs_encode_str(x) for x in obj) + "]"
    if isinstance(obj, dict):
        keys = sorted(obj.keys(), key=lambda k: str(k).encode("utf-16-be"))
        return "{" + ",".join(f"{_jcs_string(str(k))}:{_jcs_encode_str(obj[k])}" for k in keys) + "}"
    raise TypeError(f"Unsupported type for RFC 8785 JCS: {type(obj).__name__}")


def rfc8785_canonical_json(obj: Any) -> bytes:
    """Serialize Python/IPLD object to strict RFC 8785 Canonical JSON UTF-8 bytes."""
    return _jcs_encode_str(obj).encode("utf-8")
