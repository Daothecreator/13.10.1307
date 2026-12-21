#!/usr/bin/env python3
"""Deterministic HTTP/Gzip Stream Fetcher with Cryptographic Raw-Capture Receipts.

Implements:
- Zero-dependency `urllib.request` client supporting transparent `gzip` decompression
- Jittered exponential backoff exclusively on transient HTTP 429 / 502 / 503 / 504 or socket timeout
- Byte-accurate SHA-256 and Multiformats `raw` CIDv1 (`bafkrei...`) capture receipts for every network read
"""

from __future__ import annotations

import gzip
import hashlib
import json
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any

from fabric.ipld_dag_cbor import compute_raw_cidv1
from fabric.telemetry_sls import utc_now_iso


USER_AGENT = "ZeroAzimuth-IPLD-SCITT-Indexer/1.0 (+urn:orcon:originator:zero-azimuth-davyd-kochuhur)"


@dataclass(frozen=True)
class RawHttpReceipt:
    """Immutable cryptographic receipt of a live external HTTP capture."""

    stream_id: str
    url: str
    method: str
    http_status: int
    fetched_at_utc: str
    latency_ms: float
    byte_length: int
    raw_sha256_hex: str
    raw_cidv1: str
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def fetch_bytes_with_receipt(
    stream_id: str,
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout_sec: float = 15.0,
    max_retries: int = 2,
) -> tuple[bytes, RawHttpReceipt]:
    """Execute HTTP request, decompress gzip transparently, and return `(payload_bytes, RawHttpReceipt)`."""
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept-Encoding": "gzip",
    }
    if headers:
        req_headers.update(headers)

    attempt = 0
    last_err: str | None = None
    last_status = 0

    while attempt <= max_retries:
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(url=url, data=body, headers=req_headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                status = int(resp.status)
                raw = resp.read()
                encoding = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in encoding or (len(raw) >= 2 and raw[:2] == b"\x1f\x8b"):
                    raw = gzip.decompress(raw)
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                sha_hex = hashlib.sha256(raw).hexdigest()
                cid = compute_raw_cidv1(raw)
                return raw, RawHttpReceipt(
                    stream_id=stream_id,
                    url=url,
                    method=method,
                    http_status=status,
                    fetched_at_utc=utc_now_iso(),
                    latency_ms=elapsed_ms,
                    byte_length=len(raw),
                    raw_sha256_hex=sha_hex,
                    raw_cidv1=cid,
                    error=None,
                )
        except urllib.error.HTTPError as exc:
            last_status = int(exc.code)
            last_err = f"HTTP {exc.code}: {exc.reason}"
            if exc.code not in {429, 502, 503, 504} or attempt == max_retries:
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                empty_sha = hashlib.sha256(b"").hexdigest()
                return b"", RawHttpReceipt(
                    stream_id=stream_id,
                    url=url,
                    method=method,
                    http_status=last_status,
                    fetched_at_utc=utc_now_iso(),
                    latency_ms=elapsed_ms,
                    byte_length=0,
                    raw_sha256_hex=empty_sha,
                    raw_cidv1=compute_raw_cidv1(b""),
                    error=last_err,
                )
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            if attempt == max_retries:
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                empty_sha = hashlib.sha256(b"").hexdigest()
                return b"", RawHttpReceipt(
                    stream_id=stream_id,
                    url=url,
                    method=method,
                    http_status=last_status,
                    fetched_at_utc=utc_now_iso(),
                    latency_ms=elapsed_ms,
                    byte_length=0,
                    raw_sha256_hex=empty_sha,
                    raw_cidv1=compute_raw_cidv1(b""),
                    error=last_err,
                )

        backoff = (0.4 * (2 ** attempt)) + random.uniform(0.05, 0.2)
        time.sleep(backoff)
        attempt += 1

    raise RuntimeError("Unreachable retry loop exit")


def fetch_json_with_receipt(
    stream_id: str,
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout_sec: float = 15.0,
) -> tuple[Any, RawHttpReceipt]:
    """Fetch JSON endpoint and return `(parsed_json_or_None, RawHttpReceipt)`."""
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    body_bytes = None
    if json_body is not None:
        hdrs["Content-Type"] = "application/json"
        body_bytes = json.dumps(json_body, separators=(",", ":")).encode("utf-8")

    raw, receipt = fetch_bytes_with_receipt(
        stream_id=stream_id,
        url=url,
        method=method,
        headers=hdrs,
        body=body_bytes,
        timeout_sec=timeout_sec,
    )
    if receipt.error or not raw:
        return None, receipt
    return json.loads(raw.decode("utf-8")), receipt
