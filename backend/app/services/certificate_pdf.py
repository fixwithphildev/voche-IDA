"""
The certificate for someone who leaves: what they were, how long, and what they delivered. HR makes it
(staff_leaving_service.py). The letters and the way days are written: agreement_pdf.py.
"""
from datetime import datetime
from io import BytesIO
from typing import Any, Dict

from app.services.agreement_pdf import BLUE, GRAY, _day, _letters, _text

AS = {"staff": "a member of staff", "contributor": "a contributor", "intern": "an intern", "volunteer": "a volunteer",
      "consultant": "a consultant"}


def certificate_pdf(person: Dict[str, Any], *, delivered: list[str], made_by: str, made_at: datetime) -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

    _letters()
    blue, line = HexColor(BLUE), HexColor("#D5DCE4")
    body = ParagraphStyle("body", fontName="Roboto-Regular", fontSize=11, leading=17)
    middle = ParagraphStyle("middle", parent=body, alignment=TA_CENTER)
    label = ParagraphStyle("label", parent=middle, fontSize=10, leading=14, textColor=HexColor(GRAY))
    title = ParagraphStyle("title", parent=middle, fontName="Roboto-Bold", fontSize=24, leading=31, textColor=blue)
    name = ParagraphStyle("name", parent=middle, fontName="Roboto-Bold", fontSize=20, leading=27)
    heading = ParagraphStyle("heading", parent=body, fontName="Roboto-Bold", fontSize=12, leading=16, spaceAfter=6)
    signature = ParagraphStyle("signature", parent=body, fontName="Roboto-Bold")
    side = 25 * mm

    where = person["body_full_name"] or "the organisations behind VOCHE"
    department = f", {person['department_name']}" if person["department_name"] else ""
    as_what = f", as {AS[person['contract_type']]}" if person["contract_type"] else ""
    story = [
        Paragraph(_text(where[0].upper() + where[1:]), label),
        Spacer(1, 10 * mm),
        Paragraph("Certificate of Contribution", title),
        Spacer(1, 9 * mm),
        Paragraph("This is to certify that", middle),
        Spacer(1, 3 * mm),
        Paragraph(_text(person["full_name"]), name),
        Spacer(1, 3 * mm),
        Paragraph(f"contributed to {_text(where)}{as_what}, in the role of", middle),
        Paragraph(f"<b>{_text(person['job_title'] + department)}</b>", ParagraphStyle("role", parent=middle, fontName="Roboto-Bold")),
        Paragraph(f"from {_day(person['start_date'])} to {_day(person['last_day'])}.", middle),
        Spacer(1, 11 * mm),
    ]
    if delivered:
        story += [
            Paragraph("Work delivered and confirmed", heading),
            ListFlowable([ListItem(Paragraph(_text(what), body), spaceAfter=4) for what in delivered],
                         bulletType="bullet", bulletColor=blue, bulletFontSize=9, leftIndent=14),
            Spacer(1, 8 * mm),
        ]
    story.append(KeepTogether([
        Paragraph("We thank them for their work and wish them all the best.", body),
        Spacer(1, 12 * mm),
        HRFlowable(width=65 * mm, thickness=0.7, color=line, hAlign="LEFT", spaceAfter=5),
        Paragraph(_text(made_by), signature),
        Paragraph("Human Resources", body),
        Paragraph(_day(made_at.date()), body),
    ]))

    def page(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(blue)
        canvas.setLineWidth(1.4)
        canvas.rect(11 * mm, 11 * mm, A4[0] - 22 * mm, A4[1] - 22 * mm)
        canvas.setFont("Roboto-Regular", 8)
        canvas.setFillColor(HexColor(GRAY))
        canvas.drawCentredString(A4[0] / 2, 15 * mm, f"Made in the VOCHE staff area on {_day(made_at.date())} · {person['staff_id']}")
        canvas.restoreState()

    out = BytesIO()
    document = SimpleDocTemplate(out, pagesize=A4, leftMargin=side, rightMargin=side, topMargin=28 * mm, bottomMargin=26 * mm,
                                 title=f"Certificate of Contribution - {person['full_name']}", author=where)
    document.build(story, onFirstPage=page, onLaterPages=page)
    return out.getvalue()
