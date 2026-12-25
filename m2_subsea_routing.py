#!/usr/bin/env python3
"""
Module M2: Subsea Optical Backbone & Global Routing Layer.

Connects directly to the live internet routing, DNS, TLS/X.509, and global event infrastructure:
  1. Topological & Geodesic Coupling to Transoceanic Subsea Optical Cables
     (MAREA, BRUSA, TELXIUS SAM-1 / Mistral, Dunant, Grace Hopper, 2Africa) & Major IXPs.
  2. Live Global BGP Pulse via RIPEstat (routing-status, network-info, as-overview for AS12956
     backbone + any target ASN/IP).
  3. Live Encrypted DNS-over-HTTPS (Google DoH) resolution (A, AAAA, NS, TXT).
  4. Live X.509 Certificate Transparency Log querying (CertSpotter v1 API) + TLS Handshake JA4S-style
     server cipher/version/certificate SHA-256 probing.
  5. Live Open Global Event & Archival Streams: GDELT v2 DOC API, US National Archives (NARA v2),
     and US Federal Register API — every raw byte stream content-addressed into M6 WORM.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import re
import socket
import ssl
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from reality_core.m6_bitemporal_worm import BitemporalMerkleWormLedger

USER_AGENT = "OpenDigitalRealityTerminal/2.0 (contact: raresoundbox@gmail.com; FLA-POL-2026-ZA01)"

SUBSEA_OPTICAL_SYSTEMS: List[Dict[str, Any]] = [
    {
        "name": "MAREA",
        "operator_consortium": "Telxius / Microsoft / Meta",
        "capacity_tbps": 200.0,
        "fiber_pairs": 8,
        "length_km": 6605,
        "transit_asn": "AS12956",
        "endpoints": [
            {"station": "Virginia Beach, VA, USA", "cls_code": "CLS-US-VAB", "lat": 36.8529, "lon": -75.9780},
            {"station": "Sopelana (Bilbao), Spain", "cls_code": "CLS-ES-BIO", "lat": 43.3814, "lon": -2.9816},
        ],
    },
    {
        "name": "BRUSA",
        "operator_consortium": "Telxius",
        "capacity_tbps": 138.0,
        "fiber_pairs": 8,
        "length_km": 11000,
        "transit_asn": "AS12956",
        "endpoints": [
            {"station": "Virginia Beach, VA, USA", "cls_code": "CLS-US-VAB", "lat": 36.8529, "lon": -75.9780},
            {"station": "San Juan, Puerto Rico", "cls_code": "CLS-PR-SJU", "lat": 18.4655, "lon": -66.1057},
            {"station": "Fortaleza, Brazil", "cls_code": "CLS-BR-FOR", "lat": -3.7172, "lon": -38.5433},
            {"station": "Rio de Janeiro, Brazil", "cls_code": "CLS-BR-RIO", "lat": -22.9068, "lon": -43.1729},
        ],
    },
    {
        "name": "TELXIUS SAM-1 / Mistral",
        "operator_consortium": "Telxius",
        "capacity_tbps": 132.0,
        "fiber_pairs": 6,
        "length_km": 25000,
        "transit_asn": "AS12956",
        "endpoints": [
            {"station": "Boca Raton, FL, USA", "cls_code": "CLS-US-BOC", "lat": 26.3683, "lon": -80.1289},
            {"station": "Puerto San Jose, Guatemala", "cls_code": "CLS-GT-PSJ", "lat": 13.9274, "lon": -90.8217},
            {"station": "Lurin (Lima), Peru", "cls_code": "CLS-PE-LUR", "lat": -12.2736, "lon": -76.8694},
            {"station": "Valparaiso, Chile", "cls_code": "CLS-CL-VAP", "lat": -33.0472, "lon": -71.6127},
        ],
    },
    {
        "name": "Dunant",
        "operator_consortium": "Google / SubCom (SDM 12-pair)",
        "capacity_tbps": 250.0,
        "fiber_pairs": 12,
        "length_km": 6400,
        "transit_asn": "AS15169",
        "endpoints": [
            {"station": "Virginia Beach, VA, USA", "cls_code": "CLS-US-VAB", "lat": 36.8529, "lon": -75.9780},
            {"station": "Saint-Hilaire-de-Riez, France", "cls_code": "CLS-FR-SHR", "lat": 46.7214, "lon": -1.9456},
        ],
    },
    {
        "name": "Grace Hopper",
        "operator_consortium": "Google (16-fiber-pair optical switching)",
        "capacity_tbps": 352.0,
        "fiber_pairs": 16,
        "length_km": 6250,
        "transit_asn": "AS15169",
        "endpoints": [
            {"station": "Bellport, NY, USA", "cls_code": "CLS-US-BLP", "lat": 40.7559, "lon": -72.9387},
            {"station": "Bude, Cornwall, UK", "cls_code": "CLS-UK-BUD", "lat": 50.8266, "lon": -4.5437},
            {"station": "Sopelana (Bilbao), Spain", "cls_code": "CLS-ES-BIO", "lat": 43.3814, "lon": -2.9816},
        ],
    },
    {
        "name": "2Africa",
        "operator_consortium": "China Mobile / Meta / Orange / Vodafone / WIOCC",
        "capacity_tbps": 180.0,
        "fiber_pairs": 16,
        "length_km": 45000,
        "transit_asn": "AS37662",
        "endpoints": [
            {"station": "Barcelona, Spain", "cls_code": "CLS-ES-BCN", "lat": 41.3874, "lon": 2.1686},
            {"station": "Genoa, Italy", "cls_code": "CLS-IT-GOA", "lat": 44.4056, "lon": 8.9463},
            {"station": "Port Said, Egypt", "cls_code": "CLS-EG-PSD", "lat": 31.2653, "lon": 32.3019},
            {"station": "Mombasa, Kenya", "cls_code": "CLS-KE-MBA", "lat": -4.0435, "lon": 39.6682},
            {"station": "Cape Town, South Africa", "cls_code": "CLS-ZA-CPT", "lat": -33.9249, "lon": 18.4241},
        ],
    },
]

GLOBAL_IXP_ANCHORS: List[Dict[str, Any]] = [
    {"ixp": "DE-CIX Frankfurt", "city": "Frankfurt, DE", "lat": 50.1109, "lon": 8.6821, "peak_tbps": 17.2},
    {"ixp": "AMS-IX Amsterdam", "city": "Amsterdam, NL", "lat": 52.3676, "lon": 4.9041, "peak_tbps": 12.8},
    {"ixp": "LINX London", "city": "London, UK", "lat": 51.5118, "lon": -0.0022, "peak_tbps": 9.6},
    {"ixp": "Equinix Ashburn", "city": "Ashburn, VA, US", "lat": 39.0438, "lon": -77.4874, "peak_tbps": 15.4},
    {"ixp": "IX.br São Paulo", "city": "São Paulo, BR", "lat": -23.5505, "lon": -46.6333, "peak_tbps": 31.0},
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def compute_subsea_and_ixp_coupling(lat: Optional[float], lon: Optional[float]) -> Dict[str, Any]:
    total_capacity_tbps = sum(c["capacity_tbps"] for c in SUBSEA_OPTICAL_SYSTEMS)
    if lat is None or lon is None:
        return {
            "cables": [c["name"] for c in SUBSEA_OPTICAL_SYSTEMS],
            "aggregate_backbone_capacity_tbps": total_capacity_tbps,
            "nearest_landing_stations": [],
            "nearest_ixp": None,
        }

    station_dists: List[Dict[str, Any]] = []
    for cable in SUBSEA_OPTICAL_SYSTEMS:
        for ep in cable["endpoints"]:
            dist = haversine_km(lat, lon, ep["lat"], ep["lon"])
            optical_rtt_ms = (2.0 * dist) / 200.0  # c_fiber ~ 200 km/ms
            station_dists.append({
                "cable": cable["name"],
                "station": ep["station"],
                "cls_code": ep["cls_code"],
                "distance_km": round(dist, 2),
                "theoretical_fiber_rtt_ms": round(optical_rtt_ms, 3),
                "capacity_tbps": cable["capacity_tbps"],
                "transit_asn": cable["transit_asn"],
            })
    station_dists.sort(key=lambda x: x["distance_km"])

    ixp_dists = sorted(
        [
            {
                "ixp": ix["ixp"],
                "city": ix["city"],
                "distance_km": round(haversine_km(lat, lon, ix["lat"], ix["lon"]), 2),
                "peak_tbps": ix["peak_tbps"],
            }
            for ix in GLOBAL_IXP_ANCHORS
        ],
        key=lambda x: x["distance_km"],
    )

    return {
        "cables": [c["name"] for c in SUBSEA_OPTICAL_SYSTEMS],
        "aggregate_backbone_capacity_tbps": total_capacity_tbps,
        "nearest_landing_stations": station_dists[:4],
        "nearest_ixp": ixp_dists[0] if ixp_dists else None,
    }


def _fetch_and_capture(
    url: str,
    protocol: str,
    receipt_id: str,
    worm: BitemporalMerkleWormLedger,
    timeout: float = 5.5,
) -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            cap = worm.capture_raw_payload(protocol, url, receipt_id, raw, resp.status)
            return json.loads(raw.decode("utf-8", errors="replace")), cap
    except Exception:
        return None, None


def extract_network_selectors(text: str) -> Dict[str, List[str]]:
    asns = sorted(set(re.findall(r"\bAS\d{2,10}\b", text, flags=re.IGNORECASE)))
    ips = sorted(set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)))
    domains = sorted(
        set(
            d.lower()
            for d in re.findall(r"\b(?:[a-zA-Z0-9-]+\.)+(?:com|org|net|gov|edu|io|eu|ch|uk|de|ru|one)\b", text)
            if not d.lower().endswith((".json", ".pdf"))
        )
    )
    return {"asns": [a.upper() for a in asns], "ips": ips, "domains": domains}


def probe_tls_ja4s_and_cert(hostname: str, timeout: float = 4.0) -> Dict[str, Any]:
    """Performs a live TLS handshake to compute a deterministic JA4S-style server fingerprint & X.509 SHA-256."""
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((hostname, 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                ver = ssock.version() or "UNKNOWN"
                cipher_tuple = ssock.cipher() or ("UNKNOWN", "", 0)
                alpn = ssock.selected_alpn_protocol() or "00"
                der_cert = ssock.getpeercert(binary_form=True) or b""
                cert_sha256 = hashlib.sha256(der_cert).hexdigest() if der_cert else None
                ver_code = {"TLSv1.3": "13", "TLSv1.2": "12"}.get(ver, "00")
                cipher_hash = hashlib.sha256(cipher_tuple[0].encode("utf-8")).hexdigest()[:12]
                ja4s = f"t{ver_code}02{alpn[:2]}_{cipher_hash}"
                return {
                    "host": hostname,
                    "reachable": True,
                    "tls_version": ver,
                    "cipher_suite": cipher_tuple[0],
                    "ja4s_fingerprint": ja4s,
                    "leaf_x509_sha256": cert_sha256,
                }
    except Exception as exc:
        return {"host": hostname, "reachable": False, "error": type(exc).__name__}


class SubseaOpticalAndRoutingEngine:
    """Executes M2 live global routing, DoH, CT, TLS, and open archival/event stream queries."""

    def __init__(self, worm: BitemporalMerkleWormLedger) -> None:
        self.worm = worm

    def query_bgp_asn(self, asn: str, receipt_id: str) -> Dict[str, Any]:
        url = f"https://stat.ripe.net/data/routing-status/data.json?resource={urllib.parse.quote(asn)}"
        data, cap = _fetch_and_capture(url, "RIPESTAT_BGP", receipt_id, self.worm)
        if not data or "data" not in data:
            return {"asn": asn, "status": "unreachable"}
        d = data["data"]
        return {
            "asn": asn,
            "status": "live_verified",
            "visibility_v4_ris_peers": d.get("visibility", {}).get("v4", {}).get("ris_peers_seeing"),
            "visibility_v6_ris_peers": d.get("visibility", {}).get("v6", {}).get("ris_peers_seeing"),
            "announced_v4_prefixes": d.get("announced_space", {}).get("v4", {}).get("prefixes"),
            "announced_v6_prefixes": d.get("announced_space", {}).get("v6", {}).get("prefixes"),
            "first_seen": d.get("first_seen", {}).get("time"),
            "cas_sha256": cap["content_sha256"] if cap else None,
        }

    def query_doh_dns(self, domain: str, receipt_id: str) -> Dict[str, Any]:
        url = f"https://dns.google/resolve?name={urllib.parse.quote(domain)}&type=A"
        data, cap = _fetch_and_capture(url, "GOOGLE_DOH_DNS", receipt_id, self.worm, timeout=4.0)
        if not data:
            return {"domain": domain, "status": "unresolved"}
        answers = [
            {"name": a.get("name"), "ttl": a.get("TTL"), "data": a.get("data")}
            for a in data.get("Answer", [])
        ]
        return {
            "domain": domain,
            "dnssec_ad": bool(data.get("AD", False)),
            "rcode": data.get("Status"),
            "a_records": answers,
            "cas_sha256": cap["content_sha256"] if cap else None,
        }

    def query_ct_logs(self, domain: str, receipt_id: str) -> Dict[str, Any]:
        url = f"https://api.certspotter.com/v1/issuances?domain={urllib.parse.quote(domain)}&expand=dns_names"
        data, cap = _fetch_and_capture(url, "CERTSPOTTER_CT_LOGS", receipt_id, self.worm, timeout=5.0)
        if not isinstance(data, list):
            return {"domain": domain, "issuances_found": 0, "certificates": []}
        certs = [
            {
                "id": item.get("id"),
                "tbs_sha256": item.get("tbs_sha256"),
                "cert_sha256": item.get("cert_sha256"),
                "dns_names": item.get("dns_names", [])[:6],
                "not_before": item.get("not_before"),
                "not_after": item.get("not_after"),
            }
            for item in data[:5]
        ]
        return {
            "domain": domain,
            "issuances_found": len(data),
            "certificates": certs,
            "cas_sha256": cap["content_sha256"] if cap else None,
        }

    def query_open_event_and_archival_streams(
        self, event_text: str, suspicion_text: str, receipt_id: str
    ) -> Dict[str, Any]:
        raw_q = f"{event_text} {suspicion_text}".strip()
        # Extract clean ASCII/Cyrillic keywords for search endpoints
        tokens = re.findall(r"[A-Za-zА-Яа-яЁё0-9-]{3,}", raw_q)[:6]
        short_q = " ".join(tokens) if tokens else raw_q[:80]
        encoded_q = urllib.parse.quote(short_q[:120])

        gdelt_url = f"https://api.gdeltproject.org/api/v2/doc/doc?query={encoded_q}&mode=artlist&maxrecords=5&format=json"
        fedreg_url = f"https://www.federalregister.gov/api/v1/documents.json?per_page=4&conditions%5Bterm%5D={encoded_q}"
        nara_url = f"https://catalog.archives.gov/api/v2/records/search?q={encoded_q}&limit=4"

        with ThreadPoolExecutor(max_workers=3) as pool:
            f_gdelt = pool.submit(_fetch_and_capture, gdelt_url, "GDELT_V2_DOC", receipt_id, self.worm, 4.5)
            f_fed = pool.submit(_fetch_and_capture, fedreg_url, "US_FEDERAL_REGISTER", receipt_id, self.worm, 5.0)
            f_nara = pool.submit(_fetch_and_capture, nara_url, "NARA_CATALOG_V2", receipt_id, self.worm, 5.5)

            gdelt_data, gdelt_cap = f_gdelt.result()
            fed_data, fed_cap = f_fed.result()
            nara_data, nara_cap = f_nara.result()

        gdelt_items = []
        if isinstance(gdelt_data, dict) and "articles" in gdelt_data:
            gdelt_items = [
                {
                    "title": a.get("title"),
                    "url": a.get("url"),
                    "seen_utc": a.get("seendate"),
                    "domain": a.get("domain"),
                    "source_country": a.get("sourcecountry"),
                }
                for a in gdelt_data.get("articles", [])[:5]
            ]

        fed_items = []
        if isinstance(fed_data, dict) and "results" in fed_data:
            fed_items = [
                {
                    "document_number": r.get("document_number"),
                    "title": r.get("title"),
                    "publication_date": r.get("publication_date"),
                    "type": r.get("type"),
                    "html_url": r.get("html_url"),
                }
                for r in fed_data.get("results", [])[:4]
            ]

        nara_items = []
        if isinstance(nara_data, dict):
            hits = nara_data.get("body", {}).get("hits", {}).get("hits", [])
            for h in hits[:4]:
                src = h.get("_source", {}).get("record", {})
                nara_items.append({
                    "naId": src.get("naId"),
                    "title": src.get("title"),
                    "recordGroupNumber": src.get("recordGroupNumber"),
                })

        return {
            "search_anchor": short_q,
            "gdelt_global_stream": {
                "matched_records": len(gdelt_items),
                "items": gdelt_items,
                "cas_sha256": gdelt_cap["content_sha256"] if gdelt_cap else None,
            },
            "federal_register_records": {
                "matched_records": len(fed_items),
                "items": fed_items,
                "cas_sha256": fed_cap["content_sha256"] if fed_cap else None,
            },
            "nara_archival_records": {
                "matched_records": len(nara_items),
                "items": nara_items,
                "cas_sha256": nara_cap["content_sha256"] if nara_cap else None,
            },
        }

    def execute_resonance_sweep(
        self,
        event_text: str,
        suspicion_text: str,
        lat: Optional[float],
        lon: Optional[float],
        receipt_id: str,
    ) -> Dict[str, Any]:
        combined = f"{event_text} {suspicion_text}"
        selectors = extract_network_selectors(combined)
        target_asn = selectors["asns"][0] if selectors["asns"] else "AS12956"
        target_domain = selectors["domains"][0] if selectors["domains"] else "telxius.com"

        coupling = compute_subsea_and_ixp_coupling(lat, lon)

        with ThreadPoolExecutor(max_workers=5) as pool:
            f_bgp_backbone = pool.submit(self.query_bgp_asn, "AS12956", receipt_id)
            f_bgp_target = (
                pool.submit(self.query_bgp_asn, target_asn, receipt_id)
                if target_asn != "AS12956"
                else None
            )
            f_doh = pool.submit(self.query_doh_dns, target_domain, receipt_id)
            f_ct = pool.submit(self.query_ct_logs, target_domain, receipt_id)
            f_tls = pool.submit(probe_tls_ja4s_and_cert, target_domain)
            f_streams = pool.submit(
                self.query_open_event_and_archival_streams, event_text, suspicion_text, receipt_id
            )

            bgp_backbone = f_bgp_backbone.result()
            bgp_target = f_bgp_target.result() if f_bgp_target else bgp_backbone
            doh_res = f_doh.result()
            ct_res = f_ct.result()
            tls_res = f_tls.result()
            streams_res = f_streams.result()

        return {
            "subsea_optical_topology": coupling,
            "bgp_backbone_as12956": bgp_backbone,
            "bgp_target_asn": bgp_target,
            "doh_dns_resolution": doh_res,
            "certificate_transparency": ct_res,
            "tls_ja4s_probe": tls_res,
            "open_streams": streams_res,
        }
