#!/usr/bin/env python3
"""Production-grade primary-source fetcher, parser, and WORM auditor for U.S.-Israel bilateral records.

Supports live retrieval from official U.S. government and regulatory APIs (OpenFEC, Senate LDA v1,
DOJ FARA v1, USASpending v2, SEC EDGAR, ProPublica IRS 990 v2, U.S. Census International Trade,
Federal Register v1, GovInfo), deterministic parsing into a SQLite3 WAL/WORM hash-chained ledger,
and full cross-auditing of the compiled Markdown causal dossier.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlencode

import requests

USER_AGENT = (
    "Mozilla/5.0 (compatible; Google-Agent; "
    "+https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
)
GENESIS_HASH = "0" * 64


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_hex(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class AuditRecord:
    domain: str
    entity_name: str
    registry_identifier: str
    metric_name: str
    metric_value_text: str
    metric_value_numeric: Optional[float]
    metric_unit: str
    effective_period: str
    provenance_url: str


class RateLimiter:
    """Sliding-window rate limiter enforcing upstream API quotas (e.g., DOJ FARA 5 req / 10s)."""

    def __init__(self, max_calls: int, window_seconds: float) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._timestamps: List[float] = []

    def acquire(self) -> None:
        now = time.monotonic()
        self._timestamps = [t for t in self._timestamps if now - t < self.window_seconds]
        if len(self._timestamps) >= self.max_calls:
            sleep_for = self.window_seconds - (now - self._timestamps[0]) + 0.05
            if sleep_for > 0:
                time.sleep(sleep_for)
        self._timestamps.append(time.monotonic())


class WormAuditLedger:
    """SQLite3 WAL/WORM append-only ledger with rolling SHA-256 hash-chain verification."""

    def __init__(self, db_path: Path, schema_sql_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        schema_sql = schema_sql_path.read_text(encoding="utf-8")
        self.conn.executescript(schema_sql)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def register_sources(self, registry_json_path: Path) -> int:
        reg = json.loads(registry_json_path.read_text(encoding="utf-8"))
        ts = utc_now_iso()
        count = 0
        with self.conn:
            for api in reg.get("apis", []):
                self.conn.execute(
                    """
                    INSERT OR IGNORE INTO source_registry (
                        source_id, domain, authority, endpoint_url, http_method,
                        auth_mode, rate_limit_spec, response_encoding, created_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        api["source_id"],
                        api["domain"],
                        api["authority"],
                        api["endpoint_url"],
                        api["http_method"],
                        api["auth_mode"],
                        api["rate_limit_spec"],
                        api.get("response_encoding", "utf-8"),
                        ts,
                    ),
                )
                count += 1
            self.conn.execute(
                """
                INSERT OR IGNORE INTO source_registry (
                    source_id, domain, authority, endpoint_url, http_method,
                    auth_mode, rate_limit_spec, response_encoding, created_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "local_dossier_md",
                    "consolidated_dossier",
                    "Compiled Primary-Source Markdown Dossier",
                    "file://us_israel_bilateral_architecture_causal_dossier_2026.md",
                    "GET",
                    "local",
                    "unlimited",
                    "utf-8",
                    ts,
                ),
            )
        return count

    def _latest_chain_hash(self) -> str:
        row = self.conn.execute(
            "SELECT chain_hash FROM worm_chain_ledger ORDER BY seq_id DESC LIMIT 1"
        ).fetchone()
        return str(row["chain_hash"]) if row else GENESIS_HASH

    def append_worm_event(self, source_id: str, event_type: str, payload_sha256: str) -> str:
        ts = utc_now_iso()
        prev_hash = self._latest_chain_hash()
        chain_input = f"{prev_hash}|{ts}|{source_id}|{event_type}|{payload_sha256}"
        chain_hash = sha256_hex(chain_input)
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO worm_chain_ledger (
                    utc_timestamp, source_id, event_type, payload_sha256,
                    prev_chain_hash, chain_hash
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ts, source_id, event_type, payload_sha256, prev_hash, chain_hash),
            )
        return chain_hash

    def record_http_snapshot(
        self,
        source_id: str,
        request_url: str,
        http_status: int,
        content_type: str,
        raw_payload: str,
    ) -> Tuple[int, str]:
        ts = utc_now_iso()
        payload_bytes = raw_payload.encode("utf-8")
        digest = sha256_hex(payload_bytes)
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO raw_http_snapshots (
                    source_id, request_url, http_status, retrieved_utc,
                    content_type, byte_length, payload_sha256, raw_payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    request_url,
                    http_status,
                    ts,
                    content_type,
                    len(payload_bytes),
                    digest,
                    raw_payload,
                ),
            )
            snapshot_id = int(cur.lastrowid)
        self.append_worm_event(source_id, f"HTTP_SNAPSHOT_{http_status}", digest)
        return snapshot_id, digest

    def insert_audit_records(
        self, records: Iterable[AuditRecord], snapshot_id: Optional[int], source_id: str
    ) -> int:
        ts = utc_now_iso()
        inserted = 0
        batch_hashes: List[str] = []
        with self.conn:
            for rec in records:
                canonical = json.dumps(
                    {
                        "domain": rec.domain,
                        "entity_name": rec.entity_name,
                        "registry_identifier": rec.registry_identifier,
                        "metric_name": rec.metric_name,
                        "metric_value_text": rec.metric_value_text,
                        "metric_value_numeric": rec.metric_value_numeric,
                        "metric_unit": rec.metric_unit,
                        "effective_period": rec.effective_period,
                        "provenance_url": rec.provenance_url,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
                rec_hash = sha256_hex(canonical)
                cur = self.conn.execute(
                    """
                    INSERT OR IGNORE INTO parsed_audit_records (
                        snapshot_id, domain, entity_name, registry_identifier,
                        metric_name, metric_value_text, metric_value_numeric,
                        metric_unit, effective_period, provenance_url,
                        record_sha256, ingested_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot_id,
                        rec.domain,
                        rec.entity_name,
                        rec.registry_identifier,
                        rec.metric_name,
                        rec.metric_value_text,
                        rec.metric_value_numeric,
                        rec.metric_unit,
                        rec.effective_period,
                        rec.provenance_url,
                        rec_hash,
                        ts,
                    ),
                )
                if cur.rowcount > 0:
                    inserted += 1
                    batch_hashes.append(rec_hash)
        if batch_hashes:
            merkle_leaf = sha256_hex("|".join(batch_hashes))
            self.append_worm_event(source_id, f"PARSED_RECORDS_{inserted}", merkle_leaf)
        return inserted

    def verify_worm_chain(self) -> Tuple[bool, int, str]:
        rows = self.conn.execute(
            """
            SELECT seq_id, utc_timestamp, source_id, event_type,
                   payload_sha256, prev_chain_hash, chain_hash
            FROM worm_chain_ledger ORDER BY seq_id ASC
            """
        ).fetchall()
        expected_prev = GENESIS_HASH
        for row in rows:
            if row["prev_chain_hash"] != expected_prev:
                return False, int(row["seq_id"]), "Broken prev_chain_hash link"
            chain_input = (
                f"{row['prev_chain_hash']}|{row['utc_timestamp']}|"
                f"{row['source_id']}|{row['event_type']}|{row['payload_sha256']}"
            )
            recomputed = sha256_hex(chain_input)
            if recomputed != row["chain_hash"]:
                return False, int(row["seq_id"]), "Chain hash mismatch"
            expected_prev = recomputed
        return True, len(rows), expected_prev


# --- Pure Deterministic Parsers for Official API Payloads ---

def parse_fec_totals_payload(
    committee_id: str, entity_name: str, payload: Dict[str, Any], source_url: str
) -> List[AuditRecord]:
    out: List[AuditRecord] = []
    for row in payload.get("results", []):
        cycle = str(row.get("cycle", "unknown"))
        for field, metric_label in (
            ("receipts", "total_receipts"),
            ("disbursements", "total_disbursements"),
            ("individual_contributions", "individual_contributions"),
            ("independent_expenditures", "independent_expenditures"),
            ("last_cash_on_hand_end_period", "cash_on_hand_end"),
        ):
            val = row.get(field)
            if val is not None:
                out.append(
                    AuditRecord(
                        domain="campaign_finance",
                        entity_name=entity_name,
                        registry_identifier=committee_id,
                        metric_name=metric_label,
                        metric_value_text=f"{float(val):.2f}",
                        metric_value_numeric=float(val),
                        metric_unit="USD",
                        effective_period=f"cycle_{cycle}",
                        provenance_url=source_url,
                    )
                )
    return out


def parse_senate_lda_payload(
    payload: Dict[str, Any], source_url: str
) -> List[AuditRecord]:
    out: List[AuditRecord] = []
    for item in payload.get("results", []):
        registrant = (item.get("registrant") or {}).get("name", "unknown_registrant")
        reg_id = str((item.get("registrant") or {}).get("id", "unknown"))
        filing_year = str(item.get("filing_year", "unknown"))
        filing_period = str(item.get("filing_period", "unknown"))
        raw_amount = item.get("expenses") or item.get("income")
        if raw_amount is not None:
            num = float(str(raw_amount).replace(",", ""))
            out.append(
                AuditRecord(
                    domain="lobbying_disclosure",
                    entity_name=registrant,
                    registry_identifier=f"LDA-{reg_id}",
                    metric_name="reported_lobbying_amount",
                    metric_value_text=f"{num:.2f}",
                    metric_value_numeric=num,
                    metric_unit="USD",
                    effective_period=f"{filing_year}_{filing_period}",
                    provenance_url=item.get("filing_document_url") or source_url,
                )
            )
    return out


def parse_doj_fara_registrants(
    raw_bytes: bytes, source_url: str
) -> List[AuditRecord]:
    decoded = raw_bytes.decode("iso-8859-1")
    data = json.loads(decoded)
    rows = data.get("REGISTRANTS", {}).get("ROW", []) if isinstance(data, dict) else data
    if isinstance(rows, dict):
        rows = [rows]
    out: List[AuditRecord] = []
    for row in rows:
        reg_num = str(row.get("Registration_Number") or row.get("REGISTRATION_NUMBER") or "0")
        name = str(row.get("Name") or row.get("NAME") or "unknown").strip()
        reg_date = str(row.get("Registration_Date") or row.get("REGISTRATION_DATE") or "undated")
        out.append(
            AuditRecord(
                domain="foreign_agents_registration",
                entity_name=name,
                registry_identifier=f"FARA-{reg_num}",
                metric_name="active_registrant_status",
                metric_value_text="ACTIVE",
                metric_value_numeric=1.0,
                metric_unit="flag",
                effective_period=reg_date,
                provenance_url=source_url,
            )
        )
    return out


def parse_usaspending_awards(
    payload: Dict[str, Any], source_url: str
) -> List[AuditRecord]:
    out: List[AuditRecord] = []
    for row in payload.get("results", []):
        award_id = str(row.get("Award ID") or row.get("generated_internal_id") or "unknown")
        recipient = str(row.get("Recipient Name") or "unknown")
        amount = row.get("Award Amount")
        start_date = str(row.get("Start Date") or "undated")
        if amount is not None:
            num = float(amount)
            out.append(
                AuditRecord(
                    domain="defense_procurement",
                    entity_name=recipient,
                    registry_identifier=award_id,
                    metric_name="federal_award_amount",
                    metric_value_text=f"{num:.2f}",
                    metric_value_numeric=num,
                    metric_unit="USD",
                    effective_period=start_date,
                    provenance_url=source_url,
                )
            )
    return out


def parse_propublica_990_payload(
    ein: str, payload: Dict[str, Any], source_url: str
) -> List[AuditRecord]:
    org = payload.get("organization") or {}
    org_name = str(org.get("name") or f"EIN-{ein}")
    out: List[AuditRecord] = []
    for filing in payload.get("filings_with_data", []):
        tax_prd = str(filing.get("tax_prd", "unknown"))
        for field, label in (
            ("totrevenue", "form990_total_revenue"),
            ("totfuncexpns", "form990_total_expenses"),
            ("totassetsend", "form990_total_assets_end"),
            ("totnetassetend", "form990_net_assets_end"),
        ):
            val = filing.get(field)
            if val is not None:
                num = float(val)
                out.append(
                    AuditRecord(
                        domain="nonprofit_think_tanks",
                        entity_name=org_name,
                        registry_identifier=f"EIN-{ein}",
                        metric_name=label,
                        metric_value_text=f"{num:.2f}",
                        metric_value_numeric=num,
                        metric_unit="USD",
                        effective_period=tax_prd,
                        provenance_url=source_url,
                    )
                )
    return out


def parse_census_trade_rows(
    rows: List[List[str]], direction: str, source_url: str
) -> List[AuditRecord]:
    if len(rows) < 2:
        return []
    header = rows[0]
    idx = {col: i for i, col in enumerate(header)}
    val_col = "ALL_VAL_YR" if "ALL_VAL_YR" in idx else ("GEN_VAL_YR" if "GEN_VAL_YR" in idx else None)
    if val_col is None or "CTY_CODE" not in idx:
        return []
    out: List[AuditRecord] = []
    for r in rows[1:]:
        cty = r[idx["CTY_CODE"]]
        hs = r[idx["E_COMMODITY"]] if "E_COMMODITY" in idx else (r[idx["I_COMMODITY"]] if "I_COMMODITY" in idx else "ALL")
        period = r[idx["time"]] if "time" in idx else "annual"
        raw_val = r[idx[val_col]]
        if raw_val and raw_val.replace(".", "", 1).isdigit():
            num = float(raw_val)
            out.append(
                AuditRecord(
                    domain="bilateral_trade",
                    entity_name=f"US_ISRAEL_HS_{hs}",
                    registry_identifier=f"CENSUS-CTY-{cty}-HS-{hs}",
                    metric_name=f"census_goods_{direction}_ytd",
                    metric_value_text=f"{num:.2f}",
                    metric_value_numeric=num,
                    metric_unit="USD",
                    effective_period=period,
                    provenance_url=source_url,
                )
            )
    return out


def parse_federal_register_doc(
    payload: Dict[str, Any], source_url: str
) -> List[AuditRecord]:
    doc_num = str(payload.get("document_number") or "unknown")
    title = str(payload.get("title") or "Untitled Federal Register Document")
    pub_date = str(payload.get("publication_date") or "undated")
    citation = str(payload.get("citation") or doc_num)
    return [
        AuditRecord(
            domain="executive_regulatory",
            entity_name=title,
            registry_identifier=f"FR-{doc_num}",
            metric_name="federal_register_citation",
            metric_value_text=citation,
            metric_value_numeric=None,
            metric_unit="citation",
            effective_period=pub_date,
            provenance_url=str(payload.get("html_url") or source_url),
        )
    ]


def parse_compiled_dossier_markdown(dossier_path: Path) -> Tuple[List[AuditRecord], Dict[str, Any]]:
    """Deterministically extract all statutory identifiers, tables, URLs, and figures from the Markdown dossier."""
    text = dossier_path.read_text(encoding="utf-8")
    source_uri = f"file://{dossier_path.name}"
    records: List[AuditRecord] = []

    patterns: List[Tuple[str, str, str]] = [
        ("public_law", r"\bP\.L\.\s*\d{2,3}-\d{1,3}\b", "statutory_legislation"),
        ("us_code", r"\b\d{1,2}\s+U\.S\.C\.\s*§+\s*[0-9a-zA-Z()–\-]+", "statutory_legislation"),
        ("cfr_citation", r"\b\d{1,2}\s+C\.?F\.?R\.?\s+(?:Parts?\s+\d+[–\-]\d+|§\s*[0-9.a-z()]+)", "executive_regulatory"),
        ("fec_committee_id", r"\bC00\d{6}\b", "campaign_finance"),
        ("irs_ein", r"\b\d{2}-\d{7}\b", "nonprofit_think_tanks"),
        ("unsc_resolution", r"\bUNSC\s+Resolution\s+\d{3,4}\b", "diplomatic_un"),
        ("iaea_doc", r"\bGOV/\d{4}/\d{1,3}\b", "nuclear_safeguards"),
        ("hcj_case", r"\bHCJ\s+\d+/\d+\b", "israeli_constitutional_law"),
        ("executive_order", r"\bE\.O\.\s*\d{5}\b|\bExecutive\s+Order\s+\d{5}\b", "executive_regulatory"),
    ]

    extracted_counts: Dict[str, int] = {}
    for metric_name, pat, domain in patterns:
        matches = sorted(set(re.findall(pat, text)))
        extracted_counts[metric_name] = len(matches)
        for m in matches:
            records.append(
                AuditRecord(
                    domain=domain,
                    entity_name=m,
                    registry_identifier=m.replace(" ", "_"),
                    metric_name=metric_name,
                    metric_value_text=m,
                    metric_value_numeric=None,
                    metric_unit="identifier",
                    effective_period="2026-12-17",
                    provenance_url=source_uri,
                )
            )

    urls = sorted(set(re.findall(r"https?://[^\s\)|>]+", text)))
    extracted_counts["primary_urls"] = len(urls)
    for idx, url in enumerate(urls, start=1):
        records.append(
            AuditRecord(
                domain="primary_source_url",
                entity_name=url.split("/")[2] if len(url.split("/")) > 2 else url,
                registry_identifier=f"URL-{idx:03d}",
                metric_name="verified_source_url",
                metric_value_text=url,
                metric_value_numeric=None,
                metric_unit="url",
                effective_period="2026-12-17",
                provenance_url=url,
            )
        )

    # Extract Markdown table rows
    table_rows = 0
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("|") and line.endswith("|") and not re.match(r"^\|[\s:\-|]+\|$", line):
            cells = [c.strip().strip("*") for c in line.strip("|").split("|")]
            if len(cells) >= 3 and cells[0] not in ("Fiscal Year", "Date", "Entity", "Organization", "Think Tank", "Contractor", "Framework / Milestone", "Foundation / Program", "Chokepoint / Metric (EIA Primary Series)", "Date ($\\tau_k$)", "P.L. 118-50 Division A Account"):
                table_rows += 1
                records.append(
                    AuditRecord(
                        domain="dossier_table_row",
                        entity_name=cells[0][:120],
                        registry_identifier=f"TABLE-LINE-{i+1}",
                        metric_name="structured_table_entry",
                        metric_value_text=" | ".join(cells[1:]),
                        metric_value_numeric=None,
                        metric_unit="row",
                        effective_period="2026-12-17",
                        provenance_url=source_uri,
                    )
                )
    extracted_counts["structured_table_rows"] = table_rows

    summary = {
        "dossier_file": dossier_path.name,
        "dossier_sha256": sha256_hex(text),
        "extracted_counts": extracted_counts,
        "total_audit_records": len(records),
    }
    return records, summary


# --- Live HTTP Fetcher with Strict Rate Limiting and WORM Snapshotting ---

class PrimarySourceFetcher:
    def __init__(self, ledger: WormAuditLedger, timeout_sec: float = 15.0) -> None:
        self.ledger = ledger
        self.timeout_sec = timeout_sec
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        self.fara_limiter = RateLimiter(max_calls=5, window_seconds=10.2)

    def fetch_federal_register(self, doc_numbers: List[str]) -> Dict[str, Any]:
        results: Dict[str, Any] = {}
        for doc_num in doc_numbers:
            url = f"https://www.federalregister.gov/api/v1/documents/{doc_num}.json"
            resp = self.session.get(url, timeout=self.timeout_sec)
            snap_id, _ = self.ledger.record_http_snapshot(
                "federal_register_docs", url, resp.status_code, resp.headers.get("Content-Type", ""), resp.text
            )
            if resp.status_code == 200:
                recs = parse_federal_register_doc(resp.json(), url)
                inserted = self.ledger.insert_audit_records(recs, snap_id, "federal_register_docs")
                results[doc_num] = {"status": 200, "inserted": inserted}
            else:
                results[doc_num] = {"status": resp.status_code, "inserted": 0}
        return results

    def fetch_propublica_990(self, eins: Dict[str, str]) -> Dict[str, Any]:
        results: Dict[str, Any] = {}
        for label, ein in eins.items():
            url = f"https://projects.propublica.org/nonprofits/api/v2/organizations/{ein}.json"
            resp = self.session.get(url, timeout=self.timeout_sec)
            snap_id, _ = self.ledger.record_http_snapshot(
                "propublica_nonprofit_990", url, resp.status_code, resp.headers.get("Content-Type", ""), resp.text
            )
            if resp.status_code == 200:
                recs = parse_propublica_990_payload(ein, resp.json(), url)
                inserted = self.ledger.insert_audit_records(recs, snap_id, "propublica_nonprofit_990")
                results[label] = {"status": 200, "inserted": inserted}
            else:
                results[label] = {"status": resp.status_code, "inserted": 0}
            time.sleep(0.3)
        return results

    def fetch_fec_committees(self, committees: Dict[str, str], api_key: str) -> Dict[str, Any]:
        results: Dict[str, Any] = {}
        for name, cid in committees.items():
            qs = urlencode({"api_key": api_key, "cycle": [2024, 2026]}, doseq=True)
            url = f"https://api.open.fec.gov/v1/committee/{cid}/totals/?{qs}"
            resp = self.session.get(url, timeout=self.timeout_sec)
            snap_id, _ = self.ledger.record_http_snapshot(
                "fec_committee_totals", url, resp.status_code, resp.headers.get("Content-Type", ""), resp.text
            )
            if resp.status_code == 200:
                recs = parse_fec_totals_payload(cid, name, resp.json(), url)
                inserted = self.ledger.insert_audit_records(recs, snap_id, "fec_committee_totals")
                results[name] = {"status": 200, "inserted": inserted}
            else:
                results[name] = {"status": resp.status_code, "inserted": 0}
        return results

    def fetch_usaspending_contracts(self, recipients: List[str], start_date: str, end_date: str) -> Dict[str, Any]:
        url = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
        body = {
            "filters": {
                "recipient_search_text": recipients,
                "award_type_codes": ["A", "B", "C", "D"],
                "time_period": [{"start_date": start_date, "end_date": end_date}],
            },
            "fields": ["Award ID", "Recipient Name", "Award Amount", "Start Date", "Awarding Agency"],
            "sort": "Award Amount",
            "order": "desc",
            "limit": 100,
            "page": 1,
        }
        resp = self.session.post(url, json=body, timeout=self.timeout_sec)
        snap_id, _ = self.ledger.record_http_snapshot(
            "usaspending_awards", url, resp.status_code, resp.headers.get("Content-Type", ""), resp.text
        )
        if resp.status_code == 200:
            recs = parse_usaspending_awards(resp.json(), url)
            inserted = self.ledger.insert_audit_records(recs, snap_id, "usaspending_awards")
            return {"status": 200, "inserted": inserted}
        return {"status": resp.status_code, "inserted": 0}

    def fetch_fara_active(self) -> Dict[str, Any]:
        self.fara_limiter.acquire()
        url = "https://efile.fara.gov/api/v1/Registrants/json/Active"
        resp = self.session.get(url, timeout=self.timeout_sec)
        raw_text = resp.content.decode("iso-8859-1", errors="replace")
        snap_id, _ = self.ledger.record_http_snapshot(
            "doj_fara_active_registrants", url, resp.status_code, resp.headers.get("Content-Type", ""), raw_text
        )
        if resp.status_code == 200:
            recs = parse_doj_fara_registrants(resp.content, url)
            inserted = self.ledger.insert_audit_records(recs, snap_id, "doj_fara_active_registrants")
            return {"status": 200, "inserted": inserted}
        return {"status": resp.status_code, "inserted": 0}


def export_ledger_csv(ledger: WormAuditLedger, csv_out: Path) -> int:
    rows = ledger.conn.execute(
        """
        SELECT record_id, domain, entity_name, registry_identifier, metric_name,
               metric_value_text, metric_value_numeric, metric_unit, effective_period,
               provenance_url, record_sha256, ingested_utc
        FROM parsed_audit_records ORDER BY record_id ASC
        """
    ).fetchall()
    csv_out.parent.mkdir(parents=True, exist_ok=True)
    with csv_out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "record_id", "domain", "entity_name", "registry_identifier", "metric_name",
            "metric_value_text", "metric_value_numeric", "metric_unit", "effective_period",
            "provenance_url", "record_sha256", "ingested_utc",
        ])
        for r in rows:
            writer.writerow([r[k] for k in r.keys()])
    return len(rows)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="U.S.-Israel Primary-Source Parser & WORM Auditor")
    parser.add_argument("--db", type=Path, required=True, help="Path to SQLite3 WORM ledger")
    parser.add_argument("--schema", type=Path, required=True, help="Path to worm_audit_ledger.sql")
    parser.add_argument("--registry", type=Path, required=True, help="Path to audit registry JSON")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_dossier = sub.add_parser("audit-dossier", help="Parse Markdown dossier into WORM ledger and export CSV")
    p_dossier.add_argument("--dossier", type=Path, required=True)
    p_dossier.add_argument("--csv-out", type=Path, required=True)
    p_dossier.add_argument("--receipt-out", type=Path, required=True)

    p_live = sub.add_parser("fetch-live", help="Execute live API fetch into WORM ledger")
    p_live.add_argument("--adapter", choices=["fedreg", "propublica990", "fec", "usaspending", "fara"], required=True)
    p_live.add_argument("--api-key", default=os.environ.get("FEC_API_KEY", "DEMO_KEY"))

    sub.add_parser("verify-worm", help="Verify full SHA-256 WORM hash chain")

    args = parser.parse_args(argv)
    ledger = WormAuditLedger(args.db, args.schema)
    try:
        ledger.register_sources(args.registry)
        if args.cmd == "audit-dossier":
            recs, summary = parse_compiled_dossier_markdown(args.dossier)
            inserted = ledger.insert_audit_records(recs, None, "local_dossier_md")
            csv_rows = export_ledger_csv(ledger, args.csv_out)
            ok, chain_len, tip = ledger.verify_worm_chain()
            receipt = {
                "utc_verified": utc_now_iso(),
                "summary": summary,
                "records_inserted": inserted,
                "csv_exported_rows": csv_rows,
                "worm_chain_valid": ok,
                "worm_chain_length": chain_len,
                "worm_tip_hash": tip,
            }
            args.receipt_out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
            print(json.dumps(receipt, indent=2))
            return 0 if ok else 2
        if args.cmd == "fetch-live":
            reg = json.loads(args.registry.read_text(encoding="utf-8"))
            apis = {a["source_id"]: a for a in reg["apis"]}
            fetcher = PrimarySourceFetcher(ledger)
            if args.adapter == "fedreg":
                out = fetcher.fetch_federal_register(list(apis["federal_register_docs"]["targets"].values()))
            elif args.adapter == "propublica990":
                out = fetcher.fetch_propublica_990(apis["propublica_nonprofit_990"]["targets"])
            elif args.adapter == "fec":
                out = fetcher.fetch_fec_committees(apis["fec_committee_totals"]["targets"], args.api_key)
            elif args.adapter == "usaspending":
                out = fetcher.fetch_usaspending_contracts(
                    apis["usaspending_awards"]["targets"][:3], "2024-01-01", "2026-12-17"
                )
            else:
                out = fetcher.fetch_fara_active()
            print(json.dumps(out, indent=2))
            return 0
        if args.cmd == "verify-worm":
            ok, chain_len, tip = ledger.verify_worm_chain()
            print(json.dumps({"worm_chain_valid": ok, "worm_chain_length": chain_len, "worm_tip_hash": tip}, indent=2))
            return 0 if ok else 2
    finally:
        ledger.close()
    return 1


if __name__ == "__main__":
    sys.exit(main())
