"""Adapter mô hình ngôn ngữ; gọi API tương thích OpenAI."""

from __future__ import annotations

import json
import time
from collections.abc import Mapping, Sequence
from threading import Lock
from urllib import request
from urllib.error import HTTPError

from ai_runtime import ApiKeyPool

_FALLBACK_COOLDOWN_SECONDS = 300.0  # 5 phút tự động ưu tiên fallback nếu model chính lỗi 5xx
_GLOBAL_FALLBACK_EXPIRY: dict[tuple[str, str], float] = {}
_GLOBAL_LOCK = Lock()


def _is_fallback_active(base_url: str, model: str) -> bool:
    with _GLOBAL_LOCK:
        expiry = _GLOBAL_FALLBACK_EXPIRY.get((base_url, model), 0.0)
        return time.monotonic() < expiry


def _mark_fallback_active(base_url: str, model: str, duration: float = _FALLBACK_COOLDOWN_SECONDS) -> None:
    with _GLOBAL_LOCK:
        _GLOBAL_FALLBACK_EXPIRY[(base_url, model)] = time.monotonic() + duration


def reset_fallback_state() -> None:
    with _GLOBAL_LOCK:
        _GLOBAL_FALLBACK_EXPIRY.clear()


class OpenAICompatibleStructuredLlm:
    """Định nghĩa open aicompatible structured mô hình ngôn ngữ cho thành phần này."""
    def __init__(self, *, base_url: str, api_key: str, model: str,
                 request_timeout_seconds: float = 300, temperature: float | None = 0,
                 api_keys: tuple[str, ...] = (), fallback_model: str | None = None) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        if not api_key:
            raise ValueError("LLM_API_KEY is required for the openai_compatible provider")
        if request_timeout_seconds <= 0:
            raise ValueError("LLM_REQUEST_TIMEOUT_SECONDS must be positive")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._key_pool = ApiKeyPool(api_keys or (api_key,))
        self.model = model
        self.fallback_model = fallback_model if fallback_model != model else None
        self._prefer_fallback = False
        self._lock = Lock()
        self.models_used: set[str] = set()
        self.last_model = model
        self.request_timeout_seconds = request_timeout_seconds
        self.temperature = temperature

    def generate(self, prompt: str, *, schema_name: str, context: Sequence[str]) -> Mapping[str, object]:
        """Gửi prompt tới endpoint tương thích OpenAI và đọc kết quả JSON có cấu trúc."""
        payload = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Return strict JSON only. Cite factual claims with source IDs and verbatim quotes in the requested shape."},
                {"role": "user", "content": f"{prompt}\nSchema: {schema_name}\nTranscript:\n" + "\n".join(context)},
            ],
        }
        # Gemini 3.5 Flash-Lite không dùng tham số sampling cũ.
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        with self._lock:
            use_fallback_first = self.fallback_model is not None and (
                self._prefer_fallback or _is_fallback_active(self.base_url, self.model)
            )
        for attempt in range(4):
            chosen_model = (
                self.fallback_model
                if self.fallback_model and (use_fallback_first or attempt >= 1)
                else self.model
            )
            payload["model"] = chosen_model
            body = json.dumps(payload).encode("utf-8")
            api_key = self._key_pool.next_key()
            req = request.Request(
                f"{self.base_url}/chat/completions",
                data=body,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                method="POST",
            )
            try:
                with request.urlopen(req, timeout=self.request_timeout_seconds) as response:
                    data = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as exc:
                if exc.code not in {500, 502, 503, 504} or attempt == 3:
                    raise
                if chosen_model == self.model and self.fallback_model:
                    _mark_fallback_active(self.base_url, self.model)
                    with self._lock:
                        self._prefer_fallback = True

                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after and retry_after.isdecimal():
                    delay = min(60.0, max(0.5, float(retry_after)))
                elif self.fallback_model and chosen_model == self.model:
                    delay = 0.5
                else:
                    delay = (1.0, 2.0, 4.0)[min(attempt, 2)]
                time.sleep(delay)
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if not isinstance(parsed, Mapping):
            raise ValueError("LLM response must be a JSON object")
        with self._lock:
            self.last_model = str(chosen_model)
            self.models_used.add(self.last_model)
            if self.fallback_model and chosen_model == self.fallback_model and not use_fallback_first:
                self._prefer_fallback = True
        return parsed

