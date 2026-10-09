import os

from .config import LlmSettings
from .heuristic import HeuristicStructuredLlm
from .openai_compatible import OpenAICompatibleStructuredLlm
from .ports import StructuredLlmProvider


def build_llm_provider(settings: LlmSettings | None = None) -> StructuredLlmProvider:
    config = settings or LlmSettings()
    if config.provider in {"openai_compatible", "gemini"}:
        base_url = config.base_url
        api_key = config.api_key
        if config.provider == "gemini":
            base_url = base_url or "https://generativelanguage.googleapis.com/v1beta/openai"
            api_key = os.getenv("GEMINI_API_KEY", "") or api_key
        return OpenAICompatibleStructuredLlm(base_url=base_url, api_key=api_key, model=config.model)
    return HeuristicStructuredLlm()
