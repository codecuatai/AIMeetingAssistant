"""Adapter mô hình ngôn ngữ; đọc và chuẩn hóa biến môi trường."""

import os
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class LlmSettings:
    """Định nghĩa mô hình ngôn ngữ settings cho thành phần này."""
    provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "heuristic"))
    base_url: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"))
    api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", ""))
    model: str = field(default_factory=lambda: os.getenv("MEETING_LLM_MODEL") or os.getenv("LLM_MODEL", "gpt-4o-mini"))
    request_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("LLM_REQUEST_TIMEOUT_SECONDS", "300")))

