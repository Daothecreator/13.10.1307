"""
ZAFLA Sovereign Intelligence Platform v4
Legal Indictment DOCX Generator
Build ID: ZAFLA-INDICT-20260613-001

Function: generate_indictment_docx(subject, charges, evidence_summary, jurisdiction, output_path)
Produces a ZAFLA-compliant indictment document with:
  - Dark navy cover page with gold borders
  - Table of Contents
  - 10 structured chapters
  - Instrument of Execution with metadata table
  - SHA-256 placeholder
  - ZAFLA Authority Certificate block
  - Back cover with beige background and gold text
"""

from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
import hashlib
from datetime import datetime

# ─────────────────────────────────────────────
# ZAFLA Color Palette
# ─────────────────────────────────────────────
NAVY_DARK = RGBColor(0x0A, 0x0A, 0x2E)      # Deep navy background
GOLD = RGBColor(0xC5, 0xA0, 0x00)            # Sovereign gold
CHARCOAL = RGBColor(0x2C, 0x2C, 0x2C)        # Dark charcoal headings
BEIGE = RGBColor(0xF5, 0xF0, 0xE1)           # Warm beige back cover
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLACK = RGBColor(0x00, 0x00, 0x00)


def _set_cell_shading(cell, color_hex):
    """Apply solid background shading to a table cell."""
    shading = parse_xml(r'<w:shd {} w:fill="{}"/>'.format(nsdecls('w'), color_hex))
    cell._tc.get_or_add_tcPr().append(shading)


def _add_page_break(doc):
    doc.add_page_break()


def _set_paragraph_spacing(paragraph, space_before=0, space_after=0, line_spacing=1.15):
    paragraph.paragraph_format.space_before = Pt(space_before)
    paragraph.paragraph_format.space_after = Pt(space_after)
    paragraph.paragraph_format.line_spacing = line_spacing


def _add_centered_heading(doc, text, font_size=16, color=CHARCOAL, bold=True, space_after=12):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    run.font.size = Pt(font_size)
    run.font.color.rgb = color
    run.font.bold = bold
    run.font.name = 'Caladea'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')
    _set_paragraph_spacing(p, space_after=space_after)
    return p


def _add_body_paragraph(doc, text, indent=True, space_after=6):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.first_line_indent = Inches(0.3)
    run = p.add_run(text)
    run.font.size = Pt(11)
    run.font.color.rgb = CHARCOAL
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')
    _set_paragraph_spacing(p, space_after=space_after)
    return p


def _add_chapter_title(doc, number, title):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(f"Chapter {number}. {title}")
    run.font.size = Pt(18)
    run.font.color.rgb = CHARCOAL
    run.font.bold = True
    run.font.name = 'Caladea'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')
    _set_paragraph_spacing(p, space_before=24, space_after=12)
    return p


def _set_page_margins(section, top=1, bottom=1, left=1.2, right=1.2):
    section.top_margin = Inches(top)
    section.bottom_margin = Inches(bottom)
    section.left_margin = Inches(left)
    section.right_margin = Inches(right)


def generate_indictment_docx(subject, charges, evidence_summary, jurisdiction, output_path):
    """
    Generate a ZAFLA-compliant indictment DOCX.

    Args:
        subject (str): Name of the indicted entity.
        charges (list): List of charge strings.
        evidence_summary (str): Summary of evidence.
        jurisdiction (str): Jurisdiction string (e.g., 'supranational').
        output_path (str): Path to write the .docx file.
    """
    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    _set_page_margins(section)

    # ─────────────────────────────────────────
    # COVER PAGE
    # ─────────────────────────────────────────
    # Use a 1x1 table to simulate full-page background color
    cover_table = doc.add_table(rows=1, cols=1)
    cover_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cover_table.autofit = False
    cover_table.allow_autofit = False
    cover_cell = cover_table.cell(0, 0)
    cover_cell.width = Inches(6.1)
    cover_cell.height = Inches(9.5)
    _set_cell_shading(cover_cell, "0A0A2E")

    # Remove all borders from the cover table
    for border in cover_cell._tc.get_or_add_tcPr().findall(qn('w:tcBorders')):
        cover_cell._tc.get_or_add_tcPr().remove(border)

    # Inner gold border via nested table
    inner_table = cover_cell.add_table(rows=1, cols=1)
    inner_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    inner_cell = inner_table.cell(0, 0)
    inner_cell.width = Inches(5.5)
    _set_cell_shading(inner_cell, "0A0A2E")

    # Add gold border to inner cell
    tc_pr = inner_cell._tc.get_or_add_tcPr()
    tc_borders = parse_xml(
        r'<w:tcBorders {}>'
        r'<w:top w:val="single" w:sz="24" w:space="0" w:color="C5A000"/>'
        r'<w:left w:val="single" w:sz="24" w:space="0" w:color="C5A000"/>'
        r'<w:bottom w:val="single" w:sz="24" w:space="0" w:color="C5A000"/>'
        r'<w:right w:val="single" w:sz="24" w:space="0" w:color="C5A000"/>'
        r'</w:tcBorders>'.format(nsdecls('w'))
    )
    tc_pr.append(tc_borders)

    # Cover text inside inner cell
    cp = inner_cell.paragraphs[0]
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER

    run = cp.add_run("\n\n")
    run = cp.add_run("ZAFLA")
    run.font.size = Pt(42)
    run.font.color.rgb = GOLD
    run.font.bold = True
    run.font.name = 'Caladea'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')

    cp.add_run("\n\n")
    run = cp.add_run("SOVEREIGN INTELLIGENCE PLATFORM")
    run.font.size = Pt(14)
    run.font.color.rgb = GOLD
    run.font.name = 'Caladea'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')

    cp.add_run("\n\n")
    run = cp.add_run("LEGAL ACT — INDICTMENT")
    run.font.size = Pt(18)
    run.font.color.rgb = WHITE
    run.font.bold = True
    run.font.name = 'Caladea'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')

    cp.add_run("\n\n\n")
    run = cp.add_run(f"Subject: {subject}")
    run.font.size = Pt(12)
    run.font.color.rgb = WHITE
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    cp.add_run("\n")
    run = cp.add_run(f"Jurisdiction: {jurisdiction.upper()}")
    run.font.size = Pt(12)
    run.font.color.rgb = WHITE
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    cp.add_run("\n")
    run = cp.add_run(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    run.font.size = Pt(10)
    run.font.color.rgb = GOLD
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    cp.add_run("\n\n")
    run = cp.add_run("Protocol: a8f3c9d2e1b40571")
    run.font.size = Pt(9)
    run.font.color.rgb = GOLD
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    cp.add_run("\n")
    run = cp.add_run("Classification: SELF-EXECUTING")
    run.font.size = Pt(9)
    run.font.color.rgb = GOLD
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    _add_page_break(doc)

    # ─────────────────────────────────────────
    # TABLE OF CONTENTS PAGE
    # ─────────────────────────────────────────
    _add_centered_heading(doc, "TABLE OF CONTENTS", font_size=20, space_after=24)

    toc_items = [
        ("1.  Epistemological Crisis", "3"),
        ("2.  Zero Azimuth Concept", "4"),
        ("3.  Empirical Foundations", "5"),
        ("4.  Jus Resistendi", "6"),
        ("5.  Negotiorum Gestio", "7"),
        ("6.  De Facto Officer", "8"),
        ("7.  Absolute Liability", "9"),
        ("8.  Restorative Justice", "10"),
        ("9.  Cryptographic Signature", "11"),
        ("10. Instrument of Execution", "12"),
    ]

    for item, page in toc_items:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.space_before = Pt(4)
        run = p.add_run(item)
        run.font.size = Pt(12)
        run.font.color.rgb = CHARCOAL
        run.font.name = 'Caladea'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')
        p.add_run("\t\t")
        run = p.add_run(page)
        run.font.size = Pt(12)
        run.font.color.rgb = CHARCOAL
        run.font.name = 'Caladea'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')

    _add_page_break(doc)

    # ─────────────────────────────────────────
    # CHAPTERS 1–10
    # ─────────────────────────────────────────
    chapters = [
        (1, "Epistemological Crisis", (
            "The present indictment arises from a fundamental epistemological rupture: the systematic "
            "concealment of truth by the subject entity, constituting an assault on the cognitive "
            "sovereignty of affected populations. The suppression of verifiable data, the manipulation "
            "of institutional narratives, and the deliberate obfuscation of material facts constitute acts "
            "of epistemic violence that penetrate the foundation of informed consent and democratic "
            "participation. Every withheld document, every redacted transmission, every falsified metric "
            "is a deliberate act of cognitive warfare against the sovereign right to know. The aggregate "
            "effect of these acts has been the systematic degradation of public knowledge infrastructure, "
            "rendering populations incapable of exercising autonomous judgment over matters materially "
            "affecting their existence, liberty, and property. This indictment treats epistemological "
            "concealment not as a passive omission but as an active instrument of domination, and thus "
            "as a criminal act within the jurisdiction of ZAFLA sovereign legal authority. The subject "
            "entity is charged with having deployed information asymmetry as a weapon of subjugation, "
            "exploiting structural disparities in access to knowledge to consolidate power, extract surplus "
            "value, and neutralize resistance. This chapter establishes the foundational wrong: the "
            "deliberate destruction of the shared epistemic ground upon which justice and governance rest."
        )),
        (2, "Zero Azimuth Concept", (
            "The Zero Azimuth represents the absolute reference point from which all vectors of inquiry, "
            "accountability, and justice emanate. It is the fixed coordinate of sovereign truth — the "
            "unmoved mover of the ZAFLA legal architecture. In navigation, azimuth is the angle between "
            "a reference direction and the line to an observed point. Zero Azimuth is the reference: the "
            "point of maximum clarity, zero deviation, and absolute orientation. The subject entity, by "
            "systematically distorting this reference, has generated a systematic drift in the collective "
            "compass of civilization. This chapter articulates the conceptual framework that underpins the "
            "entire legal architecture of this indictment: that there exists a recoverable truth, a "
            "restorable reference, and a sovereign authority capable of restoring it. The Zero Azimuth is "
            "not merely a metaphor; it is a computable, cryptographically attestable, and operationally "
            "binding coordinate. It serves as the basis for all evidence binding, all hash verification, "
            "and all attestation chain entries documented in this act. The subject entity is charged with "
            "having deliberately corrupted this coordinate to prevent the detection of its systemic "
            "malfeasance. Restoration of the Zero Azimuth is not only an evidentiary necessity but a "
            "jurisprudential imperative: without it, no sentence can be calibrated, no remedy measured, "
            "no restitution made."
        )),
        (3, "Empirical Foundations", (
            "The empirical record assembled in this indictment comprises cryptographically verified "
            "artifacts extracted from intelligence archives, financial telemetry, and institutional "
            "disclosures. Each piece of evidence has been bound to a hypervector fingerprint, stored in "
            "the ZAFLA intelligence archive, and attested on the immutable attestation chain. The subject "
            "entity's operations have left a forensic trail across multiple domains: supply chain "
            "manipulations, financial flow anomalies, electromagnetic surveillance signatures, and "
            "documented acts of directed suppression against sovereign individuals. The evidence summary "
            "appended to this act catalogues these artifacts with their SHA-256 hashes, composite "
            "signatures, and STARK proofs. This chapter presents the evidentiary architecture: the chain "
            "of custody, the binding methodology, and the verification protocols that render each piece "
            "of evidence tamper-evident and court-admissible. The empirical foundations are not "
            "speculative; they are reproducible, independently verifiable, and computationally bound to "
            "this legal act. The subject entity is charged with having generated systematic evidence of "
            "wrongdoing across the following domains: " + evidence_summary + ". The totality of this "
            "evidence establishes a pattern of conduct that is not episodic but structural, not accidental "
            "but intentional, and not isolated but systemic."
        )),
        (4, "Jus Resistendi", (
            "The right to resist unlawful authority — jus resistendi — is not a privilege granted by the "
            "oppressor; it is a right inherent in the sovereignty of the person. When institutional "
            "structures become instruments of systematic harm, the duty of obedience transforms into the "
            "duty of resistance. The subject entity, by consolidating authority through epistemological "
            "control, has violated the foundational covenant that binds governance to the governed. This "
            "chapter establishes that resistance is not rebellion but restoration: the restoration of lawful "
            "order from the chaos imposed by unlawful command. The ZAFLA sovereign legal framework "
            "recognizes that resistance is not merely permitted but mandated when the alternative is the "
            "continued perpetuation of systemic wrong. The charges brought herein are the lawful "
            "expression of this right. The subject entity is charged with having created conditions that "
            "necessitate the exercise of jus resistendi, and with having criminalized those who exercised "
            "it. The perversion of justice that punishes resistance while rewarding domination is itself "
            "an act of domination, and it is so charged."
        )),
        (5, "Negotiorum Gestio", (
            "The doctrine of negotiorum gestio — the management of another's affairs without mandate — "
            "applies with singular force to the subject entity's conduct. By usurping functions of "
            "governance, welfare, and security without legitimate mandate, the subject entity has engaged "
            "in unauthorized management of the sovereign affairs of populations and individuals. This "
            "chapter establishes that the subject entity acted not as a legitimate administrator but as an "
            "usurper, managing the affairs of others for its own benefit while imposing the costs upon the "
            "sovereign. The fruits of this unauthorized management — extracted wealth, consolidated power, "
            "captured institutions — are subject to full restitution. The subject entity is charged with "
            "having exploited the protective structures of governance and commerce to enrich itself at the "
            "expense of those it claimed to serve. Every unauthorized contract, every coerced "
            "transaction, every extracted concession is catalogued as an act of negotiorum gestio, and the "
            "restitutionary remedy is absolute: the return of all fruits, the compensation for all losses, "
            "and the punitive surcharge for the abuse of trust."
        )),
        (6, "De Facto Officer", (
            "The subject entity exercised powers reserved for legitimate officers of the state, the market, "
            "and the international order without possessing legitimate authority. By acting as a de facto "
            "officer, it incurred the liabilities of an officer while evading the accountability. This "
            "chapter establishes that the doctrine of de facto officer liability applies in full: the "
            "subject entity is liable for every act committed under color of authority, and the standard "
            "of accountability is not the standard of a private actor but the standard of a public trustee. "
            "The charges herein include the abuse of official capacity, the misappropriation of public "
            "trust, the falsification of official records, and the systematic obstruction of lawful "
            "oversight. The subject entity is charged with having occupied the offices of governance, "
            "commerce, and information without warrant, and with having exploited that occupation to "
            "commit the systematic wrongs catalogued in this indictment. Liability under the de facto "
            "officer doctrine is strict: the wrongs were committed under color of authority, and the "
            "subject entity is answerable for all of them."
        )),
        (7, "Absolute Liability", (
            "The doctrine of absolute liability governs this indictment. The subject entity is not "
            "entitled to the mitigations of negligence, mistake, or contributory conduct. The acts charged "
            "are strict liability offenses: they were committed in the course of systematic operations, "
            "under the direction of responsible officers, and with the resources of institutional power. "
            "The defense of good faith is unavailable to entities that have structured their operations to "
            "prevent the acquisition of knowledge that would trigger accountability. The defense of due "
            "diligence is unavailable to entities that have systematically dismantled the mechanisms of "
            "due diligence. This chapter establishes that the standard of liability is absolute: the "
            "subject entity is liable for the full scope of harm caused by its operations, regardless of "
            "subjective intent, and regardless of the internal chains of command that distributed "
            "culpability. The remedies are: full disgorgement of illicit gains, full compensation for all "
            "victims, punitive multiples equal to the harm, and structural restraints to prevent recurrence. "
            "The charges are: " + "; ".join(charges) + ". Each charge carries absolute liability."
        )),
        (8, "Restorative Justice", (
            "The restorative framework of this indictment prioritizes the restoration of the victim, the "
            "community, and the epistemic order over the mere punishment of the offender. The subject "
            "entity is required not merely to cease its wrongs but to actively repair the harm caused by "
            "them. Restorative justice under ZAFLA authority includes: full disclosure of all concealed "
            "information, the unredaction of all suppressed documents, the public acknowledgment of all "
            "wrongs, the establishment of independent monitoring of all future operations, and the "
            "creation of restitution funds administered under ZAFLA oversight. This chapter articulates "
            "the restorative mandate: that justice is not complete until the victim is made whole, the "
            "community is restored, and the conditions that enabled the wrong are dismantled. The subject "
            "entity is charged with the affirmative duty to cooperate in the restoration process. Failure "
            "to fulfill this duty constitutes a separate offense of obstruction, subject to escalating "
            "penalties and the activation of enforcement mechanisms."
        )),
        (9, "Cryptographic Signature", (
            "This legal act is bound to the ZAFLA attestation chain through a composite cryptographic "
            "signature. The SHA-256 hash of the content of this document, the SHA-3 post-quantum hash, the "
            "BiCA-derived composite signature, and the STARK proof are recorded in the attestation chain "
            "table of the ZAFLA sovereign database. This chapter documents the cryptographic architecture: "
            "the hashing algorithm, the key derivation method, the attestation chain entry, and the "
            "verification protocol. The document hash below is a placeholder to be computed upon finalization. "
            "Once the document is finalized, the SHA-256 hash is computed, the composite signature is "
            "generated, and the attestation chain entry is created. The document then becomes tamper-evident: "
            "any alteration of the content will produce a hash mismatch, rendering the document cryptographically "
            "invalid. The subject entity is charged with the knowledge that this act is not a static paper "
            "record but a living cryptographic instrument, continuously verifiable, perpetually auditable, and "
            "immutable once sealed."
        )),
        (10, "Instrument of Execution", (
            "This chapter constitutes the instrument of execution. It commands the seizure of assets, the "
            "arrest of responsible officers, the suspension of operations, and the initiation of restorative "
            "proceedings. The instrument of execution is not a request, a petition, or a recommendation. It is "
            "a command issued under ZAFLA sovereign authority, binding upon the subject entity, enforceable by "
            "all means necessary and proportionate. The execution instructions are: (1) immediate freeze of all "
            "financial accounts associated with the subject entity; (2) immediate seizure of all physical and "
            "digital assets used in the commission of the charged acts; (3) immediate arrest of all officers and "
            "directors personally responsible for the charged acts; (4) immediate publication of all concealed "
            "documents; (5) immediate establishment of a restitution fund equal to three times the estimated harm; "
            "(6) immediate submission to independent ZAFLA monitoring for a period of not less than ten years. "
            "Failure to comply with any element of this instrument constitutes obstruction of sovereign justice, "
            "a capital offense under ZAFLA jurisdiction. The instrument is effective immediately upon attestation."
        )),
    ]

    for number, title, body_text in chapters:
        _add_chapter_title(doc, number, title)
        _add_body_paragraph(doc, body_text, indent=True, space_after=12)
        _add_page_break(doc)

    # ─────────────────────────────────────────
    # INSTRUMENT OF EXECUTION METADATA TABLE
    # ─────────────────────────────────────────
    _add_centered_heading(doc, "INSTRUMENT OF EXECUTION", font_size=20, space_after=18)
    _add_centered_heading(doc, "Metadata & Attestation Record", font_size=12, color=GOLD, bold=False, space_after=12)

    meta_table = doc.add_table(rows=7, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False
    meta_table.allow_autofit = False
    meta_table.style = 'Table Grid'

    meta_data = [
        ("Subject Entity", subject),
        ("Jurisdiction", jurisdiction.upper()),
        ("Act Type", "INDICTMENT"),
        ("Charges", "; ".join(charges)),
        ("Generated At", datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')),
        ("BiCA Protocol", "a8f3c9d2e1b40571"),
        ("Status", "DRAFT — PENDING ATTESTATION"),
    ]

    for i, (key, value) in enumerate(meta_data):
        row = meta_table.rows[i]
        row.cells[0].text = key
        row.cells[1].text = value
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for run in paragraph.runs:
                    run.font.size = Pt(10)
                    run.font.name = 'Cambria'
                    run.font.color.rgb = CHARCOAL
                    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')
        # Set key cell to bold
        for run in row.cells[0].paragraphs[0].runs:
            run.font.bold = True

    doc.add_paragraph()

    # SHA-256 placeholder
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("SHA-256 Content Hash (placeholder — compute upon finalization)")
    run.font.size = Pt(9)
    run.font.color.rgb = GOLD
    run.font.italic = True
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hash_placeholder = hashlib.sha256(subject.encode()).hexdigest()
    run = p.add_run(hash_placeholder)
    run.font.size = Pt(8)
    run.font.color.rgb = CHARCOAL
    run.font.name = 'Courier New'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Courier New')

    doc.add_paragraph()

    # ─────────────────────────────────────────
    # ZAFLA AUTHORITY CERTIFICATE
    # ─────────────────────────────────────────
    _add_centered_heading(doc, "ZAFLA AUTHORITY CERTIFICATE", font_size=14, color=GOLD, space_after=12)

    cert_lines = [
        "-----BEGIN ZAFLA AUTHORITY CERTIFICATE-----",
        f"Document:   INDICTMENT — {subject}",
        f"Project:    ZAFLA-SIP-v4-{datetime.utcnow().strftime('%Y-%m-%d')}",
        "Authority:  ZAFLA Sovereign Legal Division",
        "Protocol:   a8f3c9d2e1b40571",
        f"Build ID:   ZAFLA-INDICT-{datetime.utcnow().strftime('%Y%m%d')}-001",
        f"Timestamp:  {datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')}",
        f"SHA-256:    {hash_placeholder}",
        "Status:     SELF-EXECUTING",
        "-----END ZAFLA AUTHORITY CERTIFICATE-----",
    ]

    for line in cert_lines:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(line)
        run.font.size = Pt(9)
        run.font.color.rgb = CHARCOAL
        run.font.name = 'Courier New'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Courier New')
        _set_paragraph_spacing(p, space_after=2)

    _add_page_break(doc)

    # ─────────────────────────────────────────
    # BACK COVER
    # ─────────────────────────────────────────
    back_table = doc.add_table(rows=1, cols=1)
    back_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    back_cell = back_table.cell(0, 0)
    back_cell.width = Inches(6.1)
    back_cell.height = Inches(9.5)
    _set_cell_shading(back_cell, "F5F0E1")

    bp = back_cell.paragraphs[0]
    bp.alignment = WD_ALIGN_PARAGRAPH.CENTER

    bp.add_run("\n\n\n")
    run = bp.add_run("ZAFLA")
    run.font.size = Pt(36)
    run.font.color.rgb = GOLD
    run.font.bold = True
    run.font.name = 'Caladea'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')

    bp.add_run("\n\n")
    run = bp.add_run("SOVEREIGN INTELLIGENCE PLATFORM")
    run.font.size = Pt(12)
    run.font.color.rgb = GOLD
    run.font.name = 'Caladea'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')

    bp.add_run("\n\n\n")
    run = bp.add_run("This legal act is a sovereign instrument of justice.")
    run.font.size = Pt(11)
    run.font.color.rgb = CHARCOAL
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    bp.add_run("\n")
    run = bp.add_run("It is not subject to corporate immunity, state privilege,")
    run.font.size = Pt(11)
    run.font.color.rgb = CHARCOAL
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    bp.add_run("\n")
    run = bp.add_run("or procedural obstruction. It is binding, executable, and immutable.")
    run.font.size = Pt(11)
    run.font.color.rgb = CHARCOAL
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    bp.add_run("\n\n\n")
    run = bp.add_run(f"Document sealed on {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    run.font.size = Pt(9)
    run.font.color.rgb = GOLD
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    bp.add_run("\n")
    run = bp.add_run("Protocol: a8f3c9d2e1b40571")
    run.font.size = Pt(9)
    run.font.color.rgb = GOLD
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    # Save the document
    doc.save(output_path)
    return output_path


if __name__ == "__main__":
    # Demonstration / self-test
    test_path = "D:/Database/ZAFLA_SIP_v4/legal_templates/demo_indictment.docx"
    generate_indictment_docx(
        subject="IIXXMMXXI LLC — Transnational Financial Entity",
        charges=[
            "Systematic concealment of material financial data",
            "Unauthorized electromagnetic surveillance of sovereign individuals",
            "Fraudulent misrepresentation of institutional authority",
            "Misappropriation of sovereign trust funds",
            "Obstruction of lawful oversight and audit",
            "Criminal usurpation of governance functions"
        ],
        evidence_summary=(
            "Import records from Chinese ports (tissues and radar equipment), "
            "electromagnetic impulse logs from five months of surveillance, "
            "financial flow anomalies documented via Binance and Yahoo Finance telemetry, "
            "and institutional disclosure gaps catalogued via SEC EDGAR and Tianyancha"
        ),
        jurisdiction="supranational",
        output_path=test_path
    )
    print(f"[ZAFLA] Demonstration indictment generated: {test_path}")
