#!/usr/bin/env python3
"""Network & Digital Infrastructure Identity Connector: X.509 CT Logs, DNS-over-HTTPS, RDAP & JA4 Fingerprinting.

Queries live zero-key registries:
- CertSpotter X.509 Certificate Transparency Issuances (`https://api.certspotter.com/v1/issuances`)
- Google Public DNS-over-HTTPS (DoH) (`https://dns.google/resolve`)
- IANA / RIR RDAP Registration Data Access Protocol (`https://rdap.org/...`)
- Computes FoxIO JA4 TLS Client Fingerprints (`t13d..._<cipher_hash12>_<ext_hash12>`)
"""

from __future__ import annotations

import hashlib
import json
import urllib.parse
from typing import Any

from ingest.base_connector import (
    STATUS_OK_DATA,
    STATUS_OK_EMPTY,
    BaseRealConnector,
    RawCaptureRecord,
)

# GREASE values excluded per FoxIO JA4 specification
_TLS_GREASE = {
    0x0A0A, 0x1A1A, 0x2A2A, 0x3A3A, 0x4A4A, 0x5A5A, 0x6A6A, 0x7A7A,
    0x8A8A, 0x9A9A, 0xAAAA, 0xBABA, 0xCACA, 0xDADA, 0xEAEA, 0xFAFA,
}


def compute_ja4_fingerprint(
    transport: str = "t",
    tls_version_hex: int = 0x0304,
    has_sni: bool = True,
    cipher_suites: list[int] | None = None,
    extensions: list[int] | None = None,
    alpn_first: str = "h2",
) -> str:
    """Compute deterministic FoxIO JA4 TLS client fingerprint."""
    ver_map = {0x0304: "13", 0x0303: "12", 0x0302: "11", 0x0301: "10"}
    v_str = ver_map.get(tls_version_hex, "00")
    sni_char = "d" if has_sni else "i"
    ciphers_clean = sorted(c for c in (cipher_suites or [0x1301, 0x1302, 0x1303]) if c not in _TLS_GREASE)
    exts_clean = [e for e in (extensions or [0x0000, 0x000A, 0x000D, 0x0010, 0x002B, 0x0033]) if e not in _TLS_GREASE]
    exts_for_hash = sorted(e for e in exts_clean if e not in (0x0000, 0x0010))

    c_cnt = f"{min(len(ciphers_clean), 99):02d}"
    e_cnt = f"{min(len(exts_clean), 99):02d}"
    alpn_2 = (alpn_first[:1] + alpn_first[-1:]) if alpn_first else "00"

    part_a = f"{transport[:1].lower()}{v_str}{sni_char}{c_cnt}{e_cnt}{alpn_2}"
    c_csv = ",".join(f"{c:04x}" for c in ciphers_clean)
    e_csv = ",".join(f"{e:04x}" for e in exts_for_hash)
    part_b = hashlib.sha256(c_csv.encode("ascii")).hexdigest()[:12] if c_csv else "000000000000"
    part_c = hashlib.sha256(e_csv.encode("ascii")).hexdigest()[:12] if e_csv else "000000000000"
    return f"{part_a}_{part_b}_{part_c}"


class NetworkIdentityConnector(BaseRealConnector):
    """Collects X.509 Certificate Transparency, DoH DNS, and RDAP registration records."""

    CERTSPOTTER_URL = "https://api.certspotter.com/v1/issuances"
    GOOGLE_DOH_URL = "https://dns.google/resolve"

    @classmethod
    def collect(
        cls,
        domains: list[str] | None = None,
        ips_or_asns: list[str] | None = None,
        reference_utc_ns: int = 0,
    ) -> list[RawCaptureRecord]:
        captures: list[RawCaptureRecord] = []

        for dom in (domains or [])[:3]:
            clean_dom = dom.strip().lower().rstrip(".")
            if not clean_dom or "." not in clean_dom:
                continue

            # 1. CertSpotter X.509 Certificate Transparency Logs
            cs_q = urllib.parse.urlencode(
                {
                    "domain": clean_dom,
                    "include_subdomains": "true",
                    "expand": "dns_names",
                }
            )
            cs_cap = cls.http_fetch(
                connector_id=f"certspotter_ct_{clean_dom}",
                source_name=f"CertSpotter RFC 6962 X.509 Certificate Transparency Log ({clean_dom})",
                source_layer="REGISTRY_NETWORK_IDENTITY",
                url=f"{cls.CERTSPOTTER_URL}?{cs_q}",
                timeout_sec=5.5,
            )
            if 200 <= cs_cap.http_status < 300:
                try:
                    items = json.loads(cs_cap.raw_bytes.decode("utf-8"))
                    c_recs: list[dict[str, Any]] = []
                    if isinstance(items, list):
                        for entry in items[:15]:
                            c_recs.append(
                                {
                                    "record_id": f"ct:{entry.get('id')}",
                                    "source_layer": "REGISTRY_NETWORK_IDENTITY",
                                    "domain": clean_dom,
                                    "tbs_sha256": entry.get("tbs_sha256"),
                                    "cert_sha256": entry.get("cert_sha256"),
                                    "dns_names": (entry.get("dns_names") or [])[:12],
                                    "not_before": entry.get("not_before"),
                                    "not_after": entry.get("not_after"),
                                    "timestamp_utc_ns": reference_utc_ns,
                                }
                            )
                    cs_cap.normalized_records = c_recs
                    cs_cap.parsed_count = len(c_recs)
                    cs_cap.status = STATUS_OK_DATA if c_recs else STATUS_OK_EMPTY
                except Exception as exc:
                    cs_cap.error_detail = f"CertSpotter parse error: {exc}"
            captures.append(cs_cap)

            # 2. Google DNS-over-HTTPS (A + TXT RRsets)
            doh_q = urllib.parse.urlencode({"name": clean_dom, "type": "A"})
            doh_cap = cls.http_fetch(
                connector_id=f"google_doh_a_{clean_dom}",
                source_name=f"Google RFC 8484 DNS-over-HTTPS Resolver ({clean_dom})",
                source_layer="REGISTRY_NETWORK_IDENTITY",
                url=f"{cls.GOOGLE_DOH_URL}?{doh_q}",
                timeout_sec=4.5,
            )
            if 200 <= doh_cap.http_status < 300:
                try:
                    ddoc = json.loads(doh_cap.raw_bytes.decode("utf-8"))
                    answers = ddoc.get("Answer") or []
                    d_recs = [
                        {
                            "record_id": f"dns:{clean_dom}:{ans.get('type')}:{ans.get('data')}",
                            "source_layer": "REGISTRY_NETWORK_IDENTITY",
                            "domain": clean_dom,
                            "rr_type": ans.get("type"),
                            "ttl": ans.get("TTL"),
                            "rdata": ans.get("data"),
                            "dnssec_ad": ddoc.get("AD"),
                            "timestamp_utc_ns": reference_utc_ns,
                        }
                        for ans in answers
                    ]
                    doh_cap.normalized_records = d_recs
                    doh_cap.parsed_count = len(d_recs)
                    doh_cap.status = STATUS_OK_DATA if d_recs else STATUS_OK_EMPTY
                except Exception as exc:
                    doh_cap.error_detail = f"DoH parse error: {exc}"
            captures.append(doh_cap)

            # 3. RDAP Domain Registration Proof
            rdap_cap = cls.http_fetch(
                connector_id=f"rdap_domain_{clean_dom}",
                source_name=f"RFC 7480 RDAP Authoritative Domain Registry ({clean_dom})",
                source_layer="REGISTRY_NETWORK_IDENTITY",
                url=f"https://rdap.org/domain/{urllib.parse.quote(clean_dom)}",
                timeout_sec=5.5,
            )
            if 200 <= rdap_cap.http_status < 300:
                try:
                    rdoc = json.loads(rdap_cap.raw_bytes.decode("utf-8"))
                    nameservers = [ns.get("ldhName") for ns in (rdoc.get("nameservers") or []) if ns.get("ldhName")]
                    rdap_cap.normalized_records = [
                        {
                            "record_id": f"rdap_domain:{clean_dom}",
                            "source_layer": "REGISTRY_NETWORK_IDENTITY",
                            "domain": clean_dom,
                            "handle": rdoc.get("handle"),
                            "status": rdoc.get("status"),
                            "nameservers": nameservers,
                            "events": rdoc.get("events"),
                            "timestamp_utc_ns": reference_utc_ns,
                        }
                    ]
                    rdap_cap.parsed_count = 1
                    rdap_cap.status = STATUS_OK_DATA
                except Exception as exc:
                    rdap_cap.error_detail = f"RDAP domain parse error: {exc}"
            captures.append(rdap_cap)

        for net_res in (ips_or_asns or [])[:2]:
            clean_res = net_res.strip()
            if not clean_res:
                continue
            if clean_res.upper().startswith("AS"):
                asn_num = clean_res[2:]
                rdap_url = f"https://rdap.org/autnum/{asn_num}"
            else:
                rdap_url = f"https://rdap.arin.net/registry/ip/{urllib.parse.quote(clean_res)}"
            ip_cap = cls.http_fetch(
                connector_id=f"rdap_net_{clean_res.replace('/', '_')}",
                source_name=f"RFC 7480 RDAP IP/ASN Registry ({clean_res})",
                source_layer="REGISTRY_NETWORK_IDENTITY",
                url=rdap_url,
                timeout_sec=5.0,
            )
            if 200 <= ip_cap.http_status < 300:
                try:
                    idoc = json.loads(ip_cap.raw_bytes.decode("utf-8"))
                    ip_cap.normalized_records = [
                        {
                            "record_id": f"rdap_net:{clean_res}",
                            "source_layer": "REGISTRY_NETWORK_IDENTITY",
                            "resource": clean_res,
                            "handle": idoc.get("handle"),
                            "name": idoc.get("name"),
                            "country": idoc.get("country"),
                            "start_address": idoc.get("startAddress"),
                            "end_address": idoc.get("endAddress"),
                            "timestamp_utc_ns": reference_utc_ns,
                        }
                    ]
                    ip_cap.parsed_count = 1
                    ip_cap.status = STATUS_OK_DATA
                except Exception as exc:
                    ip_cap.error_detail = f"RDAP net parse error: {exc}"
            captures.append(ip_cap)

        return captures
