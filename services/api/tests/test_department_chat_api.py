"""Kiểm thử tính năng Trò chuyện nội bộ theo Doanh nghiệp (# Chung) & Phòng ban (Phase 1)."""

from __future__ import annotations

import io
import math
import struct
import wave

import pytest
from fastapi.testclient import TestClient

from core.config import settings
from main import app
from modules.voice import enrollment as voice_enrollment


@pytest.fixture(autouse=True)
def _enable_public_reg_for_legacy_chat_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "public_registration_enabled", True)


def _make_wav(duration_seconds: float = 6.0, sample_rate: int = 16_000) -> bytes:
    count = int(duration_seconds * sample_rate)
    samples = [
        int(8000 * math.sin(2.0 * math.pi * 440.0 * idx / sample_rate)) for idx in range(count)
    ]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(struct.pack(f"<{count}h", *samples))
    return buf.getvalue()


def _patch_fake_embed(monkeypatch) -> None:
    vec = [0.0] * 256
    vec[0] = 1.0

    async def fake_embed(_pcm: bytes, _rate: int) -> list[float]:
        return list(vec)

    monkeypatch.setattr(voice_enrollment, "build_http_embedder", lambda *_a, **_kw: fake_embed)


def _create_enterprise(client: TestClient, suffix: str) -> tuple[dict, dict[str, str], dict[str, str]]:
    org = client.post(
        "/api/v1/auth/register-organization",
        json={
            "workspaceType": "ENTERPRISE",
            "organizationName": f"Chat Corp {suffix}",
            "departments": ["Kỹ thuật", "Thiết kế"],
            "adminEmail": f"admin.chat.{suffix}@corp.local",
            "password": "AdminPassword123!",
            "displayName": "Quản trị viên",
        },
    ).json()
    admin_headers = {"Authorization": f"Bearer {org['accessToken']}"}
    depts = client.get("/api/v1/org/departments", headers=admin_headers).json()
    dept_map = {d["name"]: d["id"] for d in depts}
    return org, admin_headers, dept_map


def _register_and_activate_member(
    client: TestClient,
    *,
    company_code: str,
    department_id: str,
    email: str,
    display_name: str,
    admin_headers: dict[str, str],
) -> tuple[dict, dict[str, str]]:
    member = client.post(
        "/api/v1/auth/register-member",
        json={
            "companyCode": company_code,
            "departmentId": department_id,
            "email": email,
            "password": "MemberPassword123!",
            "displayName": display_name,
        },
    ).json()
    headers = {"Authorization": f"Bearer {member['accessToken']}"}
    assert client.post(f"/api/v1/org/members/{member['user']['id']}/approve", headers=admin_headers).status_code == 200
    assert (
        client.post(
            "/api/v1/users/me/voice-profile",
            content=_make_wav(6.0),
            headers={**headers, "Content-Type": "audio/wav"},
        ).status_code
        == 201
    )
    return member, headers


def test_chat_auto_provision_approval_announcement_and_isolation(monkeypatch) -> None:
    """Tự tạo kênh # Chung (chỉ Admin nhắn mặc định) + phòng ban, đồng bộ duyệt nhân viên và cô lập phòng ban/doanh nghiệp."""
    _patch_fake_embed(monkeypatch)
    with TestClient(app) as client:
        org_a, admin_a, depts_a = _create_enterprise(client, "iso-a")
        org_b, admin_b, depts_b = _create_enterprise(client, "iso-b")

        # Admin A thấy đủ 3 kênh: # Chung (chỉ Admin nhắn mặc định) + Kỹ thuật + Thiết kế
        admin_channels = client.get("/api/v1/chat/channels", headers=admin_a).json()
        assert len(admin_channels) == 3
        general_a = next(c for c in admin_channels if c["channelType"] == "ORG_GENERAL")
        tech_a = next(c for c in admin_channels if c["departmentId"] == depts_a["Kỹ thuật"])
        design_a = next(c for c in admin_channels if c["departmentId"] == depts_a["Thiết kế"])
        assert general_a["isAnnouncementOnly"] is True
        assert general_a["canPost"] is True
        assert tech_a["isAnnouncementOnly"] is False
        assert design_a["isAnnouncementOnly"] is False

        # Nhân viên Văn Tài đăng ký phòng Kỹ thuật -> đang PENDING bị chặn 403
        pending_tai = client.post(
            "/api/v1/auth/register-member",
            json={
                "companyCode": org_a["user"]["companyCode"],
                "departmentId": depts_a["Kỹ thuật"],
                "email": "vantai.chat@corp.local",
                "password": "MemberPassword123!",
                "displayName": "Văn Tài",
            },
        ).json()
        tai_headers = {"Authorization": f"Bearer {pending_tai['accessToken']}"}
        blocked = client.get("/api/v1/chat/channels", headers=tai_headers)
        assert blocked.status_code == 403
        assert blocked.json()["detail"]["code"] == "MEMBERSHIP_PENDING"

        # Admin duyệt + Văn Tài enroll giọng nói -> tự vào # Chung và # Kỹ thuật (không thấy # Thiết kế)
        assert client.post(f"/api/v1/org/members/{pending_tai['user']['id']}/approve", headers=admin_a).status_code == 200
        assert (
            client.post(
                "/api/v1/users/me/voice-profile",
                content=_make_wav(6.0),
                headers={**tai_headers, "Content-Type": "audio/wav"},
            ).status_code
            == 201
        )

        tai_channels = client.get("/api/v1/chat/channels", headers=tai_headers).json()
        assert {c["id"] for c in tai_channels} == {general_a["id"], tech_a["id"]}
        tai_general = next(c for c in tai_channels if c["id"] == general_a["id"])
        assert tai_general["canPost"] is False

        # Kênh Kỹ thuật tự có tin SYSTEM chào mừng Văn Tài
        tech_msgs = client.get(f"/api/v1/chat/channels/{tech_a['id']}/messages", headers=tai_headers).json()
        assert any(
            m["messageType"] == "SYSTEM" and "Văn Tài" in m["content"] for m in tech_msgs["items"]
        )

        # Nhân viên không được nhắn vào # Chung khi đang bật isAnnouncementOnly
        forbid_gen = client.post(
            f"/api/v1/chat/channels/{general_a['id']}/messages",
            json={"content": "Xin chào toàn công ty"},
            headers=tai_headers,
        )
        assert forbid_gen.status_code == 403
        assert forbid_gen.json()["detail"]["code"] == "CHANNEL_ANNOUNCEMENT_ONLY"

        # Admin nhắn vào # Chung bình thường -> 201
        ann = client.post(
            f"/api/v1/chat/channels/{general_a['id']}/messages",
            json={"content": "Thông báo lịch họp tuần mới"},
            headers=admin_a,
        )
        assert ann.status_code == 201

        # Admin tắt isAnnouncementOnly -> nhân viên nhắn vào # Chung thành công
        toggled = client.patch(
            f"/api/v1/chat/channels/{general_a['id']}",
            json={"isAnnouncementOnly": False},
            headers=admin_a,
        )
        assert toggled.status_code == 200
        assert toggled.json()["isAnnouncementOnly"] is False
        assert (
            client.post(
                f"/api/v1/chat/channels/{general_a['id']}/messages",
                json={"content": "Đã nhận thông báo ạ!"},
                headers=tai_headers,
            ).status_code
            == 201
        )

        # Cô lập phòng ban: Văn Tài không vào được # Thiết kế -> 403
        assert (
            client.get(f"/api/v1/chat/channels/{design_a['id']}/messages", headers=tai_headers).status_code
            == 403
        )

        # Cô lập doanh nghiệp: Nhân viên doanh nghiệp B không thấy/đọc được kênh doanh nghiệp A -> 404
        _, other_headers = _register_and_activate_member(
            client,
            company_code=org_b["user"]["companyCode"],
            department_id=depts_b["Kỹ thuật"],
            email="other.chat@corp.local",
            display_name="Khách B",
            admin_headers=admin_b,
        )
        assert (
            client.get(f"/api/v1/chat/channels/{tech_a['id']}/messages", headers=other_headers).status_code
            == 404
        )


def test_chat_unread_pagination_delete_transfer_and_ws_revocation(monkeypatch) -> None:
    """Kiểm tra đếm chưa đọc, phân trang, thu hồi tin, đổi phòng ban và WebSocket realtime + thu hồi phiên."""
    _patch_fake_embed(monkeypatch)
    with TestClient(app) as client:
        org, admin_headers, depts = _create_enterprise(client, "rt")
        tai, tai_headers = _register_and_activate_member(
            client,
            company_code=org["user"]["companyCode"],
            department_id=depts["Kỹ thuật"],
            email="tai.rt@corp.local",
            display_name="Văn Tài",
            admin_headers=admin_headers,
        )
        linh, linh_headers = _register_and_activate_member(
            client,
            company_code=org["user"]["companyCode"],
            department_id=depts["Kỹ thuật"],
            email="linh.rt@corp.local",
            display_name="Gia Linh",
            admin_headers=admin_headers,
        )

        admin_channels = client.get("/api/v1/chat/channels", headers=admin_headers).json()
        tech_ch = next(c for c in admin_channels if c["departmentId"] == depts["Kỹ thuật"])
        design_ch = next(c for c in admin_channels if c["departmentId"] == depts["Thiết kế"])

        # Văn Tài gửi 3 tin nhắn vào # Kỹ thuật
        sent_ids: list[str] = []
        for idx in range(1, 4):
            resp = client.post(
                f"/api/v1/chat/channels/{tech_ch['id']}/messages",
                json={"content": f"Tin nhắn số {idx} từ Văn Tài"},
                headers=tai_headers,
            )
            assert resp.status_code == 201
            sent_ids.append(resp.json()["id"])

        # Gia Linh thấy unreadCount == 3, đánh dấu đã đọc -> về 0
        linh_channels = client.get("/api/v1/chat/channels", headers=linh_headers).json()
        linh_tech = next(c for c in linh_channels if c["id"] == tech_ch["id"])
        assert linh_tech["unreadCount"] == 3
        read_resp = client.post(
            f"/api/v1/chat/channels/{tech_ch['id']}/read",
            json={"lastReadMessageId": sent_ids[-1]},
            headers=linh_headers,
        )
        assert read_resp.status_code == 200 and read_resp.json()["unreadCount"] == 0

        # Phân trang cursor (limit=2) và tìm kiếm từ khóa
        page1 = client.get(
            f"/api/v1/chat/channels/{tech_ch['id']}/messages?limit=2",
            headers=linh_headers,
        ).json()
        assert len(page1["items"]) == 2
        assert page1["hasMore"] is True
        assert page1["nextCursor"]
        page2 = client.get(
            f"/api/v1/chat/channels/{tech_ch['id']}/messages?limit=2&before={page1['nextCursor']}",
            headers=linh_headers,
        ).json()
        assert len(page2["items"]) >= 1
        search_res = client.get(
            f"/api/v1/chat/channels/{tech_ch['id']}/messages?q=số 2",
            headers=linh_headers,
        ).json()
        assert len(search_res["items"]) == 1 and "số 2" in search_res["items"][0]["content"]

        # Gia Linh không thể xóa tin của Văn Tài (403); Văn Tài tự thu hồi được (200)
        assert (
            client.delete(
                f"/api/v1/chat/channels/{tech_ch['id']}/messages/{sent_ids[0]}",
                headers=linh_headers,
            ).status_code
            == 403
        )
        deleted = client.delete(
            f"/api/v1/chat/channels/{tech_ch['id']}/messages/{sent_ids[0]}",
            headers=tai_headers,
        )
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True

        # WebSocket realtime: Gia Linh mở WS, nhận tin mới từ Admin và bị thu hồi ngay khi bị xóa khỏi công ty
        with client.websocket_connect("/api/v1/chat/ws") as ws:
            ws.send_json({"type": "auth", "token": linh["accessToken"]})
            ready = ws.receive_json()
            assert ready["eventType"] == "chat.ready"
            assert tech_ch["id"] in ready["payload"]["channelIds"]

            # Admin nhắn vào # Kỹ thuật -> Gia Linh nhận realtime
            posted = client.post(
                f"/api/v1/chat/channels/{tech_ch['id']}/messages",
                json={"content": "Admin vào trao đổi cùng phòng Kỹ thuật"},
                headers=admin_headers,
            )
            assert posted.status_code == 201
            evt = ws.receive_json()
            assert evt["eventType"] == "message.created"
            assert evt["payload"]["message"]["content"] == "Admin vào trao đổi cùng phòng Kỹ thuật"

            # Admin chuyển Văn Tài sang phòng Thiết kế -> mất quyền Kỹ thuật, vào ngay Thiết kế
            moved = client.patch(
                f"/api/v1/org/members/{tai['user']['id']}",
                json={"departmentId": depts["Thiết kế"]},
                headers=admin_headers,
            )
            assert moved.status_code == 200
            assert (
                client.get(f"/api/v1/chat/channels/{tech_ch['id']}/messages", headers=tai_headers).status_code
                == 403
            )
            design_msgs = client.get(
                f"/api/v1/chat/channels/{design_ch['id']}/messages", headers=tai_headers
            )
            assert design_msgs.status_code == 200
            assert any("chuyển sang phòng Thiết kế" in m["content"] for m in design_msgs.json()["items"])

            # Admin xóa Gia Linh -> WS nhận membership.revoked ngay lập tức
            removed = client.delete(
                f"/api/v1/org/members/{linh['user']['id']}",
                headers=admin_headers,
            )
            assert removed.status_code == 200
            revoked = ws.receive_json()
            assert revoked["eventType"] == "membership.revoked"
            assert revoked["payload"]["reason"] == "ACCOUNT_REMOVED"
