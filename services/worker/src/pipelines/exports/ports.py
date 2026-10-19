from typing import Protocol


class Exporter(Protocol):
    def render(self, meeting_id: str, format_name: str, output_object_key: str) -> str: ...
