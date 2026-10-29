"""Cấu hình LLM lấy từ cùng profile AI_MODE với ASR và diarization."""
from dataclasses import dataclass, field
from ai_runtime import AiProfile, load_profile

@dataclass(frozen=True, slots=True)
class LlmSettings:
    provider: str = field(default_factory=lambda: load_profile().llm_provider)
    base_url: str = field(default_factory=lambda: load_profile().llm_base_url)
    api_key: str = field(default_factory=lambda: load_profile().llm_api_key, repr=False)
    api_keys: tuple[str, ...] = field(default_factory=lambda: load_profile().gemini_api_keys, repr=False)
    model: str = field(default_factory=lambda: load_profile().llm_model)
    request_timeout_seconds: float = field(default_factory=lambda: load_profile().llm_request_timeout_seconds)
    local_fallback: AiProfile | None = field(default_factory=lambda: load_profile().local_fallback, repr=False)

    @classmethod
    def from_runtime(cls, settings: AiProfile) -> "LlmSettings":
        """Dùng snapshot lúc worker khởi động, tránh đọc mode mới giữa một tác vụ."""
        return cls(provider=settings.llm_provider, base_url=settings.llm_base_url,
                   api_key=settings.llm_api_key, model=settings.llm_model,
                   api_keys=settings.gemini_api_keys,
                   local_fallback=settings.local_fallback,
                   request_timeout_seconds=settings.llm_request_timeout_seconds)
