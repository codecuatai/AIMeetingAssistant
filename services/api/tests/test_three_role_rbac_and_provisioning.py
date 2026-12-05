"""Kiểm thử toàn diện đặc tả 3 vai trò doanh nghiệp (ADMIN/MANAGER/MEMBER), cấp tài khoản & đổi mật khẩu."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from core.security import hash_password
from dependencies import identity_repository, identity_service
from main import app


def _bootstrap_admin(
    client: TestClient,
    *,
    email: str,
    org_name: str,
    departments: list[str],
    require_voice_enrollment: bool = False,
) -> tuple[dict, dict[str, str], dict[str, str]]:
    identity_repository.create_organization_account(
        workspace_type="ENTERPRISE",
        organization_name=org_name,
        departments=departments,
        email=email,
        password_hash=hash_password("AdminSecret123!"),
        display_name="Admin Doanh Nghiệp",
        require_member_approval=False,
        require_voice_enrollment=require_voice_enrollment,
        role="ADMIN",
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "AdminSecret123!"},
    )
    assert login.status_code == 200, login.text
    data = login.json()
    headers = {"Authorization": f"Bearer {data['accessToken']}"}
    depts = client.get("/api/v1/org/departments", headers=headers).json()
    return data, headers, {d["name"]: d["id"] for d in depts}


def test_only_three_roles_are_accepted_on_provisioning_and_updates() -> None:
    """Chỉ chấp nhận 3 vai trò ADMIN, MANAGER, MEMBER; các vai trò cũ bị từ chối 422."""
    with TestClient(app) as client:
        _, admin_headers, depts = _bootstrap_admin(
            client,
            email="admin.roles@enterprise.local",
            org_name="Enterprise 3 Roles",
            departments=["Kỹ thuật"],
        )

        for legacy_role in ("OWNER", "HOST", "PARTICIPANT", "REVIEWER"):
            resp = client.post(
                "/api/v1/org/members",
                headers=admin_headers,
                json={
                    "displayName": f"Legacy {legacy_role}",
                    "email": f"legacy.{legacy_role.lower()}@enterprise.local",
                    "departmentId": depts["Kỹ thuật"],
                    "role": legacy_role,
                },
            )
            assert resp.status_code == 422, f"{legacy_role}: {resp.text}"

        created = client.post(
            "/api/v1/org/members",
            headers=admin_headers,
            json={
                "displayName": "Nhân Viên Chuẩn",
                "email": "valid.member@enterprise.local",
                "departmentId": depts["Kỹ thuật"],
                "role": "MEMBER",
                "mustChangePassword": False,
            },
        )
        assert created.status_code == 201, created.text
        user_id = created.json()["member"]["userId"]

        for legacy_role in ("OWNER", "HOST", "PARTICIPANT", "REVIEWER"):
            upd = client.patch(
                f"/api/v1/org/members/{user_id}",
                headers=admin_headers,
                json={"role": legacy_role},
            )
            assert upd.status_code == 422


def test_admin_provisioning_forced_password_change_and_admin_reset() -> None:
    """Admin tạo tài khoản -> ACTIVE + mật khẩu tạm -> ép đổi mật khẩu lần đầu -> Admin đặt lại mật khẩu."""
    with TestClient(app) as client:
        _, admin_headers, depts = _bootstrap_admin(
            client,
            email="admin.prov@enterprise.local",
            org_name="Enterprise Provisioning",
            departments=["Sản phẩm"],
        )

        # 1. Admin cấp tài khoản nhân viên (tự sinh mật khẩu tạm, mustChangePassword=True)
        created_resp = client.post(
            "/api/v1/org/members",
            headers=admin_headers,
            json={
                "displayName": "Nguyễn Minh Anh",
                "email": "minhanh@enterprise.local",
                "departmentId": depts["Sản phẩm"],
                "role": "MEMBER",
            },
        )
        assert created_resp.status_code == 201, created_resp.text
        payload = created_resp.json()
        member = payload["member"]
        temp_password = payload["temporaryPassword"]
        assert member["membershipStatus"] == "ACTIVE"
        assert member["role"] == "MEMBER"
        assert member["mustChangePassword"] is True
        assert len(temp_password) >= 10

        # 2. Nhân viên đăng nhập bằng mật khẩu tạm -> bị chặn truy cập workspace cho tới khi đổi mật khẩu
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "minhanh@enterprise.local", "password": temp_password},
        )
        assert login_resp.status_code == 200, login_resp.text
        assert login_resp.json()["user"]["mustChangePassword"] is True
        member_headers = {"Authorization": f"Bearer {login_resp.json()['accessToken']}"}

        # /auth/me vẫn hoạt động để UI biết cần chuyển sang /account/password
        me = client.get("/api/v1/auth/me", headers=member_headers)
        assert me.status_code == 200
        assert me.json()["mustChangePassword"] is True

        # Các endpoint nghiệp vụ bị chặn 403 PASSWORD_CHANGE_REQUIRED
        for protected_path in ("/api/v1/meetings", "/api/v1/projects", "/api/v1/chat/channels"):
            blocked = client.get(protected_path, headers=member_headers)
            assert blocked.status_code == 403, f"{protected_path}: {blocked.text}"
            assert blocked.json()["detail"]["code"] == "PASSWORD_CHANGE_REQUIRED"

        # 3. Đổi mật khẩu sai mật khẩu hiện tại -> 400; trùng mật khẩu cũ -> 422
        wrong_cur = client.post(
            "/api/v1/auth/change-password",
            headers=member_headers,
            json={"currentPassword": "WrongPassword!", "newPassword": "NewPassword123!"},
        )
        assert wrong_cur.status_code == 400
        assert wrong_cur.json()["detail"]["code"] == "INVALID_CURRENT_PASSWORD"

        same_pwd = client.post(
            "/api/v1/auth/change-password",
            headers=member_headers,
            json={"currentPassword": temp_password, "newPassword": temp_password},
        )
        assert same_pwd.status_code == 422
        assert same_pwd.json()["detail"]["code"] == "PASSWORD_SAME_AS_CURRENT"

        # 4. Đổi mật khẩu hợp lệ -> mustChangePassword = False -> mở khóa workspace + tự có trong chat
        changed = client.post(
            "/api/v1/auth/change-password",
            headers=member_headers,
            json={"currentPassword": temp_password, "newPassword": "MyPersonalPass2026!"},
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["changed"] is True
        assert changed.json()["user"]["mustChangePassword"] is False

        # Mật khẩu tạm cũ không còn đăng nhập được; mật khẩu mới đăng nhập thành công
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "minhanh@enterprise.local", "password": temp_password},
            ).status_code
            == 401
        )
        relogin = client.post(
            "/api/v1/auth/login",
            json={"email": "minhanh@enterprise.local", "password": "MyPersonalPass2026!"},
        )
        assert relogin.status_code == 200
        member_headers = {"Authorization": f"Bearer {relogin.json()['accessToken']}"}

        # Đã vào được meetings & chat phòng ban
        assert client.get("/api/v1/meetings", headers=member_headers).status_code == 200
        channels = client.get("/api/v1/chat/channels", headers=member_headers).json()
        assert len(channels) == 2  # # Chung + Sản phẩm

        # 5. Admin đặt lại mật khẩu cho nhân viên -> lại bật mustChangePassword=True
        reset_resp = client.post(
            f"/api/v1/org/members/{member['userId']}/reset-password",
            headers=admin_headers,
            json={"mustChangePassword": True},
        )
        assert reset_resp.status_code == 200, reset_resp.text
        reset_data = reset_resp.json()
        new_temp = reset_data["temporaryPassword"]
        assert new_temp != "MyPersonalPass2026!"
        assert reset_data["mustChangePassword"] is True

        # Token cũ lập tức bị chặn 403 PASSWORD_CHANGE_REQUIRED và đăng nhập bằng mật khẩu mới
        blocked_after_reset = client.get("/api/v1/meetings", headers=member_headers)
        assert blocked_after_reset.status_code == 403
        assert blocked_after_reset.json()["detail"]["code"] == "PASSWORD_CHANGE_REQUIRED"

        login_after_reset = client.post(
            "/api/v1/auth/login",
            json={"email": "minhanh@enterprise.local", "password": new_temp},
        )
        assert login_after_reset.status_code == 200
        assert login_after_reset.json()["user"]["mustChangePassword"] is True


def test_three_role_permission_matrix_admin_manager_member() -> None:
    """Kiểm chứng ma trận phân quyền: MEMBER không được tạo/xử lý/duyệt/xóa họp; MANAGER không vào được /org."""
    with TestClient(app) as client:
        _, admin_headers, depts = _bootstrap_admin(
            client,
            email="admin.matrix@enterprise.local",
            org_name="Enterprise Matrix",
            departments=["Kỹ thuật"],
        )

        # Tạo 1 MANAGER và 1 MEMBER (không ép đổi mật khẩu để test quyền nhanh)
        mgr_created = client.post(
            "/api/v1/org/members",
            headers=admin_headers,
            json={
                "displayName": "Trưởng Phòng Kỹ Thuật",
                "email": "manager.matrix@enterprise.local",
                "departmentId": depts["Kỹ thuật"],
                "role": "MANAGER",
                "temporaryPassword": "ManagerPass123!",
                "mustChangePassword": False,
            },
        )
        assert mgr_created.status_code == 201
        mgr_login = client.post(
            "/api/v1/auth/login",
            json={"email": "manager.matrix@enterprise.local", "password": "ManagerPass123!"},
        )
        mgr_headers = {"Authorization": f"Bearer {mgr_login.json()['accessToken']}"}

        mem_created = client.post(
            "/api/v1/org/members",
            headers=admin_headers,
            json={
                "displayName": "Nhân Viên Kỹ Thuật",
                "email": "member.matrix@enterprise.local",
                "departmentId": depts["Kỹ thuật"],
                "role": "MEMBER",
                "temporaryPassword": "MemberPass123!",
                "mustChangePassword": False,
            },
        )
        assert mem_created.status_code == 201
        mem_login = client.post(
            "/api/v1/auth/login",
            json={"email": "member.matrix@enterprise.local", "password": "MemberPass123!"},
        )
        mem_headers = {"Authorization": f"Bearer {mem_login.json()['accessToken']}"}

        # ── 1. MANAGER: tạo cuộc họp & dự án thành công, nhưng bị chặn khỏi /org/* ──
        mgr_meeting = client.post(
            "/api/v1/meetings",
            headers=mgr_headers,
            json={
                "title": "Họp Sprint Kỹ Thuật",
                "anchorDatetime": "2026-12-05T09:00:00Z",
                "visibility": "ORG_ALL",
            },
        )
        assert mgr_meeting.status_code == 201, mgr_meeting.text
        meeting_id = mgr_meeting.json()["meetingId"]

        mgr_proj = client.post(
            "/api/v1/projects",
            headers=mgr_headers,
            json={"name": "Dự án Core Platform", "code": "CORE"},
        )
        assert mgr_proj.status_code == 201, mgr_proj.text
        project_id = mgr_proj.json()["id"]

        # MANAGER không truy cập được /org và không xóa được dự án
        for admin_only_call in (
            lambda: client.get("/api/v1/org", headers=mgr_headers),
            lambda: client.post(
                "/api/v1/org/members",
                headers=mgr_headers,
                json={"displayName": "Hack", "email": "hack@enterprise.local"},
            ),
            lambda: client.post(
                "/api/v1/org/departments",
                headers=mgr_headers,
                json={"name": "Phòng lậu"},
            ),
            lambda: client.delete(f"/api/v1/projects/{project_id}", headers=mgr_headers),
        ):
            r = admin_only_call()
            assert r.status_code == 403, r.text
            assert r.json()["detail"]["code"] == "ORG_ADMIN_REQUIRED"

        # ── 2. MEMBER: bị chặn tạo cuộc họp, ghi âm, upload, xử lý, duyệt, xóa, gán speaker, tạo dự án ──
        member_forbidden_calls = [
            lambda: client.post(
                "/api/v1/meetings",
                headers=mem_headers,
                json={"title": "Member Meeting", "anchorDatetime": "2026-12-05T10:00:00Z"},
            ),
            lambda: client.patch(
                f"/api/v1/meetings/{meeting_id}",
                headers=mem_headers,
                json={"title": "Đổi tên trái phép"},
            ),
            lambda: client.post(
                f"/api/v1/meetings/{meeting_id}/recording/start",
                headers=mem_headers,
            ),
            lambda: client.post(
                f"/api/v1/meetings/{meeting_id}/upload-session",
                headers=mem_headers,
                json={"filename": "audio.wav", "contentType": "audio/wav", "byteSize": 1024},
            ),
            lambda: client.post(
                f"/api/v1/meetings/{meeting_id}/review",
                headers=mem_headers,
                json={"decision": "CONFIRM"},
            ),
            lambda: client.post(
                f"/api/v1/meetings/{meeting_id}/speakers/SPEAKER_00/assign",
                headers=mem_headers,
                json={"displayName": "Người lạ"},
            ),
            lambda: client.post(
                f"/api/v1/meetings/{meeting_id}/speakers/merge",
                headers=mem_headers,
                json={"sourceSpeaker": "SPEAKER_01", "targetSpeaker": "SPEAKER_00"},
            ),
            lambda: client.delete(f"/api/v1/meetings/{meeting_id}", headers=mem_headers),
            lambda: client.post(
                "/api/v1/projects",
                headers=mem_headers,
                json={"name": "Dự án trái phép"},
            ),
            lambda: client.get("/api/v1/voice-directory", headers=mem_headers),
            lambda: client.get("/api/v1/voice-directory/00000000-0000-0000-0000-000000000000/sample", headers=mem_headers),
        ]
        for call in member_forbidden_calls:
            res = call()
            assert res.status_code == 403, res.text
            assert res.json()["detail"]["code"] == "MANAGER_OR_ADMIN_REQUIRED"

        # MANAGER & ADMIN vẫn truy cập được Danh bạ giọng nói; MEMBER vẫn truy cập được "Giọng nói của tôi"
        assert client.get("/api/v1/voice-directory", headers=mgr_headers).status_code == 200
        assert client.get("/api/v1/voice-directory", headers=admin_headers).status_code == 200
        assert client.get("/api/v1/users/me/voice-profile", headers=mem_headers).status_code == 200

        # MEMBER cũng bị chặn khỏi /org
        org_res = client.get("/api/v1/org", headers=mem_headers)
        assert org_res.status_code == 403
        assert org_res.json()["detail"]["code"] == "ORG_ADMIN_REQUIRED"

        # ── 3. MEMBER: được phép xem cuộc họp, xử lý action item & xuất biên bản ──
        assert client.get("/api/v1/meetings", headers=mem_headers).status_code == 200
        assert client.get(f"/api/v1/meetings/{meeting_id}", headers=mem_headers).status_code == 200

        # MANAGER xử lý cuộc họp để tạo biên bản có bằng chứng -> MEMBER xem & export thành công
        processed = client.post(
            f"/api/v1/meetings/{meeting_id}/process",
            headers=mgr_headers,
            json={
                "utterances": [
                    {
                        "sourceId": "s1",
                        "startTime": 0.0,
                        "endTime": 5.0,
                        "speakerLabel": "SPEAKER_00",
                        "text": "Chúng ta chốt lịch phát hành vào thứ Sáu và giao Minh kiểm thử.",
                    }
                ],
                "overview": "Chốt lịch phát hành bản mới.",
                "finalDecisions": [
                    {
                        "decisionId": "dec-1",
                        "statement": "Chốt lịch phát hành thứ Sáu",
                        "status": "FINAL",
                        "sourceIds": ["s1"],
                        "exactQuote": "Chúng ta chốt lịch phát hành vào thứ Sáu",
                    }
                ],
                "actionItems": [
                    {
                        "taskId": "task-1",
                        "taskDescription": "Kiểm thử bản phát hành",
                        "assignee": "Minh",
                        "priority": "HIGH",
                        "category": "QA",
                        "sourceIds": ["s1"],
                        "exactQuote": "giao Minh kiểm thử",
                    }
                ],
            },
        )
        assert processed.status_code == 200, processed.text

        assert client.get(f"/api/v1/meetings/{meeting_id}/summary", headers=mem_headers).status_code == 200
        exp = client.post(
            f"/api/v1/meetings/{meeting_id}/export",
            headers=mem_headers,
            json={"format": "markdown"},
        )
        assert exp.status_code == 200, exp.text

        # MANAGER duyệt biên bản & xóa cuộc họp do mình tạo thành công; ADMIN xóa dự án thành công
        assert (
            client.post(
                f"/api/v1/meetings/{meeting_id}/review",
                headers=mgr_headers,
                json={"decision": "CONFIRM"},
            ).status_code
            == 200
        )
        assert client.delete(f"/api/v1/meetings/{meeting_id}", headers=mgr_headers).status_code == 204
        assert client.delete(f"/api/v1/projects/{project_id}", headers=admin_headers).status_code == 204


def test_bootstrap_admin_is_idempotent() -> None:
    """Hàm ensure_bootstrap_admin không ghi đè hoặc tạo trùng nếu email admin đã tồn tại."""
    first = asyncio.run(
        identity_service.ensure_bootstrap_admin(
            organization_name="Bootstrap Corp",
            email="bootstrap.admin@enterprise.local",
            password="BootstrapPassword123!",
            display_name="Bootstrap Admin",
        )
    )
    assert first is not None
    assert first.role == "ADMIN"

    second = asyncio.run(
        identity_service.ensure_bootstrap_admin(
            organization_name="Bootstrap Corp",
            email="bootstrap.admin@enterprise.local",
            password="BootstrapPassword123!",
            display_name="Bootstrap Admin",
        )
    )
    assert second is not None
    assert second.id == first.id
    assert second.organization_id == first.organization_id
