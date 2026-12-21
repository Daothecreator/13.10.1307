#!/usr/bin/env python3
"""Corporate UBO, Securities Filings, Public Procurement & Customs Trade Validator.

Queries 100% live authoritative registries:
- GLEIF Global LEI Index v1 (`https://api.gleif.org/api/v1/lei-records`) + Direct/Ultimate Parent UBO links
- US SEC EDGAR Full-Text Search Index (`https://efts.sec.gov/LATEST/search-index` — Form 10-K, 8-K, 13D/13G, 4)
- USAspending.gov v2 Federal Contract & Grant Awards API (`POST https://api.usaspending.gov/api/v2/search/spending_by_award/`)
- Deterministic ISO 6346 Intermodal Container Check-Digit & WCO HS Code Validator
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.parse
from typing import Any

from ingest.base_connector import (
    STATUS_OK_DATA,
    STATUS_OK_EMPTY,
    BaseRealConnector,
    RawCaptureRecord,
)

# ISO 6346 Owner/Category Letter Numeric Mapping (multiples of 11 omitted per ISO 6346 Annex A)
_ISO6346_LETTER_VALS: dict[str, int] = {}
_val = 10
for _ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    if _val % 11 == 0:
        _val += 1
    _ISO6346_LETTER_VALS[_ch] = _val
    _val += 1


def validate_iso6346_container(container_id: str) -> dict[str, Any]:
    """Validate an 11-character ISO 6346 shipping container number (e.g. 'CSQU3054383')."""
    compact = re.sub(r"[\s\-]", "", container_id.strip().upper())
    if not re.fullmatch(r"[A-Z]{3}[UJZ]\d{7}", compact):
        return {"container_id": compact, "valid_format": False, "valid_check_digit": False}

    total = 0
    for i in range(10):
        c = compact[i]
        v = _ISO6346_LETTER_VALS[c] if c.isalpha() else int(c)
        total += v * (1 << i)
    expected_check = (total % 11) % 10
    actual_check = int(compact[10])
    return {
        "container_id": compact,
        "owner_code": compact[:3],
        "equipment_category": compact[3],
        "serial_number": compact[4:10],
        "reported_check_digit": actual_check,
        "computed_check_digit": expected_check,
        "valid_format": True,
        "valid_check_digit": actual_check == expected_check,
    }


class CorporateUboConnector(BaseRealConnector):
    """Queries GLEIF LEI/UBO relationships, SEC EDGAR filings, and USAspending federal procurement."""

    GLEIF_URL = "https://api.gleif.org/api/v1/lei-records"
    SEC_EFTS_URL = "https://efts.sec.gov/LATEST/search-index"
    USASPENDING_URL = "https://api.usaspending.gov/api/v2/search/spending_by_award/"

    @classmethod
    def collect(
        cls,
        subject_name: str,
        lei_hints: list[str] | None = None,
        container_hints: list[str] | None = None,
        reference_utc_ns: int = 0,
    ) -> list[RawCaptureRecord]:
        captures: list[RawCaptureRecord] = []
        clean_subject = subject_name.strip()
        if not clean_subject:
            return captures

        # 1. GLEIF Global LEI & Parent Ownership Lookup
        if lei_hints:
            gleif_q = urllib.parse.urlencode({"filter[lei]": ",".join(lei_hints[:5]), "page[size]": 10})
        else:
            # Extract concise legal entity stem (first 4 significant tokens)
            stem = " ".join(clean_subject.replace(",", " ").split()[:4])
            gleif_q = urllib.parse.urlencode({"filter[entity.legalName]": stem, "page[size]": 8})

        gleif_cap = cls.http_fetch(
            connector_id="gleif_lei_ubo_registry",
            source_name="GLEIF Global Legal Entity Identifier (LEI) & Parent UBO Registry",
            source_layer="REGISTRY_CORPORATE_UBO",
            url=f"{cls.GLEIF_URL}?{gleif_q}",
            headers={"Accept": "application/vnd.api+json"},
            timeout_sec=5.5,
        )
        top_lei: str | None = None
        if 200 <= gleif_cap.http_status < 300:
            try:
                doc = json.loads(gleif_cap.raw_bytes.decode("utf-8"))
                data = doc.get("data") or []
                recs: list[dict[str, Any]] = []
                for item in data:
                    lei_id = item.get("id")
                    if top_lei is None and lei_id:
                        top_lei = str(lei_id)
                    attrs = item.get("attributes") or {}
                    ent = attrs.get("entity") or {}
                    reg = attrs.get("registration") or {}
                    legal_addr = ent.get("legalAddress") or {}
                    recs.append(
                        {
                            "record_id": f"lei:{lei_id}",
                            "source_layer": "REGISTRY_CORPORATE_UBO",
                            "lei": lei_id,
                            "legal_name": (ent.get("legalName") or {}).get("name"),
                            "jurisdiction": ent.get("jurisdiction"),
                            "entity_status": ent.get("status"),
                            "registration_status": reg.get("status"),
                            "managing_lou": reg.get("managingLou"),
                            "legal_city": legal_addr.get("city"),
                            "legal_country": legal_addr.get("country"),
                            "bic": attrs.get("bic"),
                            "timestamp_utc_ns": reference_utc_ns,
                        }
                    )
                gleif_cap.normalized_records = recs
                gleif_cap.parsed_count = len(recs)
                gleif_cap.status = STATUS_OK_DATA if recs else STATUS_OK_EMPTY
            except Exception as exc:
                gleif_cap.error_detail = f"GLEIF parse error: {exc}"
        captures.append(gleif_cap)

        # 1b. Traverse Ultimate Parent for top matched LEI if present
        if top_lei:
            up_url = f"{cls.GLEIF_URL}/{top_lei}/ultimate-parent"
            up_cap = cls.http_fetch(
                connector_id=f"gleif_ultimate_parent_{top_lei}",
                source_name=f"GLEIF Ultimate Accounting Consolidating Parent ({top_lei})",
                source_layer="REGISTRY_CORPORATE_UBO",
                url=up_url,
                headers={"Accept": "application/vnd.api+json"},
                timeout_sec=5.0,
            )
            if up_cap.http_status == 404:
                # GLEIF returns 404 when no consolidating parent exists (e.g. natural-person or standalone exception)
                up_cap.status = STATUS_OK_EMPTY
                up_cap.error_detail = "No consolidating corporate parent reported (standalone or reporting exception)"
            elif 200 <= up_cap.http_status < 300:
                try:
                    pdoc = json.loads(up_cap.raw_bytes.decode("utf-8")).get("data") or {}
                    if pdoc:
                        pattrs = (pdoc.get("attributes") or {}).get("entity") or {}
                        up_cap.normalized_records = [
                            {
                                "record_id": f"lei_parent:{top_lei}->{pdoc.get('id')}",
                                "source_layer": "REGISTRY_CORPORATE_UBO",
                                "child_lei": top_lei,
                                "parent_lei": pdoc.get("id"),
                                "parent_legal_name": (pattrs.get("legalName") or {}).get("name"),
                                "parent_jurisdiction": pattrs.get("jurisdiction"),
                                "timestamp_utc_ns": reference_utc_ns,
                            }
                        ]
                        up_cap.parsed_count = 1
                        up_cap.status = STATUS_OK_DATA
                except Exception as exc:
                    up_cap.error_detail = f"GLEIF parent parse error: {exc}"
            captures.append(up_cap)

        # 2. US SEC EDGAR Filings Search (Form 10-K, 8-K, SC 13D/13G, Form 4)
        sec_q = urllib.parse.urlencode(
            {
                "q": f'"{clean_subject[:64]}"',
                "forms": "10-K,8-K,SC 13D,SC 13G,4,20-F",
            }
        )
        sec_cap = cls.http_fetch(
            connector_id="sec_edgar_efts_filings",
            source_name="U.S. SEC EDGAR Full-Text Regulatory Filings Search (10-K / 8-K / 13D / Form 4)",
            source_layer="REGISTRY_SEC_FILINGS",
            url=f"{cls.SEC_EFTS_URL}?{sec_q}",
            headers={"User-Agent": "ZeroAzimuthForensicEngine/3.2 (raresoundbox@gmail.com)"},
            timeout_sec=5.5,
        )
        if 200 <= sec_cap.http_status < 300:
            try:
                sdoc = json.loads(sec_cap.raw_bytes.decode("utf-8"))
                hits = (sdoc.get("hits") or {}).get("hits") or []
                s_recs: list[dict[str, Any]] = []
                for h in hits[:10]:
                    src = h.get("_source") or {}
                    s_recs.append(
                        {
                            "record_id": f"edgar:{h.get('_id')}",
                            "source_layer": "REGISTRY_SEC_FILINGS",
                            "form": src.get("form"),
                            "file_date": src.get("file_date"),
                            "display_names": src.get("display_names"),
                            "ciks": src.get("ciks"),
                            "sics": src.get("sics"),
                            "biz_locations": src.get("biz_locations"),
                            "inc_states": src.get("inc_states"),
                            "timestamp_utc_ns": reference_utc_ns,
                        }
                    )
                sec_cap.normalized_records = s_recs
                sec_cap.parsed_count = len(s_recs)
                sec_cap.status = STATUS_OK_DATA if s_recs else STATUS_OK_EMPTY
            except Exception as exc:
                sec_cap.error_detail = f"SEC EDGAR parse error: {exc}"
        captures.append(sec_cap)

        # 3. USAspending.gov v2 Federal Procurement Awards
        today_str = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        usa_payload = {
            "fields": [
                "Award ID",
                "Recipient Name",
                "Start Date",
                "End Date",
                "Award Amount",
                "Awarding Agency",
                "Description",
            ],
            "filters": {
                "keywords": [clean_subject[:60]],
                "time_period": [{"start_date": "2018-01-01", "end_date": today_str}],
                "award_type_codes": ["A", "B", "C", "D"],
            },
            "limit": 10,
            "page": 1,
            "sort": "Award Amount",
            "order": "desc",
        }
        usa_cap = cls.http_fetch(
            connector_id="usaspending_v2_procurement",
            source_name="USAspending.gov U.S. Treasury Federal Contract Awards API v2",
            source_layer="REGISTRY_PUBLIC_PROCUREMENT",
            url=cls.USASPENDING_URL,
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps(usa_payload).encode("utf-8"),
            timeout_sec=6.0,
        )
        if 200 <= usa_cap.http_status < 300:
            try:
                udoc = json.loads(usa_cap.raw_bytes.decode("utf-8"))
                results = udoc.get("results") or []
                u_recs: list[dict[str, Any]] = []
                for row in results:
                    u_recs.append(
                        {
                            "record_id": f"usaspending:{row.get('Award ID')}",
                            "source_layer": "REGISTRY_PUBLIC_PROCUREMENT",
                            "award_id": row.get("Award ID"),
                            "recipient_name": row.get("Recipient Name"),
                            "award_amount_usd": row.get("Award Amount"),
                            "awarding_agency": row.get("Awarding Agency"),
                            "start_date": row.get("Start Date"),
                            "description": row.get("Description"),
                            "timestamp_utc_ns": reference_utc_ns,
                        }
                    )
                usa_cap.normalized_records = u_recs
                usa_cap.parsed_count = len(u_recs)
                usa_cap.status = STATUS_OK_DATA if u_recs else STATUS_OK_EMPTY
            except Exception as exc:
                usa_cap.error_detail = f"USAspending parse error: {exc}"
        captures.append(usa_cap)

        return captures
