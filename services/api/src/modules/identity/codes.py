"""Tiện ích sinh mã doanh nghiệp và chuẩn hóa slug phòng ban."""

from __future__ import annotations

import re
import secrets
import unicodedata

_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def generate_company_code(workspace_type: str) -> str:
    """Sinh mã doanh nghiệp/team ngắn gọn, tránh ký tự dễ nhầm lẫn (0/O, 1/I/L)."""
    prefix = "ENT" if workspace_type == "ENTERPRISE" else "TEAM"
    suffix = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
    return f"{prefix}-{suffix}"


def normalize_company_code(code: str) -> str:
    """Chuẩn hóa mã doanh nghiệp người dùng nhập vào."""
    return code.strip().upper()


def slugify_name(name: str) -> str:
    """Chuyển tên tiếng Việt có dấu thành slug ASCII ổn định."""
    replaced = name.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", replaced)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return slug or "department"


def unique_department_slug(name: str, existing_slugs: set[str]) -> str:
    """Sinh slug phòng ban không trùng trong tập slug hiện có."""
    base_slug = slugify_name(name)
    slug = base_slug
    suffix = 2
    while slug in existing_slugs:
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    existing_slugs.add(slug)
    return slug
