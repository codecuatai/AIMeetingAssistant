from urllib.error import HTTPError, URLError

import pytest

from ai_runtime import ApiQuotaError, is_quota_error


@pytest.mark.parametrize("status,expected", [(402, True), (429, True), (400, False), (401, False), (403, False), (500, False)])
def test_only_quota_http_statuses_trigger_fallback(status, expected):
    assert is_quota_error(HTTPError("https://api.test", status, "error", {}, None)) is expected


def test_wrapped_http_quota_and_sanitized_gemini_quota_are_detected():
    try:
        try:
            raise HTTPError("https://api.test", 429, "private", {}, None)
        except HTTPError as exc:
            raise RuntimeError("sanitized") from exc
    except RuntimeError as exc:
        assert is_quota_error(exc)
    assert is_quota_error(ApiQuotaError("quota"))
    assert not is_quota_error(URLError("HTTP 429 in untrusted text"))
