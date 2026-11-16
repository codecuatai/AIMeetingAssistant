"""Provider embedding qua Google Gemini API với hỗ trợ xoay vòng key pool."""

from __future__ import annotations

import json
from urllib import error, request

from ..keys import ApiKeyPool


class GeminiEmbeddingProvider:
    """Gọi Gemini API text-embedding-004 tạo vector biểu diễn ngữ nghĩa."""

    def __init__(
        self,
        api_keys: tuple[str, ...],
        model: str = "gemini-embedding-001",
        dimension: int = 1536,
        timeout: float = 30.0,
    ) -> None:
        if not api_keys:
            raise ValueError("Cần ít nhất một Gemini API key để khởi tạo provider.")
        self.key_pool = ApiKeyPool(api_keys)
        actual_model = "gemini-embedding-001" if "text-embedding-004" in model else model
        self.model = actual_model if actual_model.startswith("models/") else f"models/{actual_model}"
        self._dimension = dimension
        self.timeout = timeout

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Gửi danh sách văn bản lên Gemini batchEmbedContents API."""
        if not texts:
            return []

        clean_texts = [text.strip() or " " for text in texts]
        requests_payload = [
            {
                "model": self.model,
                "content": {"parts": [{"text": t}]},
                "outputDimensionality": self._dimension,
            }
            for t in clean_texts
        ]

        # Gemini cho phép batch tối đa 100 requests mỗi cuộc gọi
        results: list[list[float]] = []
        batch_size = 100
        for i in range(0, len(requests_payload), batch_size):
            chunk = requests_payload[i : i + batch_size]
            api_key = self.key_pool.next_key()
            url = f"https://generativelanguage.googleapis.com/v1beta/{self.model}:batchEmbedContents?key={api_key}"
            body = json.dumps({"requests": chunk}).encode("utf-8")
            req = request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with request.urlopen(req, timeout=self.timeout) as response:
                    data = json.loads(response.read().decode("utf-8"))
                    for item in data.get("embeddings", []):
                        values = item.get("values", [])
                        results.append([float(v) for v in values])
            except (error.HTTPError, error.URLError, TimeoutError, KeyError, ValueError) as exc:
                raise RuntimeError(f"Lỗi khi gọi Gemini embedding: {exc}") from exc

        return results
