"""PDF export with ReportLab."""
from __future__ import annotations

from io import BytesIO
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from models.schemas import WorkflowResult
from reports.builder import build_report


def _p(text: str, style) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def generate_pdf(kind: str, result: WorkflowResult, events: Optional[List[Dict[str, Any]]] = None) -> bytes:
    blocks = build_report(kind, result, events)
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                            bottomMargin=2 * cm, title=f"{result.startup.name} - {kind}",
                            author="Syed Omar Zarir")
    ss = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=ss["Title"], textColor=colors.HexColor("#1F3A5F"), fontSize=22)
    h2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=colors.HexColor("#1F3A5F"), spaceBefore=10)
    body = ParagraphStyle("B", parent=ss["BodyText"], leading=14)
    small = ParagraphStyle("S", parent=body, fontSize=8, leading=10)
    story: list = []
    for kind_, payload in blocks:
        if kind_ == "title":
            story += [_p(payload, title), Spacer(1, 4)]
        elif kind_ in ("h1", "h2"):
            story.append(_p(payload, h2))
        elif kind_ == "p":
            story += [_p(payload, body), Spacer(1, 4)]
        elif kind_ == "bullets":
            if payload:
                story.append(ListFlowable([ListItem(_p(i, body)) for i in payload], bulletType="bullet", leftIndent=14))
                story.append(Spacer(1, 4))
        elif kind_ == "table":
            hdr = [_p(h, ParagraphStyle("th", parent=small, textColor=colors.white, fontName="Helvetica-Bold"))
                   for h in payload["header"]]
            rows = [hdr] + [[_p(c, small) for c in row] for row in payload["rows"]]
            t = Table(rows, repeatRows=1, colWidths=None, hAlign="LEFT")
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
                                   ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B0B7C3")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")])]))
            story += [t, Spacer(1, 6)]

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawString(2 * cm, 1.2 * cm, "Startup Accelerator AI - Multi-Agent Workflow Planner | Syed Omar Zarir")
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
