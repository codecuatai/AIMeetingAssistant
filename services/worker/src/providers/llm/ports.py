from collections.abc import Mapping, Sequence
from typing import Protocol


class StructuredLlmProvider(Protocol):
    def generate(self, prompt: str, *, schema_name: str, context: Sequence[str]) -> Mapping[str, object]: ...
