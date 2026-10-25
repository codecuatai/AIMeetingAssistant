"""Các tiện ích dùng chung để xoay vòng credential mà không làm lộ secret."""

from __future__ import annotations

from threading import Lock


class ApiKeyPool:
    """Chọn key theo vòng tròn; một request luôn dùng đúng một key."""

    def __init__(self, keys: tuple[str, ...] | list[str] | str = ()) -> None:
        if isinstance(keys, str):
            keys = (keys,)
        normalized = tuple(dict.fromkeys(key.strip() for key in keys if key and key.strip()))
        self._keys = normalized
        self._index = 0
        self._lock = Lock()

    @property
    def count(self) -> int:
        return len(self._keys)

    def next_key(self) -> str:
        """Trả key kế tiếp và không bao giờ ghi key vào log/exception."""
        if not self._keys:
            raise ValueError("Không có API key được cấu hình")
        with self._lock:
            key = self._keys[self._index]
            self._index = (self._index + 1) % len(self._keys)
            return key

    def __repr__(self) -> str:
        return f"ApiKeyPool(count={self.count})"
