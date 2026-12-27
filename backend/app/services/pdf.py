"""Downloadable PDF reports."""

import io
from datetime import timedelta, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..models import now

IST = timezone(timedelta(hours=5, minutes=30), "IST")
GREEN, INK, MUTED = colors.HexColor("#0b8f63"), colors.HexColor("#14202e"), colors.HexColor("#5b6b7d")
_base = getSampleStyleSheet()["Normal"]
BODY = ParagraphStyle("body", _base, fontSize=9.5, leading=14, textColor=INK)
SMALL = ParagraphStyle("small", _base, fontSize=8, leading=11, textColor=MUTED)
CELL = ParagraphStyle("cell", _base, fontSize=8, leading=10.5, textColor=INK, wordWrap="CJK")
HEAD = ParagraphStyle("head", _base, fontSize=12.5, leading=17, textColor=GREEN, fontName="Helvetica-Bold", spaceBefore=10, spaceAfter=4)
TITLE = ParagraphStyle("title", _base, fontSize=18, leading=23, textColor=INK, fontName="Helvetica-Bold")


def when(value) -> str:
    return value.astimezone(IST).strftime("%d %b %Y, %H:%M IST") if value else "-"


def _text(value) -> str:
    # The built-in PDF fonts only cover Latin characters.
    cleaned = str(value).replace("→", "->").replace("“", '"').replace("”", '"').replace("’", "'")
    return escape(cleaned.encode("latin-1", "replace").decode("latin-1")).replace("\n", "<br/>")


def build(title: str, subtitle: str, sections: list[tuple[str, object]], demo=False, made_at=None) -> bytes:
    """With made_at the same input always gives the same bytes. A section's content is text, a list of strings (bullets), a dict (facts) or a list of rows (table, header first)."""
    buffer = io.BytesIO()

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, f"SENTINEL CORE prototype. Generated {when(made_at or now())}. Not an official government document.")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {document.page}")
        if demo:
            canvas.setFont("Helvetica-Bold", 8)
            canvas.setFillColor(colors.HexColor("#b45309"))
            canvas.drawRightString(A4[0] - 18 * mm, A4[1] - 11 * mm, "DEMO DATA - FICTIONAL")
        canvas.restoreState()

    story = [Paragraph("SENTINEL CORE", ParagraphStyle("brand", SMALL, textColor=GREEN, fontName="Helvetica-Bold")),
             Paragraph(_text(title), TITLE), Paragraph(_text(subtitle), SMALL), Spacer(1, 8)]
    grid = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    width = A4[0] - 36 * mm
    for heading, content in sections:
        if not content:
            continue
        story.append(Paragraph(_text(heading), HEAD))
        if isinstance(content, dict):
            rows = [[Paragraph(f"<b>{_text(k)}</b>", CELL), Paragraph(_text(v), CELL)] for k, v in content.items()]
            story.append(Table(rows, colWidths=[width * 0.28, width * 0.72], style=TableStyle(grid)))
        elif isinstance(content, list) and isinstance(content[0], (list, tuple)):
            header = [Paragraph(f"<b>{_text(c)}</b>", CELL) for c in content[0]]
            rows = [header] + [[Paragraph(_text(c), CELL) for c in row] for row in content[1:]]
            style = [*grid, ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8f5f0"))]
            story.append(Table(rows, colWidths=[width / len(header)] * len(header), repeatRows=1, style=TableStyle(style)))
        elif isinstance(content, list):
            story += [Paragraph(f"&bull;&nbsp;&nbsp;{_text(item)}", BODY) for item in content]
        else:
            story.append(Paragraph(_text(content), BODY))
    SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=17 * mm, bottomMargin=18 * mm,
        title=title, author="SENTINEL CORE", invariant=int(made_at is not None),
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
