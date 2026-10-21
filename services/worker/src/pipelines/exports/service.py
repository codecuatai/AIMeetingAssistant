"""Tạo các định dạng xuất cuộc họp; triển khai nghiệp vụ qua các giao diện phụ thuộc."""

from __future__ import annotations

from typing import Any

from .renderers import render_json, render_markdown, render_pdf


class ExportService:
    """Triển khai bản xuất service và quản lý các thao tác liên quan."""
    def render(self, meeting: dict[str, Any], summary: dict[str, Any], format_name: str) -> tuple[bytes, str, str]:
        """Tạo kết quả render từ dữ liệu đầu vào của bản xuất service."""
        if format_name == "json":
            return render_json(summary), "json", "application/json"
        if format_name == "pdf":
            return render_pdf(meeting, summary), "pdf", "application/pdf"
        return render_markdown(meeting, summary), "md", "text/markdown; charset=utf-8"
