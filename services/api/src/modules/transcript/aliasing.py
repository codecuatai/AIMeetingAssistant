"""Định danh nguồn trong bản chép lời; tạo định danh nguồn ổn định cho bản chép lời."""

from collections.abc import Iterable


def assign_source_aliases(utterance_ids: Iterable[str]) -> dict[str, str]:
    """Create deterministic meeting-local aliases without exposing internal UUIDs."""

    return {utterance_id: f"s{index}" for index, utterance_id in enumerate(utterance_ids, start=1)}
