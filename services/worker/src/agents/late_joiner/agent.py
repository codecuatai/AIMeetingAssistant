from collections.abc import Mapping
from typing import Protocol


class LateJoinerAgent(Protocol):
    def create_briefing(self, transcript: str, *, until_seconds: float) -> Mapping[str, object]: ...
