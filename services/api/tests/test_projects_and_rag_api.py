"""Kiểm thử phân quyền Dự án (Projects), tổng hợp Việc cần làm/Quyết định và Hỏi đáp xuyên cuộc họp (Project RAG)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from core.security import hash_password
from dependencies import identity_repository
from main import app


def _bootstrap_org(client: TestClient, email: str, org_name: str) -> tuple[str, dict[str, str]]:
    admin = identity_repository.create_organization_account(
        workspace_type="ENTERPRISE",
        organization_name=org_name,
        departments=["Kỹ thuật", "Kinh doanh"],
        email=email,
        password_hash=hash_password("Password123!"),
        display_name="Admin Org",
        require_member_approval=False,
        require_voice_enrollment=False,
        role="ADMIN",
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login.status_code == 200, login.text
    return admin.organization_id, {"Authorization": f"Bearer {login.json()['accessToken']}"}


def _provision_member(
    client: TestClient,
    admin_headers: dict[str, str],
    department_id: str,
    email: str,
    display_name: str,
    *,
    role: str = "MEMBER",
) -> tuple[str, dict[str, str]]:
    res = client.post(
        "/api/v1/org/members",
        headers=admin_headers,
        json={
            "displayName": display_name,
            "email": email,
            "departmentId": department_id,
            "role": role,
            "temporaryPassword": "Password123!",
            "mustChangePassword": False,
        },
    )
    assert res.status_code == 201, res.text
    member_id = res.json()["member"]["userId"]
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login.status_code == 200, login.text
    return member_id, {"Authorization": f"Bearer {login.json()['accessToken']}"}


def test_projects_permissions_rollup_and_project_rag() -> None:
    client = TestClient(app)
    _org_id, admin_headers = _bootstrap_org(client, "proj-admin@example.com", "Công ty Dự án Test")

    org_detail = client.get("/api/v1/org", headers=admin_headers).json()
    dept_id = org_detail["departments"][0]["id"]

    mgr_a_id, mgr_a_headers = _provision_member(
        client, admin_headers, dept_id, "mgr-a@example.com", "Manager A", role="MANAGER"
    )
    mgr_b_id, mgr_b_headers = _provision_member(
        client, admin_headers, dept_id, "mgr-b@example.com", "Manager B", role="MANAGER"
    )
    viewer_id, viewer_headers = _provision_member(
        client, admin_headers, dept_id, "viewer@example.com", "Viewer A", role="MEMBER"
    )

    # 1. Admin creates Project A (assigned to Manager A) and Project B (assigned to Manager B)
    proj_a_res = client.post(
        "/api/v1/projects",
        headers=admin_headers,
        json={
            "name": "Dự án Mobile App",
            "code": "APP-Q4",
            "description": "Phát triển ứng dụng di động",
            "managerUserId": mgr_a_id,
        },
    )
    assert proj_a_res.status_code == 201, proj_a_res.text
    proj_a_id = proj_a_res.json()["id"]

    proj_b_res = client.post(
        "/api/v1/projects",
        headers=admin_headers,
        json={
            "name": "Dự án ERP Nội bộ",
            "code": "ERP-01",
            "managerUserId": mgr_b_id,
        },
    )
    assert proj_b_res.status_code == 201
    proj_b_id = proj_b_res.json()["id"]

    # 2. Manager A adds Viewer A to Project A
    add_viewer = client.post(
        f"/api/v1/projects/{proj_a_id}/members",
        headers=mgr_a_headers,
        json={"userId": viewer_id, "role": "VIEWER"},
    )
    assert add_viewer.status_code == 201, add_viewer.text

    # 3. Manager B is isolated from Project A
    assert client.get(f"/api/v1/projects/{proj_a_id}", headers=mgr_b_headers).status_code == 403
    assert client.post(
        f"/api/v1/projects/{proj_a_id}/chat",
        headers=mgr_b_headers,
        json={"question": "Tiến độ thế nào?"},
    ).status_code == 403

    # 4. Viewer A cannot create a meeting in Project A (403)
    viewer_create = client.post(
        "/api/v1/meetings",
        headers=viewer_headers,
        json={
            "title": "Họp trái phép",
            "anchorDatetime": "2026-12-01T09:00:00Z",
            "operationalMode": "HYBRID_AUDIT",
            "projectId": proj_a_id,
        },
    )
    assert viewer_create.status_code == 403

    # 5. Manager A creates 2 meetings in Project A and processes them with decisions & actions
    m1_res = client.post(
        "/api/v1/meetings",
        headers=mgr_a_headers,
        json={
            "title": "Họp Sprint 1 - Kiến trúc",
            "anchorDatetime": "2026-12-01T09:00:00Z",
            "operationalMode": "HYBRID_AUDIT",
            "projectId": proj_a_id,
        },
    )
    assert m1_res.status_code == 201, m1_res.text
    m1_id = m1_res.json()["meetingId"]

    p1 = client.post(
        f"/api/v1/meetings/{m1_id}/process",
        headers=mgr_a_headers,
        json={
            "overview": "Chốt công nghệ Flutter cho app di động.",
            "utterances": [
                {
                    "sourceId": "s1",
                    "startTime": 5.0,
                    "endTime": 14.0,
                    "speakerLabel": "SPEAKER_00",
                    "text": "Chúng ta thống nhất dùng Flutter cho ứng dụng Mobile App và giao anh Minh dựng khung đăng nhập.",
                }
            ],
            "finalDecisions": [
                {
                    "decisionId": "dec-1",
                    "status": "FINAL",
                    "statement": "Dùng Flutter cho ứng dụng Mobile App",
                    "sourceIds": ["s1"],
                    "exactQuote": "Chúng ta thống nhất dùng Flutter cho ứng dụng Mobile App và giao anh Minh dựng khung đăng nhập.",
                }
            ],
            "actionItems": [
                {
                    "taskId": "task-1",
                    "taskDescription": "Dựng khung đăng nhập Flutter",
                    "assignee": "Anh Minh",
                    "priority": "HIGH",
                    "category": "ENGINEERING",
                    "sourceIds": ["s1"],
                    "exactQuote": "Chúng ta thống nhất dùng Flutter cho ứng dụng Mobile App và giao anh Minh dựng khung đăng nhập.",
                }
            ],
        },
    )
    assert p1.status_code == 200, p1.text

    m2_res = client.post(
        "/api/v1/meetings",
        headers=mgr_a_headers,
        json={
            "title": "Họp Sprint 2 - Thanh toán",
            "anchorDatetime": "2026-12-08T09:00:00Z",
            "operationalMode": "HYBRID_AUDIT",
            "projectId": proj_a_id,
        },
    )
    assert m2_res.status_code == 201
    m2_id = m2_res.json()["meetingId"]

    p2 = client.post(
        f"/api/v1/meetings/{m2_id}/process",
        headers=mgr_a_headers,
        json={
            "overview": "Chốt cổng thanh toán VNPay và giao chị Lan kiểm thử.",
            "utterances": [
                {
                    "sourceId": "s1",
                    "startTime": 20.0,
                    "endTime": 32.0,
                    "speakerLabel": "SPEAKER_01",
                    "text": "Tuần này chốt tích hợp cổng thanh toán VNPay và giao chị Lan viết kịch bản kiểm thử.",
                }
            ],
            "finalDecisions": [
                {
                    "decisionId": "dec-2",
                    "status": "FINAL",
                    "statement": "Tích hợp cổng thanh toán VNPay",
                    "sourceIds": ["s1"],
                    "exactQuote": "Tuần này chốt tích hợp cổng thanh toán VNPay và giao chị Lan viết kịch bản kiểm thử.",
                }
            ],
            "actionItems": [
                {
                    "taskId": "task-2",
                    "taskDescription": "Viết kịch bản kiểm thử VNPay",
                    "assignee": "Chị Lan",
                    "priority": "MEDIUM",
                    "category": "QA",
                    "sourceIds": ["s1"],
                    "exactQuote": "Tuần này chốt tích hợp cổng thanh toán VNPay và giao chị Lan viết kịch bản kiểm thử.",
                }
            ],
        },
    )
    assert p2.status_code == 200, p2.text

    # Manager B creates a secret meeting in Project B (must never leak into Project A chat)
    mb_res = client.post(
        "/api/v1/meetings",
        headers=mgr_b_headers,
        json={
            "title": "Họp mật ERP",
            "anchorDatetime": "2026-12-09T09:00:00Z",
            "operationalMode": "HYBRID_AUDIT",
            "projectId": proj_b_id,
        },
    )
    assert mb_res.status_code == 201
    mb_id = mb_res.json()["meetingId"]
    client.post(
        f"/api/v1/meetings/{mb_id}/process",
        headers=mgr_b_headers,
        json={
            "overview": "Bí mật ERP",
            "utterances": [
                {
                    "sourceId": "s1",
                    "startTime": 1.0,
                    "endTime": 5.0,
                    "speakerLabel": "SPEAKER_00",
                    "text": "Mật mã nội bộ ERP là OMEGA-999.",
                }
            ],
            "actionItems": [],
        },
    )

    # 6. Verify Rollup Actions & Decisions across BOTH meetings of Project A (Viewer A can view!)
    actions_res = client.get(f"/api/v1/projects/{proj_a_id}/actions", headers=viewer_headers)
    assert actions_res.status_code == 200
    actions = actions_res.json()
    assert len(actions) == 2
    assert {a["meetingId"] for a in actions} == {m1_id, m2_id}

    decisions_res = client.get(f"/api/v1/projects/{proj_a_id}/decisions", headers=viewer_headers)
    assert decisions_res.status_code == 200
    decisions = decisions_res.json()
    assert len(decisions) == 2
    assert {d["meetingId"] for d in decisions} == {m1_id, m2_id}

    # 7. Verify Project-level RAG answers across meetings with cross-meeting citations & no cross-project leak
    chat_res = client.post(
        f"/api/v1/projects/{proj_a_id}/chat",
        headers=viewer_headers,
        json={"question": "Dự án Mobile App đã chốt dùng Flutter và cổng thanh toán nào?"},
    )
    assert chat_res.status_code == 200, chat_res.text
    chat_body = chat_res.json()
    assert chat_body["projectId"] == proj_a_id
    assert "OMEGA-999" not in chat_body["answer"]
    assert len(chat_body["citations"]) >= 1
    cited_meeting_ids = {c["meetingId"] for c in chat_body["citations"]}
    assert cited_meeting_ids.issubset({m1_id, m2_id})
    assert mb_id not in cited_meeting_ids
