#!/usr/bin/env python3
"""Base 100% Real Protocol Connector (`Zero Simulation · Zero Mock Invariant`).

Executes genuine HTTP/HTTPS network requests using `http.client` + `ssl` to capture:
- Exact HTTP status code & response headers
- TLS protocol version, negotiated cipher suite, and Peer X.509 Certificate DER SHA-256
- Nanosecond UTC request/response timestamps & round-trip latency
- Verbatim raw response bytes (`raw_bytes`) hashed with SHA-256, SHA3-256, and BLAKE2b-256 CIDv1
- Honest terminal status:
  - `OK_DATA`: Upstream returned HTTP 2xx and >= 1 concrete domain record
  - `OK_EMPTY`: Upstream returned HTTP 2xx with 0 matching domain records in cylinder/query
  - `AUTH_REQUIRED`: Upstream requires an API key/token not configured in environment (or HTTP 401/403)
  - `UPSTREAM_ERROR`: Network timeout, DNS error, HTTP 429 rate-limit, or HTTP 5xx

NEVER synthesizes, mocks, or substitutes placeholder domain records under any condition.
"""

from __future__ import annotations

import gzip
import hashlib
import http.client
import json
import ssl
import time
import urllib.parse
import zlib
from dataclasses import dataclass, field
from typing import Any

from core.crypto.bica_seal import cidv1_blake2b_256, sha256_hex, sha3_256_hex

STATUS_OK_DATA = "OK_DATA"
STATUS_OK_EMPTY = "OK_EMPTY"
STATUS_AUTH_REQUIRED = "AUTH_REQUIRED"
STATUS_UPSTREAM_ERROR = "UPSTREAM_ERROR"


@dataclass
class RawCaptureRecord:
    connector_id: str
    source_name: str
    source_layer: str
    request_url: str
    request_method: str
    status: str
    http_status: int
    request_utc_ns: int
    response_utc_ns: int
    latency_ms: float
    tls_version: str | None
    tls_cipher: str | None
    tls_peer_cert_sha256: str | None
    response_headers: dict[str, str]
    raw_bytes: bytes
    raw_sha256: str
    raw_sha3_256: str
    raw_cid_blake2b: str
    parsed_count: int = 0
    error_detail: str | None = None
    normalized_records: list[dict[str, Any]] = field(default_factory=list)

    def metadata_dict(self) -> dict[str, Any]:
        return {
            "connector_id": self.connector_id,
            "source_name": self.source_name,
            "source_layer": self.source_layer,
            "request_url": self.request_url,
            "request_method": self.request_method,
            "status": self.status,
            "http_status": self.http_status,
            "request_utc_ns": self.request_utc_ns,
            "response_utc_ns": self.response_utc_ns,
            "latency_ms": round(self.latency_ms, 3),
            "tls_version": self.tls_version,
            "tls_cipher": self.tls_cipher,
            "tls_peer_cert_sha256": self.tls_peer_cert_sha256,
            "response_headers": self.response_headers,
            "raw_size_bytes": len(self.raw_bytes),
            "raw_sha256": self.raw_sha256,
            "raw_sha3_256": self.raw_sha3_256,
            "raw_cid_blake2b": self.raw_cid_blake2b,
            "parsed_count": self.parsed_count,
            "error_detail": self.error_detail,
        }


class BaseRealConnector:
    """Base HTTP/TLS forensic connector with X.509 peer certificate pinning capture."""

    DEFAULT_UA = "ZeroAzimuthForensicEngine/3.2 (raresoundbox@gmail.com; FLA-POL-2026-ZA01)"

    @classmethod
    def auth_required_record(
        cls,
        connector_id: str,
        source_name: str,
        source_layer: str,
        endpoint_template: str,
        env_var_name: str,
    ) -> RawCaptureRecord:
        now_ns = time.time_ns()
        note = json.dumps(
            {
                "status": STATUS_AUTH_REQUIRED,
                "connector_id": connector_id,
                "endpoint": endpoint_template,
                "missing_env_credential": env_var_name,
                "zero_mock_invariant": "No synthetic records generated; configure token to query upstream.",
            },
            sort_keys=True,
        ).encode("utf-8")
        return RawCaptureRecord(
            connector_id=connector_id,
            source_name=source_name,
            source_layer=source_layer,
            request_url=endpoint_template,
            request_method="SKIPPED_NO_TOKEN",
            status=STATUS_AUTH_REQUIRED,
            http_status=0,
            request_utc_ns=now_ns,
            response_utc_ns=now_ns,
            latency_ms=0.0,
            tls_version=None,
            tls_cipher=None,
            tls_peer_cert_sha256=None,
            response_headers={},
            raw_bytes=note,
            raw_sha256=sha256_hex(note),
            raw_sha3_256=sha3_256_hex(note),
            raw_cid_blake2b=cidv1_blake2b_256(note),
            parsed_count=0,
            error_detail=f"Optional credential {env_var_name} not set in environment",
        )

    @classmethod
    def http_fetch(
        cls,
        connector_id: str,
        source_name: str,
        source_layer: str,
        url: str,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        timeout_sec: float = 5.5,
        max_redirects: int = 3,
    ) -> RawCaptureRecord:
        req_headers = {
            "User-Agent": cls.DEFAULT_UA,
            "Accept": "application/json, text/plain, */*",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "close",
        }
        if headers:
            req_headers.update(headers)

        current_url = url
        t_start_ns = time.time_ns()
        m_start_ns = time.monotonic_ns()
        tls_ver: str | None = None
        tls_ciph: str | None = None
        cert_sha256: str | None = None

        try:
            for _ in range(max_redirects + 1):
                parsed = urllib.parse.urlsplit(current_url)
                scheme = parsed.scheme.lower()
                host = parsed.hostname
                if not host:
                    raise ValueError(f"Missing hostname in URL: {current_url}")
                port = parsed.port or (443 if scheme == "https" else 80)
                path = parsed.path or "/"
                if parsed.query:
                    path = f"{path}?{parsed.query}"

                req_headers_iter = dict(req_headers)
                req_headers_iter["Host"] = host

                if scheme == "https":
                    ctx = ssl.create_default_context()
                    conn: http.client.HTTPConnection = http.client.HTTPSConnection(
                        host, port=port, timeout=timeout_sec, context=ctx
                    )
                else:
                    conn = http.client.HTTPConnection(host, port=port, timeout=timeout_sec)

                try:
                    conn.connect()
                    if scheme == "https" and getattr(conn, "sock", None) is not None:
                        ssock = conn.sock
                        tls_ver = ssock.version()
                        c_info = ssock.cipher()
                        tls_ciph = c_info[0] if c_info else None
                        der_cert = ssock.getpeercert(binary_form=True)
                        if der_cert:
                            cert_sha256 = hashlib.sha256(der_cert).hexdigest()

                    conn.request(method.upper(), path, body=body, headers=req_headers_iter)
                    resp = conn.getresponse()
                    status_code = int(resp.status)
                    resp_headers = {k.lower(): v for k, v in resp.getheaders()}
                    raw_payload = resp.read(8 * 1024 * 1024)  # Cap single response capture at 8 MiB
                finally:
                    conn.close()

                if status_code in (301, 302, 303, 307, 308) and "location" in resp_headers:
                    loc = resp_headers["location"]
                    current_url = urllib.parse.urljoin(current_url, loc)
                    if status_code == 303:
                        method = "GET"
                        body = None
                    continue

                t_end_ns = time.time_ns()
                m_end_ns = time.monotonic_ns()
                encoding = resp_headers.get("content-encoding", "").lower()
                decoded_bytes = raw_payload
                if encoding == "gzip" and raw_payload:
                    try:
                        decoded_bytes = gzip.decompress(raw_payload)
                    except Exception:
                        decoded_bytes = raw_payload
                elif encoding == "deflate" and raw_payload:
                    try:
                        decoded_bytes = zlib.decompress(raw_payload)
                    except Exception:
                        decoded_bytes = raw_payload

                if status_code in (401, 403):
                    term_status = STATUS_AUTH_REQUIRED
                    err = f"HTTP {status_code} authentication/authorization required"
                elif 200 <= status_code < 300:
                    term_status = STATUS_OK_EMPTY
                    err = None
                else:
                    term_status = STATUS_UPSTREAM_ERROR
                    err = f"HTTP {status_code}"

                return RawCaptureRecord(
                    connector_id=connector_id,
                    source_name=source_name,
                    source_layer=source_layer,
                    request_url=current_url,
                    request_method=method.upper(),
                    status=term_status,
                    http_status=status_code,
                    request_utc_ns=t_start_ns,
                    response_utc_ns=t_end_ns,
                    latency_ms=max(0.0, (m_end_ns - m_start_ns) / 1e6),
                    tls_version=tls_ver,
                    tls_cipher=tls_ciph,
                    tls_peer_cert_sha256=cert_sha256,
                    response_headers=resp_headers,
                    raw_bytes=decoded_bytes,
                    raw_sha256=sha256_hex(decoded_bytes),
                    raw_sha3_256=sha3_256_hex(decoded_bytes),
                    raw_cid_blake2b=cidv1_blake2b_256(decoded_bytes),
                    parsed_count=0,
                    error_detail=err,
                )

            raise RuntimeError("Exceeded maximum HTTP redirects")
        except Exception as exc:
            t_end_ns = time.time_ns()
            m_end_ns = time.monotonic_ns()
            err_bytes = json.dumps(
                {"upstream_exception": type(exc).__name__, "detail": str(exc), "url": current_url},
                sort_keys=True,
            ).encode("utf-8")
            return RawCaptureRecord(
                connector_id=connector_id,
                source_name=source_name,
                source_layer=source_layer,
                request_url=current_url,
                request_method=method.upper(),
                status=STATUS_UPSTREAM_ERROR,
                http_status=0,
                request_utc_ns=t_start_ns,
                response_utc_ns=t_end_ns,
                latency_ms=max(0.0, (m_end_ns - m_start_ns) / 1e6),
                tls_version=tls_ver,
                tls_cipher=tls_ciph,
                tls_peer_cert_sha256=cert_sha256,
                response_headers={},
                raw_bytes=err_bytes,
                raw_sha256=sha256_hex(err_bytes),
                raw_sha3_256=sha3_256_hex(err_bytes),
                raw_cid_blake2b=cidv1_blake2b_256(err_bytes),
                parsed_count=0,
                error_detail=f"{type(exc).__name__}: {exc}",
            )
