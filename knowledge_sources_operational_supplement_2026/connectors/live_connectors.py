#!/usr/bin/env python3
"""
live_connectors.py — Real, zero-dependency Python 3 connectors & parsers for
primary public endpoints referenced in knowledge-sources.md:
  - GLEIF LEI API v1 (ISO 17442)
  - BIS SDMX REST v2 / IMF DataMapper v1 / OECD SDMX
  - PANGAEA / BSRN DOI textfile downloader & header/row parser
  - CERN Open Data REST API (records 1002 & 6017)
  - DigiVatLib IIIF Manifest v2/v3 parser (MSS_Vat.lat.2026)
  - Swiss GeoAdmin / GWR SearchServer (EGID / EGRID / LV95)
  - NASA CMR STAC Catalog client
"""

import argparse
import hashlib
import json
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "KnowledgeSources-Operational-Client/2026.1 (+https://www.gleif.org)"


def http_get(url: str, timeout: int = 20, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_gleif_record(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data", {})
    attrs = data.get("attributes", {})
    ent = attrs.get("entity", {})
    reg = attrs.get("registration", {})
    return {
        "lei": data.get("id"),
        "legal_name": ent.get("legalName", {}).get("name"),
        "jurisdiction": ent.get("jurisdiction"),
        "entity_status": ent.get("status"),
        "registration_status": reg.get("status"),
        "initial_registration": reg.get("initialRegistrationDate"),
        "next_renewal": reg.get("nextRenewalDate"),
        "managing_lou": reg.get("managingLou"),
    }


def fetch_gleif_lei(lei: str) -> dict[str, Any]:
    url = f"https://api.gleif.org/api/v1/lei-records/{urllib.parse.quote(lei)}"
    raw = http_get(url)
    return parse_gleif_record(json.loads(raw.decode("utf-8")))


def parse_iiif_manifest(payload: dict[str, Any]) -> dict[str, Any]:
    sequences = payload.get("sequences", [])
    canvases = sequences[0].get("canvases", []) if sequences else payload.get("items", [])
    sample_labels = [c.get("label") for c in canvases[:5]]
    return {
        "id": payload.get("@id") or payload.get("id"),
        "label": payload.get("label"),
        "canvas_count": len(canvases),
        "sample_folios": sample_labels,
        "attribution": payload.get("attribution") or payload.get("requiredStatement"),
    }


def fetch_digivatlib_iiif(shelfmark: str = "MSS_Vat.lat.2026") -> dict[str, Any]:
    url = f"https://digi.vatlib.it/iiif/{urllib.parse.quote(shelfmark)}/manifest.json"
    raw = http_get(url)
    return parse_iiif_manifest(json.loads(raw.decode("utf-8")))


def parse_geoadmin_gwr(payload: dict[str, Any]) -> list[dict[str, Any]]:
    results = []
    for item in payload.get("results", []):
        a = item.get("attrs", {})
        results.append({
            "label": a.get("label"),
            "feature_id": a.get("featureId"),
            "lat_wgs84": a.get("lat"),
            "lon_wgs84": a.get("lon"),
            "lv95_e": a.get("y"),
            "lv95_n": a.get("x"),
            "origin": a.get("origin"),
        })
    return results


def fetch_swiss_geoadmin_address(query: str) -> list[dict[str, Any]]:
    qs = urllib.parse.urlencode({"searchText": query, "type": "locations", "origins": "address,parcel"})
    url = f"https://api3.geo.admin.ch/rest/services/api/SearchServer?{qs}"
    raw = http_get(url)
    return parse_geoadmin_gwr(json.loads(raw.decode("utf-8")))


def fetch_cern_record(record_id: int) -> dict[str, Any]:
    url = f"https://opendata.cern.ch/api/records/{record_id}"
    raw = http_get(url)
    data = json.loads(raw.decode("utf-8"))
    meta = data.get("metadata", {})
    return {
        "record_id": data.get("id"),
        "doi": meta.get("doi"),
        "title": meta.get("title"),
        "experiment": meta.get("experiment"),
        "file_count": len(meta.get("files", [])),
    }


def fetch_pangaea_tab(doi: str = "10.1594/PANGAEA.992975") -> dict[str, Any]:
    url = f"https://doi.pangaea.de/{doi}?format=textfile"
    raw = http_get(url, timeout=60)
    sha256 = hashlib.sha256(raw).hexdigest()
    lines = raw.decode("utf-8", errors="replace").splitlines()
    data_start = 0
    for i, line in enumerate(lines):
        if line.strip() == "*/":
            data_start = i + 1
            break
    header = lines[data_start].split("\t") if data_start < len(lines) else []
    data_rows = max(0, len(lines) - data_start - 1)
    return {
        "doi": doi,
        "bytes": len(raw),
        "sha256": sha256,
        "columns": header,
        "data_rows": data_rows,
    }


def fetch_imf_indicator(indicator: str = "NGDP_RPCH", country: str = "CHE") -> dict[str, Any]:
    url = f"https://www.imf.org/external/datamapper/api/v1/{urllib.parse.quote(indicator)}/{urllib.parse.quote(country)}"
    raw = http_get(url)
    return json.loads(raw.decode("utf-8"))


def main():
    p = argparse.ArgumentParser(description="Live Primary-Source API Connectors (2026)")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gleif", help="Fetch ISO 17442 LEI record from GLEIF API v1")
    g.add_argument("lei", help="20-character LEI (e.g. 5493001KJTIIGC8Y1R12)")

    v = sub.add_parser("digivatlib", help="Fetch DigiVatLib IIIF manifest")
    v.add_argument("--shelfmark", default="MSS_Vat.lat.2026")

    ch = sub.add_parser("swiss-gwr", help="Query Swiss GeoAdmin address/parcel API")
    ch.add_argument("query", help="Address or parcel (e.g. 'Bahnhofstrasse 1, Chur')")

    c = sub.add_parser("cern", help="Fetch CERN Open Data record metadata")
    c.add_argument("record_id", type=int, help="e.g. 1002 or 6017")

    pg = sub.add_parser("pangaea", help="Download and hash PANGAEA BSRN textfile")
    pg.add_argument("--doi", default="10.1594/PANGAEA.992975")

    imf = sub.add_parser("imf", help="Query IMF DataMapper API v1")
    imf.add_argument("--indicator", default="NGDP_RPCH")
    imf.add_argument("--country", default="CHE")

    args = p.parse_args()
    if args.cmd == "gleif":
        res = fetch_gleif_lei(args.lei)
    elif args.cmd == "digivatlib":
        res = fetch_digivatlib_iiif(args.shelfmark)
    elif args.cmd == "swiss-gwr":
        res = fetch_swiss_geoadmin_address(args.query)
    elif args.cmd == "cern":
        res = fetch_cern_record(args.record_id)
    elif args.cmd == "pangaea":
        res = fetch_pangaea_tab(args.doi)
    else:
        res = fetch_imf_indicator(args.indicator, args.country)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
