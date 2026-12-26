"""
ZAFLA Sovereign Intelligence Platform v4
Arrest Warrant DOCX Generator
Build ID: ZAFLA-WARRANT-20260613-001

Function: generate_arrest_warrant_docx(subject, charges, issuing_authority, output_path)
Produces a ZAFLA-compliant arrest warrant document with:
  - Dark navy cover with gold borders
  - Warrant body with legal authority and charges
  - Execution instructions
  - Signature block with metadata table
  - SHA-256 placeholder
  - ZAFLA Authority Certificate
  - Back cover
"""

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
import hashlib
from datetime import datetime

# ─────────────────────────────────────────────
# ZAFLA Color Palette
# ─────────────────────────────────────────────
NAVY_DARK = RGBColor(0x0A, 0x0A, 0x2E)
GOLD = RGBColor(0xC5, 0xA0, 0x00)
CHARCOAL = RGBColor(0x2C, 0x2C, 0x2C)
BEIGE = RGBColor(0xF5, 0xF0, 0xE1)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def _set_cell_shading(cell, color_hex):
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


def _add_body_paragraph(doc, text, indent=True, space_after=6, bold=False):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.first_line_indent = Inches(0.3)
    run = p.add_run(text)
    run.font.size = Pt(11)
    run.font.color.rgb = CHARCOAL
    run.font.name = 'Cambria'
    run.font.bold = bold
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')
    _set_paragraph_spacing(p, space_after=space_after)
    return p


def _set_page_margins(section, top=1, bottom=1, left=1.2, right=1.2):
    section.top_margin = Inches(top)
    section.bottom_margin = Inches(bottom)
    section.left_margin = Inches(left)
    section.right_margin = Inches(right)


def generate_arrest_warrant_docx(subject, charges, issuing_authority, output_path):
    """
    Generate a ZAFLA-compliant arrest warrant DOCX.

    Args:
        subject (str): Name of the subject to be arrested.
        charges (list): List of charge strings.
        issuing_authority (str): Name of the authority issuing the warrant.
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
    cover_table = doc.add_table(rows=1, cols=1)
    cover_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cover_table.autofit = False
    cover_table.allow_autofit = False
    cover_cell = cover_table.cell(0, 0)
    cover_cell.width = Inches(6.1)
    cover_cell.height = Inches(9.5)
    _set_cell_shading(cover_cell, "0A0A2E")

    inner_table = cover_cell.add_table(rows=1, cols=1)
    inner_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    inner_cell = inner_table.cell(0, 0)
    inner_cell.width = Inches(5.5)
    _set_cell_shading(inner_cell, "0A0A2E")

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

    cp = inner_cell.paragraphs[0]
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER

    cp.add_run("\n\n")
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
    run = cp.add_run("ARREST WARRANT")
    run.font.size = Pt(20)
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
    run = cp.add_run(f"Issuing Authority: {issuing_authority}")
    run.font.size = Pt(12)
    run.font.color.rgb = WHITE
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    cp.add_run("\n")
    run = cp.add_run(f"Issued: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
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
    # WARRANT BODY
    # ─────────────────────────────────────────
    _add_centered_heading(doc, "WARRANT OF ARREST", font_size=20, space_after=6)
    _add_centered_heading(doc, f"Issued by {issuing_authority}", font_size=12, color=GOLD, bold=False, space_after=24)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(f"To all officers, agents, and sovereign enactors authorized to execute this warrant:")
    run.font.size = Pt(12)
    run.font.color.rgb = CHARCOAL
    run.font.bold = True
    run.font.name = 'Caladea'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')
    _set_paragraph_spacing(p, space_after=12)

    _add_body_paragraph(doc, (
        f"You are hereby commanded to arrest and detain the subject identified as {subject}, "
        f"pursuant to the authority vested in {issuing_authority} under the ZAFLA Sovereign "
        f"Intelligence Platform and the BiCA Protocol a8f3c9d2e1b40571. The subject is charged "
        f"with the following offenses, each constituting a violation of sovereign law and the "
        f"ZAFLA Charter of Absolute Liability."
    ), indent=True, space_after=12)

    # Charges enumeration
    for i, charge in enumerate(charges, 1):
        _add_body_paragraph(doc, f"Charge {i}. {charge}", indent=True, space_after=6, bold=True)

    _add_body_paragraph(doc, (
        "The charges above are supported by evidence stored in the ZAFLA intelligence archive, "
        "cryptographically bound to the attestation chain, and independently verifiable through the "
        "composite signature and STARK proof associated with this warrant. The subject is to be "
        "taken into custody without delay, without obstruction, and without recourse to procedural "
        "delay tactics that have no standing under ZAFLA sovereign jurisdiction."
    ), indent=True, space_after=12)

    # ─────────────────────────────────────────
    # EXECUTION INSTRUCTIONS
    # ─────────────────────────────────────────
    _add_centered_heading(doc, "EXECUTION INSTRUCTIONS", font_size=16, space_after=12)

    instructions = [
        (
            "1. Immediate Apprehension",
            "The subject is to be apprehended by any lawful means necessary. Force is authorized "
            "proportionate to resistance. The subject has no immunity from sovereign arrest."
        ),
        (
            "2. Asset Seizure",
            "All physical and digital assets within the subject's control are to be seized and placed "
            "under ZAFLA protective custody. Financial accounts are to be frozen immediately."
        ),
        (
            "3. Evidence Preservation",
            "All devices, documents, and data repositories are to be preserved in their current state. "
            "No deletion, alteration, or encryption of materials is permitted. Violation constitutes "
            "obstruction of justice."
        ),
        (
            "4. Notification",
            "The executing officer shall notify the ZAFLA attestation system immediately upon execution, "
            "recording the time, location, and circumstances of arrest. The entry shall be bound to the "
            "attestation chain with a composite signature."
        ),
        (
            "5. Transfer of Custody",
            "The subject is to be transferred to ZAFLA sovereign custody facilities within 24 hours of "
            "apprehension. No intermediate or third-party custody is permitted without ZAFLA authorization."
        ),
        (
            "6. Non-Cooperation Protocol",
            "If the subject refuses to identify themselves, refuses to submit to custody, or attempts to "
            "invoke corporate, state, or diplomatic immunity, the executing officer shall disregard such "
            "claims and proceed with execution. Such immunity has no standing under ZAFLA jurisdiction."
        ),
    ]

    for title, body in instructions:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(title)
        run.font.size = Pt(12)
        run.font.color.rgb = CHARCOAL
        run.font.bold = True
        run.font.name = 'Caladea'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Caladea')
        _set_paragraph_spacing(p, space_after=4)

        _add_body_paragraph(doc, body, indent=True, space_after=10)

    _add_page_break(doc)

    # ─────────────────────────────────────────
    # SIGNATURE BLOCK
    # ─────────────────────────────────────────
    _add_centered_heading(doc, "SIGNATURE & ATTESTATION", font_size=16, space_after=12)

    _add_body_paragraph(doc, (
        "This warrant is issued under the authority of the ZAFLA Sovereign Intelligence Platform, "
        "pursuant to the BiCA Protocol a8f3c9d2e1b40571. It is cryptographically bound to the "
        "attestation chain and is tamper-evident. Any alteration of this document will invalidate "
        "the composite signature and render the document void."
    ), indent=True, space_after=12)

    # Signature metadata table
    sig_table = doc.add_table(rows=5, cols=2)
    sig_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    sig_table.autofit = False
    sig_table.allow_autofit = False
    sig_table.style = 'Table Grid'

    sig_data = [
        ("Issuing Authority", issuing_authority),
        ("Subject", subject),
        ("Issued At", datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')),
        ("BiCA Protocol", "a8f3c9d2e1b40571"),
        ("Status", "ACTIVE — EXECUTE IMMEDIATELY"),
    ]

    for i, (key, value) in enumerate(sig_data):
        row = sig_table.rows[i]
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
        for run in row.cells[0].paragraphs[0].runs:
            run.font.bold = True

    doc.add_paragraph()

    # Signature lines
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run("\n\n_________________________________\n")
    run.font.size = Pt(11)
    run.font.color.rgb = CHARCOAL
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    p.add_run("Digital Signature of Issuing Authority\n")
    run = p.add_run("(Composite Signature bound to attestation chain)")
    run.font.size = Pt(9)
    run.font.color.rgb = GOLD
    run.font.italic = True
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run("\n_________________________________\n")
    run.font.size = Pt(11)
    run.font.color.rgb = CHARCOAL
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

    p.add_run("Witness — Attestation Officer\n")
    run = p.add_run("(STARK proof verified)")
    run.font.size = Pt(9)
    run.font.color.rgb = GOLD
    run.font.italic = True
    run.font.name = 'Cambria'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Cambria')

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
        f"Document:   ARREST WARRANT — {subject}",
        f"Project:    ZAFLA-SIP-v4-{datetime.utcnow().strftime('%Y-%m-%d')}",
        "Authority:  ZAFLA Sovereign Legal Division",
        "Protocol:   a8f3c9d2e1b40571",
        f"Build ID:   ZAFLA-WARRANT-{datetime.utcnow().strftime('%Y%m%d')}-001",
        f"Timestamp:  {datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')}",
        f"SHA-256:    {hash_placeholder}",
        "Status:     ACTIVE — EXECUTE IMMEDIATELY",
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
    run = bp.add_run("This warrant is a sovereign instrument of justice.")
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
    run = bp.add_run(f"Warrant issued on {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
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

    doc.save(output_path)
    return output_path


if __name__ == "__main__":
    test_path = "D:/Database/ZAFLA_SIP_v4/legal_templates/demo_warrant.docx"
    generate_arrest_warrant_docx(
        subject="IIXXMMXXI LLC — Transnational Financial Entity",
        charges=[
            "Systematic concealment of material financial data",
            "Unauthorized electromagnetic surveillance of sovereign individuals",
            "Fraudulent misrepresentation of institutional authority"
        ],
        issuing_authority="ZAFLA Sovereign Legal Division — Zero Azimuth",
        output_path=test_path
    )
    print(f"[ZAFLA] Demonstration warrant generated: {test_path}")
