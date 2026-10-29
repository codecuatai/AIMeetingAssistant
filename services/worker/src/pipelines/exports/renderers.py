"""Tạo các định dạng xuất cuộc họp: renderers."""

from __future__ import annotations

import json
from typing import Any


def render_markdown(meeting: dict[str, Any], summary: dict[str, Any]) -> bytes:
    """Tạo markdown từ dữ liệu đầu vào."""
    groups = summary.get("executiveSummary8Groups", {})
    lines = [f"# {meeting.get('title', 'Meeting')}", "", "## Executive summary", ""]
    points = groups.get("executiveSummary", [])
    if points:
        for item in points:
            sources = ", ".join(item.get("sourceIds", []))
            evidence = f" — Evidence: {item.get('exactQuote', '')} [{sources}]" if sources else ""
            lines.append(f"- **{item.get('category', 'OUTCOME')}** {item.get('text', '')}{evidence}")
    else:
        lines.append(str(groups.get("overview", "")))
    briefing = groups.get("lateJoinerBriefingEvidence", [])
    if briefing:
        lines.extend(["", "## Context for late joiners", ""])
        for item in briefing:
            sources = ", ".join(item.get("sourceIds", []))
            lines.append(f"- {item.get('text', '')} — Evidence: {item.get('exactQuote', '')} [{sources}]")
    lines.extend(["", "## Technical topics", ""])
    lines.extend(f"- {topic}" for topic in groups.get("technicalTopics", []))
    lines.extend(["", "## Decisions", ""])
    for item in [*groups.get("finalDecisions", []), *groups.get("tentativeDecisions", []), *groups.get("unresolvedIssues", [])]:
        lines.append(f"- **{item.get('status', 'FINAL')}** {item.get('statement', '')} [{', '.join(item.get('sourceIds', []))}]")
    lines.extend(["", "## Action items", ""])
    for item in groups.get("actionItems", []):
        assignee = item.get("assignee") or "Chưa giao"
        lines.append(f"- {item.get('taskDescription', '')} — {assignee} [{', '.join(item.get('sourceIds', []))}]")
    return "\n".join(lines).encode("utf-8")


def render_json(summary: dict[str, Any]) -> bytes:
    """Tạo json từ dữ liệu đầu vào."""
    return json.dumps(summary, ensure_ascii=False, indent=2).encode("utf-8")


def _pdf_escape(value: str) -> str:
    """Thoát ký tự đặc biệt trước khi ghi văn bản vào PDF."""
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_pdf(meeting: dict[str, Any], summary: dict[str, Any]) -> bytes:
    """Create a dependency-free, valid PDF text export.

    Unicode is represented as UTF-8 bytes in a standard Type1 font where the
    viewer may substitute glyphs; JSON/Markdown remain the lossless exports.
    """
    markdown = render_markdown(meeting, summary).decode("utf-8", errors="replace")
    lines = markdown.splitlines()[:58]
    content_lines = ["BT", "/F1 10 Tf", "50 760 Td"]
    for index, line in enumerate(lines):
        if index:
            content_lines.append("0 -13 Td")
        content_lines.append(f"({_pdf_escape(line.encode('ascii', errors='replace').decode('ascii'))}) Tj")
    content_lines.append("ET")
    content = "\n".join(content_lines).encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode())
        output.extend(obj)
        output.extend(b"\nendobj\n")
    startxref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    output.extend(b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:]))
    output.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{startxref}\n%%EOF\n".encode())
    return bytes(output)
