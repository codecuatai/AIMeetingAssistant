"""Provider embedding tương thích chuẩn OpenAI (dùng cho Ollama, vLLM, LiteLLM, OpenAI)."""

from __future__ import annotations

import json
from urllib import error, request


class OpenAICompatibleEmbeddingProvider:
    """Gọi endpoint /embeddings tương thích OpenAI của server local hoặc bên thứ ba."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434/v1",
        model: str = "bge-m3",
        api_key: str = "ollama",
        dimension: int = 1536,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self._dimension = dimension
        self.timeout = timeout

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Gửi văn bản tới endpoint /embeddings."""
        if not texts:
            return []

        clean_texts = [text.strip() or " " for text in texts]
        url = f"{self.base_url}/embeddings"
        payload = {
            "model": self.model,
            "input": clean_texts,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(url, data=body, headers=headers, method="POST")
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
                items = sorted(data.get("data", []), key=lambda x: x.get("index", 0))
                return [[float(v) for v in item["embedding"]] for item in items]
        except (error.HTTPError, error.URLError, TimeoutError, KeyError, ValueError) as exc:
            raise RuntimeError(f"Lỗi khi gọi embedding endpoint ({url}): {exc}") from exc
