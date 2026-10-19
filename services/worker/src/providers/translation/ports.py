from typing import Protocol


class TranslationProvider(Protocol):
    def translate(self, text: str, *, source_language: str, target_language: str) -> str: ...
