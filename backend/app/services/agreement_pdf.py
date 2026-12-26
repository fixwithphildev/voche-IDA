"""
The PDF of an approved goals and learning agreement. It is made once, when HR approves, and kept with
the agreement (staff_agreement_service.py).

Roboto (Apache licence, app/assets/fonts) writes most names as they are: the fonts every PDF reader
has only cover Western Europe.
"""
import unicodedata
from datetime import date, datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Dict
from xml.sax.saxutils import escape

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
BLUE = "#0B5FCC"
GRAY = "#52606D"
CONTRACT_TYPES = {"staff": "Staff", "contributor": "Contributor", "intern": "Intern", "volunteer": "Volunteer",
                  "consultant": "Consultant"}
LEARNING_TYPES = {"on_the_job": "On the job", "training": "Training"}


@lru_cache
def _letters() -> frozenset:
    """Loads the fonts the first time, and says which characters they have."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    fonts = [TTFont(name, FONTS / f"{name}.ttf") for name in ("Roboto-Regular", "Roboto-Bold")]
    for font in fonts:
        pdfmetrics.registerFont(font)
    return frozenset.intersection(*(frozenset(font.face.charToGlyph) for font in fonts))


def _text(value: Any) -> str:
    """Safe inside a Paragraph. A letter the font doesn't have loses its accent instead of becoming an empty box."""
    known = _letters()
    written = []
    for letter in unicodedata.normalize("NFC", str(value or "")):
        if letter == "\n" or ord(letter) in known:
            written.append(letter)
        else:
            base = [c for c in unicodedata.normalize("NFKD", letter) if ord(c) in known and not unicodedata.combining(c)]
            written.append("".join(base) or "?")
    return escape("".join(written)).replace("\n", "<br/>")


def _day(value: Any) -> str:
    day = date.fromisoformat(value) if isinstance(value, str) else value
    return f"{day.day} {day:%B %Y}"


def _moment(value: datetime) -> str:
    return f"{_day(value.date())}, {value:%H:%M} UTC"


def agreement_pdf(agreement: Dict[str, Any]) -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    _letters()
    body = ParagraphStyle("body", fontName="Roboto-Regular", fontSize=10, leading=14)
    small = ParagraphStyle("small", parent=body, fontSize=9, leading=12.5)
    label = ParagraphStyle("label", parent=small, textColor=HexColor(GRAY))
    head = ParagraphStyle("head", parent=small, fontName="Roboto-Bold", textColor=HexColor("#FFFFFF"))
    heading = ParagraphStyle("heading", parent=body, fontName="Roboto-Bold", fontSize=12, leading=16, spaceBefore=14, spaceAfter=6)
    title = ParagraphStyle("title", parent=body, fontName="Roboto-Bold", fontSize=18, leading=23, textColor=HexColor(BLUE))
    line = HexColor("#D5DCE4")
    side = 20 * mm
    width = A4[0] - 2 * side - 12  # the page frame keeps 6 points free on each side

    def table(rows, widths, header=True):
        style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, line),
                 ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]
        if header:
            style.append(("BACKGROUND", (0, 0), (-1, 0), HexColor(BLUE)))
        else:
            style.append(("LEFTPADDING", (0, 0), (0, -1), 0))
        return Table(rows, colWidths=[width * share for share in widths], repeatRows=1 if header else 0, style=TableStyle(style))

    def header_row(*names):
        return [Paragraph(name, head) for name in names]

    a = agreement
    where = a["body_full_name"] or "All bodies"
    details = [("Name", a["full_name"]), ("Role", a["job_title"]), ("Body", where), ("Department", a["department_name"] or "None"),
               ("Lead", a["lead_signature"]), ("Contract type", CONTRACT_TYPES[a["contract_type"]]),
               ("HR", a["hr_signature"]), ("Start date", _day(a["start_date"]))]
    signatures = [("Staff member", a["person_signature"], a["person_signed_at"]), ("Lead", a["lead_signature"], a["lead_signed_at"]),
                  ("HR", a["hr_signature"], a["hr_signed_at"])]
    story = [
        Paragraph(_text(where), label),
        Paragraph("Goals and Learning Agreement", title),
        Paragraph("1. Details", heading),
        table([[cell for name, value in pair for cell in (Paragraph(name, label), Paragraph(_text(value), small))]
               for pair in zip(details[::2], details[1::2])], (0.14, 0.42, 0.16, 0.28), header=False),
        Paragraph("2. Role and tasks", heading),
        Paragraph(_text(a["summary"]), body),
        Paragraph("3. Deliverables", heading),
        table([header_row("", "What will be achieved", "Done when", "Target date")] + [
            [Paragraph(str(number), small), Paragraph(_text(item["what"]), small), Paragraph(_text(item["done_when"]), small),
             Paragraph(_day(item["target_date"]), small)]
            for number, item in enumerate(a["deliverables"], start=1)], (0.05, 0.42, 0.33, 0.2)),
        Paragraph("4. Learning goals", heading),
        table([header_row("", "What they want to learn", "How")] + [
            [Paragraph(str(number), small), Paragraph(_text(item["goal"]), small), Paragraph(LEARNING_TYPES[item["type"]], small)]
            for number, item in enumerate(a["learning_goals"], start=1)], (0.05, 0.75, 0.2)),
        KeepTogether([
            Paragraph("5. Agreement and signatures", heading),
            Paragraph("Each person signed by typing their full name while signed in with their own VOCHE staff login.", label),
            Spacer(1, 4),
            table([header_row("", "Signature", "Signed on")] + [
                [Paragraph(who, small), Paragraph(_text(name), small), Paragraph(_moment(when), small)]
                for who, name, when in signatures], (0.2, 0.45, 0.35)),
        ]),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Roboto-Regular", 8)
        canvas.setFillColor(HexColor(GRAY))
        canvas.drawString(side + 6, 12 * mm, f"VOCHE staff area · Agreement {a['id']}")
        canvas.drawRightString(A4[0] - side - 6, 12 * mm, f"Page {doc.page}")
        canvas.restoreState()

    out = BytesIO()
    document = SimpleDocTemplate(out, pagesize=A4, leftMargin=side, rightMargin=side, topMargin=18 * mm, bottomMargin=22 * mm,
                                 title=f"Goals and Learning Agreement - {a['full_name']}", author=where)
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
