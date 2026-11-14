"""Chuẩn hóa nhãn người nói về dạng 1-based (`SPEAKER_01`, `SPEAKER_02`, ...)."""

from __future__ import annotations

import re
from typing import Any

_SPEAKER_CODE_RE = re.compile(r"^SPEAKER_\d+$")


def normalize_one_based_speakers(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Đổi nhãn hệ thống (`SPEAKER_00`, `SPEAKER_01`...) theo thứ tự xuất hiện thành `SPEAKER_01`+."""
    mapping: dict[str, str] = {}
    next_index = 1
    normalized: list[dict[str, Any]] = []
    for row in rows:
        label = str(row.get("speakerLabel") or "SPEAKER_UNKNOWN")
        if label != "SPEAKER_UNKNOWN" and _SPEAKER_CODE_RE.match(label):
            mapped = mapping.get(label)
            if mapped is None:
                mapped = f"SPEAKER_{next_index:02d}"
                mapping[label] = mapped
                next_index += 1
            if mapped != label:
                normalized.append({**row, "speakerLabel": mapped})
                continue
        normalized.append(row)
    return normalized
