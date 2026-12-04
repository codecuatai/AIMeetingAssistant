"""Kiểm thử quản trị doanh nghiệp (phòng ban, duyệt/xóa nhân viên) và cô lập dữ liệu cuộc họp."""

import pytest
from fastapi.testclient import TestClient

from core.config import settings
from main import app


@pytest.fixture(autouse=True)
def _enable_public_reg_for_org_isolation_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "public_registration_enabled", True)


def _register_enterprise(
    client: TestClient,
    *,
    email: str,
    org_name: str,
    departments: list[str],
    require_voice_enrollment: bool = False,
) -> dict:
    resp = client.post(
        "/api/v1/auth/register-organization",
        json={
            "workspaceType": "ENTERPRISE",
            "organizationName": org_name,
            "departments": departments,
            "adminEmail": email,
            "password": "AdminPassword123!",
            "displayName": "Org Admin",
            "requireVoiceEnrollment": require_voice_enrollment,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _register_member(client: TestClient, *, company_code: str, department_id: str, email: str, name: str) -> dict:
    resp = client.post(
        "/api/v1/auth/register-member",
        json={
            "companyCode": company_code,
            "departmentId": department_id,
            "email": email,
            "password": "MemberPassword123!",
            "displayName": name,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_unauthenticated_requests_to_org_and_meetings_are_rejected() -> None:
    """Mọi route /org và /meetings đều yêu cầu Bearer JWT hợp lệ."""
    with TestClient(app) as client:
        assert client.get("/api/v1/org").status_code == 401
        assert client.get("/api/v1/meetings").status_code == 401
        assert client.post(
            "/api/v1/meetings",
            json={"title": "No Auth", "anchorDatetime": "2026-11-24T10:00:00Z"},
        ).status_code == 401


def test_org_admin_department_crud_and_code_rotation() -> None:
    """Admin doanh nghiệp quản lý phòng ban, xoay mã doanh nghiệp và không đụng được org khác."""
    with TestClient(app) as client:
        org_a = _register_enterprise(
            client,
            email="admin.a.dept@corp.local",
            org_name="Công ty A",
            departments=["Ban Nhân sự", "Ban Sale"],
        )
        org_b = _register_enterprise(
            client,
            email="admin.b.dept@corp.local",
            org_name="Công ty B",
            departments=["Ban Tài chính"],
        )
        headers_a = {"Authorization": f"Bearer {org_a['accessToken']}"}
        headers_b = {"Authorization": f"Bearer {org_b['accessToken']}"}

        # Xem thông tin tổ chức + xoay mã mời
        detail = client.get("/api/v1/org", headers=headers_a)
        assert detail.status_code == 200
        old_code = detail.json()["companyCode"]
        assert len(detail.json()["departments"]) == 2

        rotated = client.post("/api/v1/org/company-code/rotate", headers=headers_a)
        assert rotated.status_code == 200
        new_code = rotated.json()["companyCode"]
        assert new_code != old_code
        assert client.get(f"/api/v1/organizations/lookup?code={old_code}").status_code == 404
        assert client.get(f"/api/v1/organizations/lookup?code={new_code}").status_code == 200

        # Tạo phòng ban mới & chặn trùng tên
        created = client.post("/api/v1/org/departments", json={"name": "Ban Công nghệ"}, headers=headers_a)
        assert created.status_code == 201
        dept_id = created.json()["id"]
        dup = client.post("/api/v1/org/departments", json={"name": "ban công nghệ"}, headers=headers_a)
        assert dup.status_code == 409

        # Đổi tên phòng ban
        renamed = client.patch(
            f"/api/v1/org/departments/{dept_id}",
            json={"name": "Ban CNTT"},
            headers=headers_a,
        )
        assert renamed.status_code == 200
        assert renamed.json()["name"] == "Ban CNTT"

        # Admin Công ty B không sửa/xóa được phòng ban của Công ty A
        assert (
            client.patch(
                f"/api/v1/org/departments/{dept_id}",
                json={"name": "Hack"},
                headers=headers_b,
            ).status_code
            == 404
        )
        assert client.delete(f"/api/v1/org/departments/{dept_id}", headers=headers_b).status_code == 404

        # Xóa phòng ban trống thành công
        assert client.delete(f"/api/v1/org/departments/{dept_id}", headers=headers_a).status_code == 204


def test_member_approval_removal_and_department_delete_guard() -> None:
    """Admin duyệt nhân viên PENDING, không cho xóa admin cuối, và xóa nhân viên thu hồi token ngay."""
    with TestClient(app) as client:
        org = _register_enterprise(
            client,
            email="admin.hr@corp.local",
            org_name="Doanh nghiệp Duyệt",
            departments=["Ban Nhân sự", "Ban Sale"],
        )
        admin_headers = {"Authorization": f"Bearer {org['accessToken']}"}
        code = org["user"]["companyCode"]
        depts = client.get("/api/v1/org/departments", headers=admin_headers).json()
        hr_dept_id = depts[0]["id"]
        sale_dept_id = depts[1]["id"]

        member = _register_member(
            client,
            company_code=code,
            department_id=hr_dept_id,
            email="staff.pending@corp.local",
            name="Nhân Viên Mới",
        )
        member_id = member["user"]["id"]
        member_headers = {"Authorization": f"Bearer {member['accessToken']}"}

        # Đang PENDING không truy cập được meetings và không vào được /org
        assert client.get("/api/v1/meetings", headers=member_headers).status_code == 403
        assert client.get("/api/v1/org", headers=member_headers).status_code == 403

        # Admin duyệt nhân viên -> ACTIVE
        approved = client.post(f"/api/v1/org/members/{member_id}/approve", headers=admin_headers)
        assert approved.status_code == 200
        assert approved.json()["membershipStatus"] == "ACTIVE"

        # Nhân viên ACTIVE truy cập meetings bình thường nhưng vẫn không có quyền /org
        assert client.get("/api/v1/meetings", headers=member_headers).status_code == 200
        assert client.get("/api/v1/org", headers=member_headers).status_code == 403

        # Phòng ban đang có nhân viên active không thể xóa nếu không bật unassignMembers
        assert client.delete(f"/api/v1/org/departments/{hr_dept_id}", headers=admin_headers).status_code == 409

        # Admin chuyển phòng ban cho nhân viên sang Ban Sale
        moved = client.patch(
            f"/api/v1/org/members/{member_id}",
            json={"departmentId": sale_dept_id},
            headers=admin_headers,
        )
        assert moved.status_code == 200
        assert moved.json()["departmentName"] == "Ban Sale"

        # Không thể xóa Admin duy nhất đang hoạt động
        assert client.delete(f"/api/v1/org/members/{org['user']['id']}", headers=admin_headers).status_code == 409

        # Admin xóa nhân viên -> token cũ của nhân viên bị chặn ngay với 403 ACCOUNT_REMOVED
        removed = client.delete(f"/api/v1/org/members/{member_id}", headers=admin_headers)
        assert removed.status_code == 200
        assert removed.json()["membershipStatus"] == "REMOVED"

        blocked = client.get("/api/v1/meetings", headers=member_headers)
        assert blocked.status_code == 403
        assert blocked.json()["detail"]["code"] == "ACCOUNT_REMOVED"


def test_cross_organization_and_department_meeting_isolation() -> None:
    """Cô lập cuộc họp giữa các doanh nghiệp và theo phạm vi ORG_ALL / DEPARTMENT / PRIVATE."""
    with TestClient(app) as client:
        org_a = _register_enterprise(
            client,
            email="admin.a.iso@corp.local",
            org_name="Org Alpha",
            departments=["Ban Sale", "Ban CNTT"],
        )
        org_b = _register_enterprise(
            client,
            email="admin.b.iso@corp.local",
            org_name="Org Beta",
            departments=["Ban Pháp chế"],
        )
        headers_a_admin = {"Authorization": f"Bearer {org_a['accessToken']}"}
        headers_b_admin = {"Authorization": f"Bearer {org_b['accessToken']}"}

        depts_a = client.get("/api/v1/org/departments", headers=headers_a_admin).json()
        sale_id = depts_a[0]["id"]
        it_id = depts_a[1]["id"]

        sale_user = _register_member(
            client,
            company_code=org_a["user"]["companyCode"],
            department_id=sale_id,
            email="sale.user@corp.local",
            name="Sale Staff",
        )
        it_user = _register_member(
            client,
            company_code=org_a["user"]["companyCode"],
            department_id=it_id,
            email="it.user@corp.local",
            name="IT Staff",
        )
        client.post(f"/api/v1/org/members/{sale_user['user']['id']}/approve", headers=headers_a_admin)
        client.post(f"/api/v1/org/members/{it_user['user']['id']}/approve", headers=headers_a_admin)

        headers_sale = {"Authorization": f"Bearer {sale_user['accessToken']}"}
        headers_it = {"Authorization": f"Bearer {it_user['accessToken']}"}

        # Tạo 3 cuộc họp ở Org Alpha: mặc định (ORG_ALL), DEPARTMENT (Ban Sale), PRIVATE (của Admin)
        m_org = client.post(
            "/api/v1/meetings",
            json={"title": "All Hands", "anchorDatetime": "2026-11-24T09:00:00Z"},
            headers=headers_a_admin,
        )
        assert m_org.status_code == 201
        assert m_org.json()["visibility"] == "ORG_ALL"
        m_org_id = m_org.json()["meetingId"]

        m_sale = client.post(
            "/api/v1/meetings",
            json={
                "title": "Họp Ban Sale",
                "anchorDatetime": "2026-11-24T10:00:00Z",
                "departmentId": sale_id,
                "visibility": "DEPARTMENT",
            },
            headers=headers_a_admin,
        )
        assert m_sale.status_code == 201
        m_sale_id = m_sale.json()["meetingId"]

        m_priv = client.post(
            "/api/v1/meetings",
            json={
                "title": "Họp Kín Admin",
                "anchorDatetime": "2026-11-24T11:00:00Z",
                "visibility": "PRIVATE",
            },
            headers=headers_a_admin,
        )
        assert m_priv.status_code == 201
        m_priv_id = m_priv.json()["meetingId"]

        # Nhân viên Sale xem được ORG_ALL + DEPARTMENT(Ban Sale), không xem được PRIVATE
        sale_list_ids = {item["meetingId"] for item in client.get("/api/v1/meetings", headers=headers_sale).json()["items"]}
        assert m_org_id in sale_list_ids
        assert m_sale_id in sale_list_ids
        assert m_priv_id not in sale_list_ids

        # Nhân viên CNTT chỉ xem được ORG_ALL, bị chặn 403 trên DEPARTMENT(Ban Sale) và PRIVATE
        it_list_ids = {item["meetingId"] for item in client.get("/api/v1/meetings", headers=headers_it).json()["items"]}
        assert it_list_ids == {m_org_id}
        assert client.get(f"/api/v1/meetings/{m_sale_id}", headers=headers_it).status_code == 403
        assert client.get(f"/api/v1/meetings/{m_priv_id}", headers=headers_it).status_code == 403

        # Admin doanh nghiệp B hoàn toàn không thấy và không truy cập được cuộc họp của doanh nghiệp A (404)
        beta_ids = {item["meetingId"] for item in client.get("/api/v1/meetings", headers=headers_b_admin).json()["items"]}
        assert m_org_id not in beta_ids
        assert client.get(f"/api/v1/meetings/{m_org_id}", headers=headers_b_admin).status_code == 404
        assert client.delete(f"/api/v1/meetings/{m_org_id}", headers=headers_b_admin).status_code == 404
