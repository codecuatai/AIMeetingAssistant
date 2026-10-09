from __future__ import annotations

from typing import Any

from .renderers import render_json, render_markdown, render_pdf


class ExportService:
    def render(self, meeting: dict[str, Any], summary: dict[str, Any], format_name: str) -> tuple[bytes, str, str]:
        if format_name == "json":
            return render_json(summary), "json", "application/json"
        if format_name == "pdf":
            return render_pdf(meeting, summary), "pdf", "application/pdf"
        return render_markdown(meeting, summary), "md", "text/markdown; charset=utf-8"
