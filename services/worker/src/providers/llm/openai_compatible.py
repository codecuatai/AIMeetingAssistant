"""Adapter mô hình ngôn ngữ; gọi API tương thích OpenAI."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from urllib import request


class OpenAICompatibleStructuredLlm:
    """Định nghĩa open aicompatible structured mô hình ngôn ngữ cho thành phần này."""
    def __init__(self, *, base_url: str, api_key: str, model: str, request_timeout_seconds: float = 300, temperature: float | None = 0) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        if not api_key:
            raise ValueError("LLM_API_KEY is required for the openai_compatible provider")
        if request_timeout_seconds <= 0:
            raise ValueError("LLM_REQUEST_TIMEOUT_SECONDS must be positive")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.request_timeout_seconds = request_timeout_seconds
        self.temperature = temperature

    def generate(self, prompt: str, *, schema_name: str, context: Sequence[str]) -> Mapping[str, object]:
        """Gửi prompt tới endpoint tương thích OpenAI và đọc kết quả JSON có cấu trúc."""
        payload = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Return strict JSON only. Every claim must include sourceIds and exactQuote."},
                {"role": "user", "content": f"{prompt}\nSchema: {schema_name}\nTranscript:\n" + "\n".join(context)},
            ],
        }
        # Gemini 3.5 Flash-Lite không dùng tham số sampling cũ.
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with request.urlopen(req, timeout=self.request_timeout_seconds) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if not isinstance(parsed, Mapping):
            raise ValueError("LLM response must be a JSON object")
        return parsed

