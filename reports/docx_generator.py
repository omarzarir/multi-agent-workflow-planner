"""DOCX export with python-docx."""
from __future__ import annotations

from io import BytesIO
from typing import Any, Dict, List, Optional

from docx import Document
from docx.shared import Pt, RGBColor

from models.schemas import WorkflowResult
from reports.builder import build_report


def generate_docx(kind: str, result: WorkflowResult, events: Optional[List[Dict[str, Any]]] = None) -> bytes:
    blocks = build_report(kind, result, events)
    doc = Document()
    doc.core_properties.author = "Syed Omar Zarir"
    doc.core_properties.title = f"{result.startup.name} - {kind}"
    for kind_, payload in blocks:
        if kind_ == "title":
            doc.add_heading(payload, level=0)
        elif kind_ in ("h1", "h2"):
            doc.add_heading(payload, level=2)
        elif kind_ == "p":
            doc.add_paragraph(str(payload))
        elif kind_ == "bullets":
            for item in payload:
                doc.add_paragraph(str(item), style="List Bullet")
        elif kind_ == "table":
            hdr, rows = payload["header"], payload["rows"]
            t = doc.add_table(rows=1, cols=len(hdr))
            t.style = "Light Grid Accent 1"
            for i, h in enumerate(hdr):
                cell = t.rows[0].cells[i]
                cell.text = ""
                run = cell.paragraphs[0].add_run(str(h))
                run.bold = True
            for row in rows:
                cells = t.add_row().cells
                for i, c in enumerate(row):
                    cells[i].text = str(c)
                    for p in cells[i].paragraphs:
                        for r in p.runs:
                            r.font.size = Pt(9)
            doc.add_paragraph()
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
