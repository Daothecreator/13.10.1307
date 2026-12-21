#!/usr/bin/env python3
"""Deterministic unit and integration test suite for us_israel_audit_parser.py and worm_audit_ledger.sql."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import us_israel_audit_parser as parser

OUT_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = OUT_DIR / "worm_audit_ledger.sql"
REGISTRY_PATH = OUT_DIR / "us_israel_primary_source_audit_registry_2026.json"
DOSSIER_PATH = OUT_DIR / "us_israel_bilateral_architecture_causal_dossier_2026.md"


class TestWormAuditSuite(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_worm.db"
        self.ledger = parser.WormAuditLedger(self.db_path, SCHEMA_PATH)
        self.ledger.register_sources(REGISTRY_PATH)

    def tearDown(self) -> None:
        self.ledger.close()
        self.tmp.cleanup()

    def test_worm_immutability_triggers_enforce_sqlstate_55000(self) -> None:
        snap_id, _ = self.ledger.record_http_snapshot(
            "federal_register_docs",
            "https://www.federalregister.gov/api/v1/documents/2025-02504.json",
            200,
            "application/json",
            '{"document_number":"2025-02504"}',
        )
        self.assertGreater(snap_id, 0)

        with self.assertRaises(sqlite3.IntegrityError) as ctx_upd:
            self.ledger.conn.execute(
                "UPDATE worm_chain_ledger SET event_type = 'TAMPERED' WHERE seq_id = 1"
            )
        self.assertIn("SQLSTATE 55000", str(ctx_upd.exception))

        with self.assertRaises(sqlite3.IntegrityError) as ctx_del:
            self.ledger.conn.execute("DELETE FROM worm_chain_ledger WHERE seq_id = 1")
        self.assertIn("SQLSTATE 55000", str(ctx_del.exception))

        with self.assertRaises(sqlite3.IntegrityError) as ctx_snap_del:
            self.ledger.conn.execute("DELETE FROM raw_http_snapshots WHERE snapshot_id = 1")
        self.assertIn("SQLSTATE 55000", str(ctx_snap_del.exception))

    def test_fec_lda_fara_usaspending_990_census_fedreg_parsers(self) -> None:
        fec_recs = parser.parse_fec_totals_payload(
            "C00799031",
            "United Democracy Project",
            {"results": [{"cycle": 2026, "receipts": 113921036.63, "disbursements": 99260641.87}]},
            "https://api.open.fec.gov/v1/committee/C00799031/totals/",
        )
        self.assertEqual(len(fec_recs), 2)
        self.assertAlmostEqual(fec_recs[0].metric_value_numeric or 0.0, 113921036.63)

        lda_recs = parser.parse_senate_lda_payload(
            {
                "results": [
                    {
                        "registrant": {"id": 2718, "name": "AIPAC"},
                        "filing_year": 2025,
                        "filing_period": "Q4",
                        "expenses": "940000.00",
                    }
                ]
            },
            "https://lda.senate.gov/api/v1/filings/",
        )
        self.assertEqual(len(lda_recs), 1)
        self.assertEqual(lda_recs[0].registry_identifier, "LDA-2718")

        fara_raw = json.dumps(
            {"REGISTRANTS": {"ROW": [{"Registration_Number": "7732", "Name": "Sample Registrant", "Registration_Date": "08/07/2026"}]}}
        ).encode("iso-8859-1")
        fara_recs = parser.parse_doj_fara_registrants(
            fara_raw, "https://efile.fara.gov/api/v1/Registrants/json/Active"
        )
        self.assertEqual(fara_recs[0].registry_identifier, "FARA-7732")

        usa_recs = parser.parse_usaspending_awards(
            {"results": [{"Award ID": "W31P4Q26C0001", "Recipient Name": "R2S JV", "Award Amount": 1250000000, "Start Date": "2025-11-21"}]},
            "https://api.usaspending.gov/api/v2/search/spending_by_award/",
        )
        self.assertEqual(usa_recs[0].metric_value_numeric, 1250000000.0)

        pp_recs = parser.parse_propublica_990_payload(
            "135563393",
            {"organization": {"name": "American Jewish Committee"}, "filings_with_data": [{"tax_prd": 202512, "totrevenue": 108387160}]},
            "https://projects.propublica.org/nonprofits/api/v2/organizations/135563393.json",
        )
        self.assertEqual(pp_recs[0].metric_value_numeric, 108387160.0)

        census_recs = parser.parse_census_trade_rows(
            [["CTY_CODE", "E_COMMODITY", "ALL_VAL_YR", "time"], ["5081", "85", "2000000000", "2025-12"]],
            "exports",
            "https://api.census.gov/data/timeseries/intltrade/exports/hs",
        )
        self.assertEqual(census_recs[0].registry_identifier, "CENSUS-CTY-5081-HS-85")

        fr_recs = parser.parse_federal_register_doc(
            {"document_number": "2025-02504", "title": "Executive Order 14199", "publication_date": "2025-02-10", "citation": "90 FR 9275"},
            "https://www.federalregister.gov/api/v1/documents/2025-02504.json",
        )
        self.assertEqual(fr_recs[0].metric_value_text, "90 FR 9275")

    def test_compiled_dossier_extraction_and_worm_chain(self) -> None:
        self.assertTrue(DOSSIER_PATH.exists(), "Compiled dossier Markdown must exist")
        recs, summary = parser.parse_compiled_dossier_markdown(DOSSIER_PATH)
        self.assertGreater(len(recs), 100)
        inserted = self.ledger.insert_audit_records(recs, None, "local_dossier_md")
        self.assertEqual(inserted, len(recs))
        ok, chain_len, tip = self.ledger.verify_worm_chain()
        self.assertTrue(ok)
        self.assertGreaterEqual(chain_len, 1)
        self.assertEqual(len(tip), 64)
        self.assertGreater(summary["extracted_counts"]["public_law"], 5)
        self.assertGreater(summary["extracted_counts"]["primary_urls"], 20)


if __name__ == "__main__":
    unittest.main(verbosity=2)
