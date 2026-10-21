"""Adapter dịch văn bản; chọn adapter theo cấu hình runtime."""

from .identity import IdentityTranslationProvider


def build_translation_provider(settings: object):
    """Tạo bản dịch nhà cung cấp từ dữ liệu đầu vào."""
    return IdentityTranslationProvider()
