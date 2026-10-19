from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class UserRecord:
    id: str
    email: str
    password_hash: str | None
    display_name: str
    organization_id: str
    organization_name: str
    role: str
