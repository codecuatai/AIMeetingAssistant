"""Nhận diện lỗi hạn mức bằng trạng thái có cấu trúc, không dùng chuỗi lỗi/log."""

from urllib.error import HTTPError


class ApiQuotaError(RuntimeError):
    """API từ chối yêu cầu vì hết quota hoặc giới hạn tần suất."""


def is_quota_error(exc: BaseException) -> bool:
    """Chỉ HTTP 429/402 và lỗi quota đã chuẩn hóa được phép fallback.

    HTTP 401/403, lỗi mạng, 5xx và JSON lỗi vẫn được báo cho người vận hành.
    Không đọc hoặc ghi body có thể chứa credential của nhà cung cấp.
    """
    seen: set[int] = set()
    while id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, ApiQuotaError) or isinstance(exc, HTTPError) and exc.code in {402, 429}:
            return True
        cause = exc.__cause__
        if cause is None:
            return False
        exc = cause
    return False
