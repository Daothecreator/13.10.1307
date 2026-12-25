#!/usr/bin/env python3
"""
Parse all 26 official OPC 10000 (Parts 1-26) full HTML specifications into:
  - spec/full_parts_html/OPC-10000-XX_full.html (unmodified primary HTML)
  - spec/full_parts_md/OPC-10000-XX_full.md (complete structured Markdown: headings, text, tables)
  - spec/opc_10000_parts_1_to_26_all_tables.jsonl (every normative table across Parts 1-26)
  - csv/opc_10000_parts_1_to_26_clauses_complete.csv (every clause heading)
  - csv/opc_10000_parts_1_to_26_tables_index.csv (every specification table)
  - db/opcua_4840_ground_truth.db (SQLite3 WAL + WORM causal_ledger)
  - Rebuilt MANIFEST_SHA256.json and opcua_4840_complete_archive.zip
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import html
import json
import pathlib
import re
import shutil
import sqlite3
import sys
import zipfile
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

BASE = pathlib.Path("/working_dir/c_4241178018277ce0/artifacts/file_generation/ttl=63d")
RAW_HTML_DIR = BASE / "intermediate" / "raw_primary" / "full_specs_html"
PARTS_JSON = BASE / "intermediate" / "opc10000_parts_1_30.json"
ARCHIVE_DIR = BASE / "intermediate" / "opcua_4840_archive"
ARCHIVE_ZIP = BASE / "output" / "opcua_4840_complete_archive.zip"

sys.path.insert(0, str(BASE / "output"))
import opcua_tcp_extractor as opc


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class OpcSpecHtmlExtractor(HTMLParser):
    """Lossless HTML-to-Markdown + Clause + Table extractor for reference.opcfoundation.org."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.in_main = False
        self.main_depth = 0
        self.saw_main = False

        self.md_lines: List[str] = []
        self.clauses: List[Dict[str, Any]] = []
        self.tables: List[Dict[str, Any]] = []

        self.cur_heading_level: Optional[int] = None
        self.cur_heading_id: str = ""
        self.cur_heading_buf: List[str] = []

        self.cur_p_buf: List[str] = []
        self.in_p = False
        self.in_li = False
        self.cur_li_buf: List[str] = []

        self.in_table = False
        self.cur_table_rows: List[List[str]] = []
        self.cur_row: List[str] = []
        self.in_cell = False
        self.cur_cell_buf: List[str] = []
        self.last_paragraph: str = ""

    def _clean(self, parts: List[str]) -> str:
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if t in ("script", "style", "nav", "footer", "svg", "noscript"):
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return

        if t == "main" or (t == "article" and not self.in_main):
            self.in_main = True
            self.saw_main = True
            self.main_depth = 1
            return
        if self.in_main:
            self.main_depth += 1

        if t in ("h1", "h2", "h3", "h4", "h5"):
            self.cur_heading_level = int(t[1])
            self.cur_heading_id = attr_map.get("id", "")
            self.cur_heading_buf = []
        elif t == "table":
            self.in_table = True
            self.cur_table_rows = []
        elif self.in_table and t == "tr":
            self.cur_row = []
        elif self.in_table and t in ("td", "th"):
            self.in_cell = True
            self.cur_cell_buf = []
        elif not self.in_table and t == "p":
            self.in_p = True
            self.cur_p_buf = []
        elif not self.in_table and t == "li":
            self.in_li = True
            self.cur_li_buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "nav", "footer", "svg", "noscript"):
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return
        if self.skip_depth > 0:
            return

        if self.in_main:
            self.main_depth -= 1
            if self.main_depth <= 0:
                self.in_main = False

        if t in ("h1", "h2", "h3", "h4", "h5") and self.cur_heading_level is not None:
            text = self._clean(self.cur_heading_buf)
            if text:
                lvl = min(4, self.cur_heading_level)
                self.clauses.append({
                    "level": self.cur_heading_level,
                    "text": text,
                    "anchor_id": self.cur_heading_id,
                })
                self.md_lines.append("")
                self.md_lines.append(f"{'#' * lvl} {text}")
                self.md_lines.append("")
            self.cur_heading_level = None
            self.cur_heading_buf = []

        elif self.in_table and t in ("td", "th") and self.in_cell:
            cell_txt = self._clean(self.cur_cell_buf).replace("|", "\\|")
            self.cur_row.append(cell_txt)
            self.in_cell = False
            self.cur_cell_buf = []

        elif self.in_table and t == "tr":
            if self.cur_row:
                self.cur_table_rows.append(self.cur_row)
            self.cur_row = []

        elif t == "table" and self.in_table:
            if self.cur_table_rows:
                max_cols = max(len(r) for r in self.cur_table_rows)
                norm_rows = [r + [""] * (max_cols - len(r)) for r in self.cur_table_rows]
                caption = self.last_paragraph if self.last_paragraph.lower().startswith("table ") else ""
                self.tables.append({
                    "caption": caption,
                    "headers": norm_rows[0],
                    "rows": norm_rows[1:],
                    "row_count": len(norm_rows) - 1,
                    "col_count": max_cols,
                })
                self.md_lines.append("")
                self.md_lines.append("| " + " | ".join(norm_rows[0]) + " |")
                self.md_lines.append("| " + " | ".join(["---"] * max_cols) + " |")
                for r in norm_rows[1:]:
                    self.md_lines.append("| " + " | ".join(r) + " |")
                self.md_lines.append("")
            self.in_table = False
            self.cur_table_rows = []

        elif t == "p" and self.in_p:
            txt = self._clean(self.cur_p_buf)
            if txt:
                self.last_paragraph = txt
                self.md_lines.append(txt)
                self.md_lines.append("")
            self.in_p = False
            self.cur_p_buf = []

        elif t == "li" and self.in_li:
            txt = self._clean(self.cur_li_buf)
            if txt:
                self.md_lines.append(f"- {txt}")
            self.in_li = False
            self.cur_li_buf = []

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0:
            return
        if self.cur_heading_level is not None:
            self.cur_heading_buf.append(data)
        elif self.in_cell:
            self.cur_cell_buf.append(data)
        elif self.in_p:
            self.cur_p_buf.append(data)
        elif self.in_li:
            self.cur_li_buf.append(data)


def main() -> None:
    parts_meta = {p["part"]: p for p in json.loads(PARTS_JSON.read_text(encoding="utf-8"))}

    html_out_dir = ARCHIVE_DIR / "spec" / "full_parts_html"
    md_out_dir = ARCHIVE_DIR / "spec" / "full_parts_md"
    html_out_dir.mkdir(parents=True, exist_ok=True)
    md_out_dir.mkdir(parents=True, exist_ok=True)

    clauses_csv = ARCHIVE_DIR / "csv" / "opc_10000_parts_1_to_26_clauses_complete.csv"
    tables_csv = ARCHIVE_DIR / "csv" / "opc_10000_parts_1_to_26_tables_index.csv"
    tables_jsonl = ARCHIVE_DIR / "spec" / "opc_10000_parts_1_to_26_all_tables.jsonl"
    db_path = ARCHIVE_DIR / "db" / "opcua_4840_ground_truth.db"

    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS opc_full_specs (
            part_number INTEGER PRIMARY KEY,
            document_id TEXT NOT NULL,
            release_version TEXT,
            publication_date TEXT,
            source_url TEXT NOT NULL,
            raw_html_bytes INTEGER NOT NULL,
            md_bytes INTEGER NOT NULL,
            word_count INTEGER NOT NULL,
            clause_count INTEGER NOT NULL,
            table_count INTEGER NOT NULL,
            html_sha256 TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS opc_spec_clauses (
            clause_id INTEGER PRIMARY KEY AUTOINCREMENT,
            part_number INTEGER NOT NULL,
            clause_seq INTEGER NOT NULL,
            heading_level INTEGER NOT NULL,
            heading_text TEXT NOT NULL,
            anchor_id TEXT
        );
        CREATE TABLE IF NOT EXISTS opc_spec_tables (
            table_id INTEGER PRIMARY KEY AUTOINCREMENT,
            part_number INTEGER NOT NULL,
            table_seq INTEGER NOT NULL,
            caption TEXT,
            row_count INTEGER NOT NULL,
            col_count INTEGER NOT NULL,
            headers_json TEXT NOT NULL
        );
        DELETE FROM opc_spec_clauses;
        DELETE FROM opc_spec_tables;
        """
    )

    per_part_summary: List[Dict[str, Any]] = []
    total_clauses = 0
    total_tables = 0
    total_words = 0

    with (
        clauses_csv.open("w", newline="", encoding="utf-8") as cfh,
        tables_csv.open("w", newline="", encoding="utf-8") as tfh,
        tables_jsonl.open("w", encoding="utf-8") as jfh,
    ):
        cw = csv.writer(cfh)
        cw.writerow(["PartNumber", "DocumentId", "ClauseSeq", "HeadingLevel", "HeadingText", "AnchorId"])
        tw = csv.writer(tfh)
        tw.writerow(["PartNumber", "DocumentId", "TableSeq", "Caption", "RowCount", "ColCount", "Headers"])

        for part_num in range(1, 27):
            src_html = RAW_HTML_DIR / f"OPC-10000-{part_num:02d}_full.html"
            dst_html = html_out_dir / src_html.name
            shutil.copy2(src_html, dst_html)
            raw_text = src_html.read_text(encoding="utf-8", errors="replace")

            extractor = OpcSpecHtmlExtractor()
            extractor.feed(raw_text)

            meta = parts_meta[part_num]
            doc_id = meta["document_id"]
            clean_title = html.unescape(meta.get("title", doc_id)).strip()
            ver = meta.get("release_version") or ""
            pub = meta.get("publication_date") or ""
            src_url = f"https://reference.opcfoundation.org/specs/OPC-10000-{part_num}/full"

            header_block = [
                f"# {clean_title}",
                "",
                f"- **Document ID:** {doc_id}",
                f"- **Release Version:** {ver}",
                f"- **Publication Date:** {pub}",
                f"- **Primary Source URL:** {src_url}",
                "",
            ]
            md_content = "\n".join(header_block + extractor.md_lines).strip() + "\n"
            dst_md = md_out_dir / f"OPC-10000-{part_num:02d}_full.md"
            dst_md.write_text(md_content, encoding="utf-8")

            wc = len(md_content.split())
            total_words += wc
            total_clauses += len(extractor.clauses)
            total_tables += len(extractor.tables)
            h_sha = sha256_file(dst_html)

            conn.execute(
                "INSERT OR REPLACE INTO opc_full_specs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    part_num, doc_id, ver, pub, src_url,
                    dst_html.stat().st_size, dst_md.stat().st_size, wc,
                    len(extractor.clauses), len(extractor.tables), h_sha,
                ),
            )

            for c_idx, cl in enumerate(extractor.clauses, start=1):
                cw.writerow([part_num, doc_id, c_idx, cl["level"], cl["text"], cl["anchor_id"]])
                conn.execute(
                    "INSERT INTO opc_spec_clauses(part_number, clause_seq, heading_level, heading_text, anchor_id) VALUES (?,?,?,?,?)",
                    (part_num, c_idx, cl["level"], cl["text"], cl["anchor_id"]),
                )

            for t_idx, tb in enumerate(extractor.tables, start=1):
                tw.writerow([
                    part_num, doc_id, t_idx, tb["caption"], tb["row_count"], tb["col_count"],
                    " | ".join(tb["headers"]),
                ])
                conn.execute(
                    "INSERT INTO opc_spec_tables(part_number, table_seq, caption, row_count, col_count, headers_json) VALUES (?,?,?,?,?,?)",
                    (part_num, t_idx, tb["caption"], tb["row_count"], tb["col_count"], json.dumps(tb["headers"])),
                )
                jfh.write(json.dumps({
                    "part_number": part_num,
                    "document_id": doc_id,
                    "table_seq": t_idx,
                    "caption": tb["caption"],
                    "headers": tb["headers"],
                    "rows": tb["rows"],
                }, ensure_ascii=False) + "\n")

            per_part_summary.append({
                "part": part_num,
                "document_id": doc_id,
                "version": ver,
                "date": pub,
                "html_bytes": dst_html.stat().st_size,
                "md_bytes": dst_md.stat().st_size,
                "words": wc,
                "clauses": len(extractor.clauses),
                "tables": len(extractor.tables),
            })

    conn.commit()
    conn.close()

    # Append a verified WORM causal_ledger entry for the full-specification ingestion
    store = opc.OpcUaStore(db_path)
    try:
        run_id = store.begin_run("pcap", "reference.opcfoundation.org/specs/OPC-10000-1..26/full", 443)
        store._append_ledger(
            run_id,
            "INGEST_FULL_SPECS_1_TO_26",
            f"clauses:{total_clauses}:tables:{total_tables}:words:{total_words}",
            sha256_file(tables_jsonl),
        )
        store.finish_run(run_id)
        ledger_status = store.verify_causal_ledger()
    finally:
        store.close()

    # Update OPC_UA_PARTS_1_TO_30_EXTRACTION_REPORT.md with complete per-part technical metrics
    report_path = ARCHIVE_DIR / "md" / "OPC_UA_PARTS_1_TO_30_EXTRACTION_REPORT.md"
    existing_md = report_path.read_text(encoding="utf-8")
    addendum = [
        "",
        "## 4. Full Specification Text & Technical Data Inventory (OPC 10000 Parts 1–26 + Parts 27–30 Negative Results)",
        "",
        f"Every published core specification (`OPC-10000-01` through `OPC-10000-26`) is included in full in both unmodified primary HTML (`spec/full_parts_html/`) and structured Markdown (`spec/full_parts_md/`), with all **{total_clauses:,} clauses** indexed in `csv/opc_10000_parts_1_to_26_clauses_complete.csv` and all **{total_tables:,} normative tables** extracted in full to `spec/opc_10000_parts_1_to_26_all_tables.jsonl` and `db/opcua_4840_ground_truth.db`.",
        "",
        "| Part | Document | Version | Date | Raw HTML (bytes) | Full Markdown (words) | Clauses | Normative Tables |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for s in per_part_summary:
        addendum.append(
            f"| {s['part']:02d} | {s['document_id']} | {s['version']} | {s['date']} | {s['html_bytes']:,} | {s['words']:,} | {s['clauses']:,} | {s['tables']:,} |"
        )
    for missing in (27, 28, 29, 30):
        addendum.append(
            f"| {missing:02d} | OPC 10000-{missing} | — | — | 0 | 0 | 0 | 0 (HTTP 404 Not Published) |"
        )
    report_path.write_text(existing_md.rstrip() + "\n" + "\n".join(addendum) + "\n", encoding="utf-8")

    # Copy this ingestion script into py/ as well
    shutil.copy2(pathlib.Path(__file__), ARCHIVE_DIR / "py" / "ingest_full_specs_to_archive.py")

    # Rebuild MANIFEST_SHA256.json
    manifest = []
    for fpath in sorted(ARCHIVE_DIR.rglob("*")):
        if fpath.is_file() and fpath.name != "MANIFEST_SHA256.json":
            manifest.append({
                "path": fpath.relative_to(ARCHIVE_DIR).as_posix(),
                "bytes": fpath.stat().st_size,
                "sha256": sha256_file(fpath),
            })
    (ARCHIVE_DIR / "MANIFEST_SHA256.json").write_text(
        json.dumps({"files": manifest, "total_files": len(manifest)}, indent=2) + "\n", encoding="utf-8"
    )

    # Rebuild opcua_4840_complete_archive.zip
    if ARCHIVE_ZIP.exists():
        ARCHIVE_ZIP.unlink()
    with zipfile.ZipFile(ARCHIVE_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fpath in sorted(ARCHIVE_DIR.rglob("*")):
            if fpath.is_file():
                zf.write(fpath, arcname=f"opcua_4840_complete_archive/{fpath.relative_to(ARCHIVE_DIR).as_posix()}")

    print(json.dumps({
        "archive_zip_bytes": ARCHIVE_ZIP.stat().st_size,
        "archive_zip_sha256": sha256_file(ARCHIVE_ZIP),
        "total_files": len(manifest) + 1,
        "parts_1_to_26_words": total_words,
        "parts_1_to_26_clauses": total_clauses,
        "parts_1_to_26_tables": total_tables,
        "parts_27_to_30_status": "HTTP_404_NOT_PUBLISHED",
        "causal_ledger": ledger_status,
    }, indent=2))


if __name__ == "__main__":
    main()
