"""Render meeting exports in JSON, Markdown and paginated Unicode PDF."""

from __future__ import annotations

import json
import re
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any

from ai_runtime.meeting_export import render_meeting_markdown
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate


def render_markdown(meeting: dict[str, Any], summary: dict[str, Any]) -> bytes:
    """Use the same formatter as the API route."""
    return render_meeting_markdown(meeting, summary)


def render_json(summary: dict[str, Any]) -> bytes:
    return json.dumps(summary, ensure_ascii=False, indent=2).encode("utf-8")


def render_pdf(meeting: dict[str, Any], summary: dict[str, Any]) -> bytes:
    """Render all report sections across pages with a Vietnamese-capable font."""
    font_candidates = (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
    )
    font_path = next((path for path in font_candidates if path.is_file()), None)
    if font_path is None:
        raise RuntimeError("A Unicode TrueType font is required for PDF export")
    if "MeetingSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("MeetingSans", str(font_path)))
        pdfmetrics.registerFontFamily("MeetingSans", normal="MeetingSans", bold="MeetingSans")
    normal = ParagraphStyle("MeetingBody", fontName="MeetingSans", fontSize=9.5, leading=14,
                            textColor=colors.HexColor("#263238"), spaceAfter=6)
    heading = ParagraphStyle("MeetingHeading", parent=normal, fontSize=13, leading=19,
                             spaceBefore=16, spaceAfter=8)
    title = ParagraphStyle("MeetingTitle", parent=normal, fontSize=18, leading=25, spaceAfter=16)
    bullet = ParagraphStyle("MeetingBullet", parent=normal, leftIndent=14, firstLineIndent=-10,
                            spaceAfter=7)
    story = []
    for line in render_markdown(meeting, summary).decode("utf-8").splitlines():
        if not line.strip():
            continue
        style = title if line.startswith("# ") else heading if line.startswith("## ") else bullet if line.startswith("- ") else normal
        body = escape(line.lstrip("#- ").strip())
        body = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", body)
        if line.startswith("- "):
            body = "&#8226; " + body
        story.append(Paragraph(body, style))
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=48, rightMargin=48,
                            topMargin=46, bottomMargin=48, title=str(meeting.get("title", "Cuộc họp")))

    def page_number(canvas, document):
        canvas.setFont("MeetingSans", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawRightString(A4[0] - 48, 26, f"Trang {document.page}")

    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
    return buffer.getvalue()
