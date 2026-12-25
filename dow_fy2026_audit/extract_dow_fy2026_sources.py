#!/usr/bin/env python3
"""
extract_dow_fy2026_sources.py
Deterministic primary-source harvester and parser for DoW FY 2026 Audit (DOWIG-2027-032).
Policy: FLA-POL-2026-ZA01 | Exact Decimal arithmetic & SHA-256 provenance tracking.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

try:
    import pdfplumber
except ImportError as exc:
    raise SystemExit("Missing dependency: pip install pdfplumber openpyxl") from exc

try:
    import openpyxl
except ImportError as exc:
    raise SystemExit("Missing dependency: pip install openpyxl") from exc


USER_AGENT = (
    "Mozilla/5.0 (compatible; Google-Agent; "
    "+https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
)

SOURCES: dict[str, dict[str, str]] = {
    "dow_fy26_afr": {
        "url": "https://comptroller.war.gov/Portals/45/Documents/afr/fy2026/DoW_FY26_Agency_Financial_Report.pdf",
        "filename": "DoW_FY26_Agency_Financial_Report.pdf",
        "citation": "DoW FY 2026 Agency Financial Report (Nov 16, 2026)",
    },
    "dowig_2027_032": {
        "url": "https://media.defense.gov/2026/Nov/17/2004027998/-1/-1/1/INDEPENDENT%20AUDITOR%E2%80%99S%20REPORTS%20ON%20THE%20DOW%20FY%202026%20AND%20FY%202025%20FINANCIAL%20STATEMENTS%20(REPORT%20NO.%20DOWIG-2027-032).PDF",
        "filename": "DOWIG-2027-032.pdf",
        "citation": "DoW OIG Report No. DOWIG-2027-032 (Project D2026-D000FV-0021.000)",
    },
    "gao_27_108941": {
        "url": "https://www.gao.gov/assets/gao-27-108941.pdf",
        "filename": "GAO-27-108941.pdf",
        "citation": "U.S. GAO Report GAO-27-108941 (Nov 30, 2026)",
    },
    "tfx_ffmia_fy27": {
        "url": "https://tfx.treasury.gov/system/files/2026-11/FFMIA%20Compliance%20Determination%20Resource_Release%20FY2027.xlsx",
        "filename": "FFMIA_Compliance_Determination_Resource_Release_FY2027.xlsx",
        "citation": "Treasury TFX FFMIA Compliance Determination Resource Release FY2027 (Nov 2026)",
    },
}

USASPENDING_ENDPOINTS: dict[str, dict[str, Any]] = {
    "agency_097_discrepancies_p12": {
        "method": "GET",
        "url": "https://api.usaspending.gov/api/v2/reporting/agencies/097/discrepancies/?fiscal_year=2026&fiscal_period=12",
    },
    "agency_097_overview_p12": {
        "method": "GET",
        "url": "https://api.usaspending.gov/api/v2/reporting/agencies/097/overview/?fiscal_year=2026&fiscal_period=12",
    },
    "agency_097_budgetary_resources": {
        "method": "GET",
        "url": "https://api.usaspending.gov/api/v2/agency/097/budgetary_resources/",
    },
    "federal_accounts_097": {
        "method": "POST",
        "url": "https://api.usaspending.gov/api/v2/federal_accounts/",
        "body": {
            "filters": {"agency_identifier": "097"},
            "limit": 100,
            "page": 1,
            "sort": {"field": "budgetary_resources", "direction": "desc"},
        },
    },
}

TAS_PATTERN = re.compile(r"\b(097|021|017|057|011)-([0-9]{4})(?:-([0-9]{3}))?\b")
DOLLAR_MAGNITUDE_PATTERN = re.compile(
    r"\$\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]+)?|\.[0-9]+)\s*(trillion|billion|million|thousand)?",
    re.IGNORECASE,
)

SCALE_FACTORS: dict[str, Decimal] = {
    "trillion": Decimal("1000000000000"),
    "billion": Decimal("1000000000"),
    "million": Decimal("1000000"),
    "thousand": Decimal("1000"),
}


@dataclass(frozen=True)
class SourceArtifactManifest:
    key: str
    url: str
    local_path: str
    sha256: str
    size_bytes: int
    retrieved_utc: str
    citation: str
    status: str


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_usd(raw_number: str, scale_word: str | None) -> Decimal:
    cleaned = raw_number.replace(",", "").strip()
    try:
        base = Decimal(cleaned)
    except InvalidOperation:
        return Decimal("0.00")
    multiplier = SCALE_FACTORS.get((scale_word or "").lower(), Decimal("1"))
    return (base * multiplier).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fetch_binary(url: str, dest: Path, skip_network: bool = False) -> bool:
    if dest.exists() and dest.stat().st_size > 0:
        return True
    if skip_network:
        return False
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        dest.write_bytes(resp.read())
    return True


def fetch_json(spec: dict[str, Any], dest: Path, skip_network: bool = False) -> dict[str, Any] | None:
    if dest.exists() and dest.stat().st_size > 0 and skip_network:
        return json.loads(dest.read_text(encoding="utf-8"))
    if skip_network:
        return None
    method = spec.get("method", "GET")
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    data_bytes = None
    if method == "POST":
        headers["Content-Type"] = "application/json"
        data_bytes = json.dumps(spec.get("body", {})).encode("utf-8")
    req = urllib.request.Request(spec["url"], data=data_bytes, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    dest.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return payload


def parse_pdf_forensic_records(
    pdf_path: Path, source_key: str, citation: str
) -> dict[str, list[dict[str, Any]]]:
    tas_hits: list[dict[str, Any]] = []
    dollar_claims: list[dict[str, Any]] = []
    extracted_tables: list[dict[str, Any]] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

            for line_no, line in enumerate(lines, start=1):
                for m in TAS_PATTERN.finditer(line):
                    agency, main_acct, sub_acct = m.group(1), m.group(2), m.group(3) or "000"
                    tas_code = f"{agency}-{main_acct}-{sub_acct}"
                    tas_hits.append(
                        {
                            "source_key": source_key,
                            "page": page_idx,
                            "line": line_no,
                            "tas_code": tas_code,
                            "agency_identifier": agency,
                            "main_account_code": main_acct,
                            "sub_account_code": sub_acct,
                            "context": line[:280],
                            "citation": citation,
                        }
                    )

                for dm in DOLLAR_MAGNITUDE_PATTERN.finditer(line):
                    amount_usd = normalize_usd(dm.group(1), dm.group(2))
                    if amount_usd >= Decimal("100000.00"):
                        dollar_claims.append(
                            {
                                "source_key": source_key,
                                "page": page_idx,
                                "line": line_no,
                                "amount_usd": str(amount_usd),
                                "raw_match": dm.group(0),
                                "context": line[:280],
                                "citation": citation,
                            }
                        )

            tables = page.extract_tables() or []
            for tbl_idx, tbl in enumerate(tables, start=1):
                cleaned_rows = [
                    [cell.replace("\n", " ").strip() if cell else "" for cell in row]
                    for row in tbl
                    if any(cell and cell.strip() for cell in row)
                ]
                if len(cleaned_rows) >= 2:
                    extracted_tables.append(
                        {
                            "source_key": source_key,
                            "page": page_idx,
                            "table_index": tbl_idx,
                            "row_count": len(cleaned_rows),
                            "rows": cleaned_rows,
                        }
                    )

    return {
        "tas_hits": tas_hits,
        "dollar_claims": dollar_claims,
        "tables": extracted_tables,
    }


def parse_ffmia_workbook(xlsx_path: Path) -> list[dict[str, Any]]:
    wb = openpyxl.load_workbook(xlsx_path, data_only=True, read_only=True)
    indicators: list[dict[str, Any]] = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header_idx = 0
        for idx, row in enumerate(rows[:6]):
            non_empty = [c for c in row if c is not None and str(c).strip()]
            if len(non_empty) >= 3:
                header_idx = idx
                break
        headers = rows[header_idx]
        norm_headers = [
            re.sub(r"[^a-z0-9_]+", "_", str(h or f"col_{i}").strip().lower()).strip("_")
            for i, h in enumerate(headers)
        ]
        for row_num, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
            if not any(row):
                continue
            record: dict[str, Any] = {"sheet": sheet_name, "row": row_num}
            for col_name, val in zip(norm_headers, row):
                record[col_name] = "" if val is None else str(val).strip()
            indicators.append(record)
    wb.close()
    return indicators


def main() -> int:
    parser = argparse.ArgumentParser(description="Harvest and parse DoW FY 2026 primary audit sources.")
    parser.add_argument("--raw-dir", default="dow_fy2026_raw_sources", help="Directory for raw source files")
    parser.add_argument("--out-dir", default="dow_fy2026_parsed_staging", help="Directory for parsed staging outputs")
    parser.add_argument("--skip-network", action="store_true", help="Parse only already-downloaded local files")
    args = parser.parse_args()

    work_dir = Path(args.raw_dir)
    out_dir = Path(args.out_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    manifests: list[SourceArtifactManifest] = []
    all_tas_hits: list[dict[str, Any]] = []
    all_dollar_claims: list[dict[str, Any]] = []

    for key, meta in SOURCES.items():
        dest = work_dir / meta["filename"]
        try:
            ok = fetch_binary(meta["url"], dest, skip_network=args.skip_network)
        except urllib.error.URLError as err:
            print(f"[WARN] Network fetch failed for {key} ({meta['url']}): {err}", file=sys.stderr)
            ok = dest.exists() and dest.stat().st_size > 0

        if not ok:
            manifests.append(
                SourceArtifactManifest(
                    key=key,
                    url=meta["url"],
                    local_path=str(dest),
                    sha256="",
                    size_bytes=0,
                    retrieved_utc=datetime.now(timezone.utc).isoformat(),
                    citation=meta["citation"],
                    status="UNAVAILABLE_LOCAL_OR_WAF_BLOCKED",
                )
            )
            continue

        digest = sha256_file(dest)
        manifests.append(
            SourceArtifactManifest(
                key=key,
                url=meta["url"],
                local_path=str(dest),
                sha256=digest,
                size_bytes=dest.stat().st_size,
                retrieved_utc=datetime.now(timezone.utc).isoformat(),
                citation=meta["citation"],
                status="VERIFIED_HASHED",
            )
        )

        if dest.suffix.lower() == ".pdf":
            parsed = parse_pdf_forensic_records(dest, key, meta["citation"])
            all_tas_hits.extend(parsed["tas_hits"])
            all_dollar_claims.extend(parsed["dollar_claims"])
            (out_dir / f"{key}_tables.json").write_text(
                json.dumps(parsed["tables"], indent=2), encoding="utf-8"
            )
        elif dest.suffix.lower() == ".xlsx":
            ffmia_rows = parse_ffmia_workbook(dest)
            (out_dir / f"{key}_indicators.json").write_text(
                json.dumps(ffmia_rows, indent=2), encoding="utf-8"
            )

    for api_key, api_spec in USASPENDING_ENDPOINTS.items():
        api_dest = out_dir / f"{api_key}.json"
        try:
            payload = fetch_json(api_spec, api_dest, skip_network=args.skip_network)
            if payload is not None:
                manifests.append(
                    SourceArtifactManifest(
                        key=api_key,
                        url=api_spec["url"],
                        local_path=str(api_dest),
                        sha256=sha256_file(api_dest),
                        size_bytes=api_dest.stat().st_size,
                        retrieved_utc=datetime.now(timezone.utc).isoformat(),
                        citation="USAspending.gov v2 REST API (Bureau of the Fiscal Service)",
                        status="VERIFIED_HASHED",
                    )
                )
        except urllib.error.URLError as err:
            print(f"[WARN] API fetch failed for {api_key}: {err}", file=sys.stderr)

    with (out_dir / "extracted_tas_references.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "source_key",
                "page",
                "line",
                "tas_code",
                "agency_identifier",
                "main_account_code",
                "sub_account_code",
                "context",
                "citation",
            ],
        )
        writer.writeheader()
        writer.writerows(all_tas_hits)

    with (out_dir / "extracted_monetary_claims.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["source_key", "page", "line", "amount_usd", "raw_match", "context", "citation"],
        )
        writer.writeheader()
        writer.writerows(all_dollar_claims)

    (out_dir / "source_custody_manifest.json").write_text(
        json.dumps([asdict(m) for m in manifests], indent=2), encoding="utf-8"
    )
    verified = sum(1 for m in manifests if m.status == "VERIFIED_HASHED")
    print(
        f"[OK] Parsed {verified}/{len(manifests)} sources | {len(all_tas_hits)} TAS citations | "
        f"{len(all_dollar_claims)} monetary claims -> {out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
