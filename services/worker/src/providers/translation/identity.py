"""Adapter dịch văn bản; trả lại nguyên văn nội dung cần dịch."""

class IdentityTranslationProvider:
    """Triển khai danh tính bản dịch nhà cung cấp và quản lý các thao tác liên quan."""
    def translate(self, text: str, *, source_language: str, target_language: str) -> str:
        """Chuyển văn bản sang ngôn ngữ đích theo provider đã cấu hình."""
        return text
