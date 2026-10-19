from collections.abc import Mapping
from typing import Protocol


class VerifierAgent(Protocol):
    def verify(self, proposal: Mapping[str, object], transcript: str) -> Mapping[str, object]: ...
