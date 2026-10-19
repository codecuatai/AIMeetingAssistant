from typing import Protocol


class DeadlineNormalizer(Protocol):
    def normalize(self, phrase: str, anchor_datetime: str) -> str | None: ...
