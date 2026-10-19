from collections.abc import Mapping
from typing import Protocol


class ExtractorAgent(Protocol):
    def extract(self, transcript: str, *, schema_version: str) -> Mapping[str, object]: ...
