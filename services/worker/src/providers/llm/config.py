import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LlmSettings:
    provider: str = os.getenv("LLM_PROVIDER", "heuristic")
    base_url: str = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    api_key: str = os.getenv("LLM_API_KEY", "")
    model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")

