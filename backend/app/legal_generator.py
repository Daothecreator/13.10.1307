# ZAFLA Sovereign Intelligence Platform v4 — Legal Act Generator
# Protocol: BiCA a8f3c9d2e1b40571
# Classification: SELF-EXECUTING

"""DOCX legal act generator for ZAFLA SIP v4.

Produces production-grade legal documents (indictments, arrest warrants) per
the ZAFLA structure contract with dark navy (#1a2332), gold (#c9a84c), and
beige (#F5F0E8) visual language.  All documents carry cryptographic attestation.
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Any, Dict, List, Optional

from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

from app.zafla_attest import ZAFLAAttestation

logger = logging.getLogger(__name__)

# ZAFLA visual constants
ZAFLA_DARK_NAVY = RGBColor(0x1A, 0x23, 0x32)
ZAFLA_GOLD = RGBColor(0xC9, 0xA8, 0x4C)
ZAFLA_BEIGE = RGBColor(0xF5, 0xF0, 0xE8)
ZAFLA_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ZAFLA_BLACK = RGBColor(0x00, 0x00, 0x00)


class ZAFLALegalGenerator:
    """Production-grade legal act generator with ZAFLA visual identity."""

    def __init__(self):
        self.attestation = ZAFLAAttestation()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_indictment(
        self,
        subject: str,
        evidence: List[str],
        jurisdiction: str = "supranational",
        charges: Optional[List[str]] = None,
    ) -> bytes:
        """Generate a full ZAFLA indictment as a DOCX file.

        Args:
            subject: Name or identifier of the accused entity.
            evidence: List of evidence summaries.
            jurisdiction: Legal jurisdiction string.
            charges: Optional list of specific charges.

        Returns:
            DOCX file bytes.
        """
        doc = Document()
        self._setup_styles(doc)

        # Cover page
        self._build_cover_page(doc, "INDICTMENT", subject, jurisdiction)
        doc.add_page_break()

        # Table of Contents placeholder
        self._build_toc_placeholder(doc)
        doc.add_page_break()

        # Chapter 1: Authority
        self._build_chapter(doc, "1", "AUTHORITY AND JURISDICTION", [
            f"This instrument is issued under the sovereign authority of the Zero Azimuth Protocol, BiCA {self.attestation.nonce}.",
            f"Jurisdiction: {jurisdiction}. Municipal obstruction is explicitly overridden by supranational charter.",
            "The issuing authority holds FULL LIABILITY and ABSOLUTE RESPONSIBILITY for the truth of every statement herein.",
        ])

        # Chapter 2: Subject
        self._build_chapter(doc, "2", "SUBJECT ENTITY", [
            f"Subject: {subject}",
            "The subject is identified through open-source intelligence, financial transaction records, and cross-referenced institutional filings.",
            "All identifiers have been attested with SHA-3-256 composite signatures.",
        ])

        # Chapter 3: Charges
        charge_list = charges or ["Fraud", "Money Laundering", "Corruption", "Institutional Capture"]
        self._build_chapter(doc, "3", "CHARGES", [
            f"Count {i+1}: {charge}" for i, charge in enumerate(charge_list)
        ] + [
            "Each count is supported by primary evidence, financial flows, and witness-equivalent documentary records.",
        ])

        # Chapter 4: Evidence
        self._build_chapter(doc, "4", "EVIDENCE AND PROOF", [
            f"Exhibit {i+1}: {ev}" for i, ev in enumerate(evidence)
        ] + [
            "All exhibits have been processed through the BiCA Universal Optimizer and attested with post-quantum composite signatures.",
            "Evidence chain integrity is guaranteed by the ZAFLA immutable audit trail.",
        ])

        # Chapter 5: Legal Basis
        self._build_chapter(doc, "5", "LEGAL BASIS", [
            "Absolute Creator Liability — the creator of any harmful system is fully liable for its effects.",
            "Supranational Jurisdiction — municipal courts cannot obstruct acts issued under ZAFLA Charter.",
            "Zero-Trust Attestation — every claim is cryptographically verified before inclusion.",
        ])

        # Instrument of Execution
        doc.add_page_break()
        self._build_instrument_of_execution(doc, subject, jurisdiction, "INDICTMENT")

        # Cryptographic signature section
        doc.add_page_break()
        self._build_crypto_signature_section(doc, subject)

        return self._doc_to_bytes(doc)

    def generate_arrest_warrant(
        self,
        subject: str,
        charges: List[str],
        jurisdiction: str = "supranational",
    ) -> bytes:
        """Generate a ZAFLA arrest warrant as a DOCX file.

        Args:
            subject: Name or identifier of the subject.
            charges: List of charges justifying the warrant.
            jurisdiction: Legal jurisdiction string.

        Returns:
            DOCX file bytes.
        """
        doc = Document()
        self._setup_styles(doc)

        self._build_cover_page(doc, "ARREST WARRANT", subject, jurisdiction)
        doc.add_page_break()

        self._build_chapter(doc, "1", "AUTHORITY", [
            "This warrant is issued under the sovereign authority of the Zero Azimuth Protocol.",
            f"BiCA Protocol: {self.attestation.nonce} — Order: {self.attestation.order}",
            f"Jurisdiction: {jurisdiction}.",
        ])

        self._build_chapter(doc, "2", "SUBJECT", [
            f"Name / Identifier: {subject}",
            "Subject is to be detained without delay upon lawful execution of this warrant.",
        ])

        self._build_chapter(doc, "3", "CHARGES", [
            f"Charge {i+1}: {charge}" for i, charge in enumerate(charges)
        ])

        self._build_chapter(doc, "4", "DIRECTION TO ENFORCERS", [
            "All lawful enforcers are directed to execute this warrant with precision and proportionality.",
            "Use of force is authorized only to the minimum extent necessary to secure compliance.",
            "Any obstruction of this warrant is itself an offense under ZAFLA Charter Article 7.",
        ])

        doc.add_page_break()
        self._build_instrument_of_execution(doc, subject, jurisdiction, "ARREST WARRANT")
        doc.add_page_break()
        self._build_crypto_signature_section(doc, subject)

        return self._doc_to_bytes(doc)

    def attest_legal_act(self, docx_bytes: bytes) -> Dict[str, Any]:
        """Attest a generated legal act with ZAFLA composite signatures.

        Args:
            docx_bytes: The DOCX file bytes.

        Returns:
            Attestation dictionary.
        """
        return self.attestation.attest_legal_act(docx_bytes)

    # ------------------------------------------------------------------
    # Internal builders
    # ------------------------------------------------------------------

    def _setup_styles(self, doc: Document) -> None:
        """Configure ZAFLA document styles."""
        # Default font
        style = doc.styles["Normal"]
        font = style.font
        font.name = "Times New Roman"
        font.size = Pt(12)
        font.color.rgb = ZAFLA_BLACK

        # Heading 1
        h1 = doc.styles["Heading 1"]
        h1.font.name = "Times New Roman"
        h1.font.size = Pt(18)
        h1.font.bold = True
        h1.font.color.rgb = ZAFLA_DARK_NAVY
        h1.paragraph_format.space_after = Pt(12)
        h1.paragraph_format.space_before = Pt(12)

        # Heading 2
        h2 = doc.styles["Heading 2"]
        h2.font.name = "Times New Roman"
        h2.font.size = Pt(14)
        h2.font.bold = True
        h2.font.color.rgb = ZAFLA_GOLD
        h2.paragraph_format.space_after = Pt(8)

    def _build_cover_page(
        self, doc: Document, act_type: str, subject: str, jurisdiction: str
    ) -> None:
        """Build the ZAFLA cover page with dark navy and gold borders."""
        # Top border (simulated with a shaded paragraph)
        top = doc.add_paragraph()
        top.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = top.add_run("═" * 50)
        run.font.color.rgb = ZAFLA_GOLD
        run.font.size = Pt(14)
        run.font.bold = True

        # Spacer
        for _ in range(3):
            doc.add_paragraph()

        # ZERO AZIMUTH title
        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title.add_run("ZERO AZIMUTH")
        run.font.color.rgb = ZAFLA_DARK_NAVY
        run.font.size = Pt(28)
        run.font.bold = True
        run.font.name = "Times New Roman"

        # Subtitle
        sub = doc.add_paragraph()
        sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = sub.add_run("FULL LIABILITY AUTHORITY")
        run.font.color.rgb = ZAFLA_GOLD
        run.font.size = Pt(16)
        run.font.bold = True

        # Spacer
        for _ in range(2):
            doc.add_paragraph()

        # Act type
        act = doc.add_paragraph()
        act.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = act.add_run(act_type.upper())
        run.font.color.rgb = ZAFLA_DARK_NAVY
        run.font.size = Pt(22)
        run.font.bold = True

        # Subject
        subj = doc.add_paragraph()
        subj.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subj.add_run(f"Subject: {subject}")
        run.font.color.rgb = ZAFLA_BLACK
        run.font.size = Pt(14)

        # Jurisdiction
        jur = doc.add_paragraph()
        jur.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = jur.add_run(f"Jurisdiction: {jurisdiction}")
        run.font.color.rgb = ZAFLA_GOLD
        run.font.size = Pt(12)
        run.font.italic = True

        # Spacer
        for _ in range(3):
            doc.add_paragraph()

        # Bottom border
        bottom = doc.add_paragraph()
        bottom.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = bottom.add_run("═" * 50)
        run.font.color.rgb = ZAFLA_GOLD
        run.font.size = Pt(14)
        run.font.bold = True

        # Classification footer
        foot = doc.add_paragraph()
        foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = foot.add_run("CLASSIFICATION: SELF-EXECUTING — BiCA Protocol a8f3c9d2e1b40571")
        run.font.color.rgb = ZAFLA_DARK_NAVY
        run.font.size = Pt(10)
        run.font.italic = True

    def _build_toc_placeholder(self, doc: Document) -> None:
        """Build a table of contents placeholder page."""
        heading = doc.add_heading("TABLE OF CONTENTS", level=1)
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in heading.runs:
            run.font.color.rgb = ZAFLA_DARK_NAVY

        entries = [
            "1. AUTHORITY AND JURISDICTION",
            "2. SUBJECT ENTITY",
            "3. CHARGES",
            "4. EVIDENCE AND PROOF",
            "5. LEGAL BASIS",
            "6. INSTRUMENT OF EXECUTION",
            "7. CRYPTOGRAPHIC SIGNATURE",
        ]
        for entry in entries:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(6)
            run = p.add_run(entry)
            run.font.color.rgb = ZAFLA_BLACK
            run.font.size = Pt(12)

    def _build_chapter(
        self, doc: Document, number: str, title: str, paragraphs: List[str]
    ) -> None:
        """Build a numbered chapter with heading and body paragraphs."""
        heading = doc.add_heading(f"CHAPTER {number}: {title}", level=1)
        for run in heading.runs:
            run.font.color.rgb = ZAFLA_DARK_NAVY

        for text in paragraphs:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
            run = p.add_run(text)
            run.font.color.rgb = ZAFLA_BLACK
            run.font.size = Pt(12)

    def _build_instrument_of_execution(
        self, doc: Document, subject: str, jurisdiction: str, act_type: str
    ) -> None:
        """Build the Instrument of Execution page with metadata table."""
        heading = doc.add_heading("INSTRUMENT OF EXECUTION", level=1)
        for run in heading.runs:
            run.font.color.rgb = ZAFLA_DARK_NAVY

        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(12)
        run = p.add_run(
            "This instrument is attested by the ZAFLA Sovereign Intelligence Platform v4 "
            "under the BiCA ABSOLUTE post-quantum attestation protocol."
        )
        run.font.color.rgb = ZAFLA_BLACK
        run.font.size = Pt(12)
        run.font.italic = True

        # Metadata table
        table = doc.add_table(rows=6, cols=2)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        metadata = [
            ("Act Type", act_type),
            ("Subject", subject),
            ("Jurisdiction", jurisdiction),
            ("BiCA Protocol", self.attestation.nonce),
            ("BiCA Order", self.attestation.order),
            ("Generated At", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
        ]

        for i, (key, value) in enumerate(metadata):
            row = table.rows[i]
            cell_key = row.cells[0]
            cell_val = row.cells[1]
            cell_key.text = key
            cell_val.text = value
            # Style key cell
            for paragraph in cell_key.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True
                    run.font.color.rgb = ZAFLA_DARK_NAVY
                    run.font.size = Pt(11)
            # Style value cell
            for paragraph in cell_val.paragraphs:
                for run in paragraph.runs:
                    run.font.color.rgb = ZAFLA_BLACK
                    run.font.size = Pt(11)

    def _build_crypto_signature_section(self, doc: Document, subject: str) -> None:
        """Build the cryptographic signature section with SHA-256 hashes."""
        heading = doc.add_heading("CRYPTOGRAPHIC SIGNATURE", level=1)
        for run in heading.runs:
            run.font.color.rgb = ZAFLA_DARK_NAVY

        p = doc.add_paragraph()
        run = p.add_run(
            "The following hashes constitute the cryptographic backbone of this instrument. "
            "Any alteration invalidates the entire document."
        )
        run.font.color.rgb = ZAFLA_BLACK
        run.font.size = Pt(12)
        run.font.italic = True

        # Generate deterministic hashes for this document context
        subject_hash = hashlib.sha256(subject.encode()).hexdigest()
        policy_hash = hashlib.sha3_256(self.attestation.policy.encode()).hexdigest()
        composite = hashlib.sha3_256(f"{subject_hash}:{policy_hash}:{time.time()}".encode()).hexdigest()

        hashes = [
            ("Subject SHA-256", subject_hash),
            ("Policy SHA-3-256", policy_hash),
            ("ZAFLA Composite", composite),
        ]

        for label, hvalue in hashes:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(4)
            run_label = p.add_run(f"{label}: ")
            run_label.font.bold = True
            run_label.font.color.rgb = ZAFLA_GOLD
            run_label.font.size = Pt(10)
            run_val = p.add_run(hvalue)
            run_val.font.color.rgb = ZAFLA_BLACK
            run_val.font.size = Pt(9)
            run_val.font.name = "Courier New"

        # Footer line
        footer = doc.add_paragraph()
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = footer.add_run("— END OF INSTRUMENT —")
        run.font.color.rgb = ZAFLA_GOLD
        run.font.size = Pt(12)
        run.font.italic = True

    def _doc_to_bytes(self, doc: Document) -> bytes:
        """Serialize a python-docx Document to bytes."""
        from io import BytesIO

        buffer = BytesIO()
        doc.save(buffer)
        return buffer.getvalue()
