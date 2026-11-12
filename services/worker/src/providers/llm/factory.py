"""Adapter mô hình ngôn ngữ; chọn adapter theo cấu hình runtime."""

from dataclasses import replace
from ai_runtime import AiProfile

from .config import LlmSettings
from .heuristic import HeuristicStructuredLlm
from .openai_compatible import OpenAICompatibleStructuredLlm
from .ports import StructuredLlmProvider


def build_llm_provider(settings: LlmSettings | None = None) -> StructuredLlmProvider:
    """Tạo mô hình ngôn ngữ nhà cung cấp từ dữ liệu đầu vào."""
    config = settings or LlmSettings()
    if config.local_fallback is not None:
        from providers.auto import AutoProvider

        primary = replace(config, local_fallback=None)
        profile = AiProfile(ai_mode="api_key", asr_provider="", asr_model="",
                            llm_provider=config.provider, llm_model=config.model)
        return AutoProvider(build_llm_provider(primary), {
            "generate": lambda: build_llm_provider(LlmSettings.from_runtime(config.local_fallback)),
        }, profile, config.local_fallback)
    if config.provider in {"ollama", "openai_compatible", "gemini"}:
        base_url = config.base_url
        api_key = config.api_key
        if config.provider == "gemini":
            base_url = base_url or "https://generativelanguage.googleapis.com/v1beta/openai"
        return OpenAICompatibleStructuredLlm(
            base_url=base_url,
            api_key=api_key,
            api_keys=config.api_keys,
            model=config.model,
            request_timeout_seconds=config.request_timeout_seconds,
            temperature=None if config.provider == "gemini" else 0,
            fallback_model="gemini-3.1-flash-lite" if config.provider == "gemini" else None,
        )
    if config.provider == "heuristic":
        return HeuristicStructuredLlm()
    raise ValueError(f"Unsupported LLM provider: {config.provider}")
