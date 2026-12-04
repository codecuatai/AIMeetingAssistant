"""Kiểm thử hành vi API và miền: xác thực API."""

from fastapi.testclient import TestClient

from core.config import settings
from main import app


def test_public_registration_and_lookup_disabled_by_default() -> None:
    """Mặc định chế độ doanh nghiệp tắt hoàn toàn tự đăng ký công khai và tra cứu mã công ty."""
    with TestClient(app) as client:
        for path, payload in (
            (
                "/api/v1/auth/register",
                {
                    "email": "blocked1@local.dev",
                    "password": "Password123!",
                    "displayName": "Blocked",
                },
            ),
            (
                "/api/v1/auth/register-organization",
                {
                    "workspaceType": "ENTERPRISE",
                    "organizationName": "Blocked Corp",
                    "departments": ["IT"],
                    "adminEmail": "blocked2@local.dev",
                    "password": "Password123!",
                    "displayName": "Blocked Admin",
                },
            ),
            (
                "/api/v1/auth/register-member",
                {
                    "companyCode": "ENT-TEST",
                    "email": "blocked3@local.dev",
                    "password": "Password123!",
                    "displayName": "Blocked Member",
                },
            ),
        ):
            resp = client.post(path, json=payload)
            assert resp.status_code == 403, f"{path}: {resp.text}"
            assert resp.json()["detail"]["code"] == "REGISTRATION_DISABLED"

        lookup = client.get("/api/v1/organizations/lookup?code=ENT-TEST")
        assert lookup.status_code == 403
        assert lookup.json()["detail"]["code"] == "REGISTRATION_DISABLED"


def test_login_success() -> None:
    """Kiểm tra đăng nhập success theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "duy.lead@local.dev",
                "password": "Password123@",
            },
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert "accessToken" in data
        assert data["tokenType"] == "Bearer"
        assert data["user"]["email"] == "duy.lead@local.dev"
        assert data["user"]["displayName"] == "Duy Lead"
        assert data["user"]["role"] == "ADMIN"


def test_login_invalid_password() -> None:
    """Kiểm tra đăng nhập invalid mật khẩu theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "duy.lead@local.dev",
                "password": "WrongPassword!",
            },
        )
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


def test_login_nonexistent_email() -> None:
    """Kiểm tra đăng nhập nonexistent email theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "nonexistent@company.invalid",
                "password": "Password123@",
            },
        )
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


def test_register_and_authenticate_flow(monkeypatch) -> None:
    """Kiểm tra đăng ký and authenticate flow khi bật public_registration_enabled."""
    monkeypatch.setattr(settings, "public_registration_enabled", True)
    with TestClient(app) as client:
        # Register new user
        reg_response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "lan.frontend@local.dev",
                "password": "SecurePassword999!",
                "displayName": "Lan Frontend",
                "organizationName": "Frontend Squad",
            },
        )
        assert reg_response.status_code == 201, reg_response.text
        reg_data = reg_response.json()
        token = reg_data["accessToken"]
        assert reg_data["user"]["email"] == "lan.frontend@local.dev"
        assert reg_data["user"]["displayName"] == "Lan Frontend"
        assert reg_data["user"]["organizationName"] == "Frontend Squad"

        # Check /me with token
        me_response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_response.status_code == 200, me_response.text
        me_data = me_response.json()
        assert me_data["email"] == "lan.frontend@local.dev"
        assert me_data["displayName"] == "Lan Frontend"

        # Login with newly registered credentials
        login_response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "lan.frontend@local.dev",
                "password": "SecurePassword999!",
            },
        )
        assert login_response.status_code == 200
        assert "accessToken" in login_response.json()


def test_register_duplicate_email(monkeypatch) -> None:
    """Kiểm tra đăng ký duplicate email khi bật public_registration_enabled."""
    monkeypatch.setattr(settings, "public_registration_enabled", True)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "duy.lead@local.dev",
                "password": "Password123@",
                "displayName": "Another Duy",
            },
        )
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "EMAIL_ALREADY_EXISTS"


def test_get_me_unauthorized() -> None:
    """Kiểm tra get me unauthorized theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me")
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "AUTH_REQUIRED"


def test_get_me_invalid_token() -> None:
    """Kiểm tra get me invalid token theo hợp đồng của hệ thống."""
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.token.value"},
        )
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "AUTH_REQUIRED"


def test_register_enterprise_lookup_and_member_pending_flow(monkeypatch) -> None:
    """Kiểm tra đăng ký doanh nghiệp, tra cứu mã và nhân viên tự đăng ký khi bật chế độ mở."""
    monkeypatch.setattr(settings, "public_registration_enabled", True)
    with TestClient(app) as client:
        org_resp = client.post(
            "/api/v1/auth/register-organization",
            json={
                "workspaceType": "ENTERPRISE",
                "organizationName": "Công ty ABC",
                "departments": ["Ban Nhân sự", "Ban Công nghệ thông tin", "Ban Sale"],
                "adminEmail": "admin@abc.local",
                "password": "AdminPassword123!",
                "displayName": "Nguyễn Admin",
            },
        )
        assert org_resp.status_code == 201, org_resp.text
        org_data = org_resp.json()
        admin_user = org_data["user"]
        company_code = admin_user["companyCode"]
        assert admin_user["role"] == "ADMIN"
        assert admin_user["workspaceType"] == "ENTERPRISE"
        assert company_code.startswith("ENT-")

        # Lookup hỗ trợ viết thường và khoảng trắng đầu/cuối
        lookup_resp = client.get(f"/api/v1/organizations/lookup?code= {company_code.lower()} ")
        assert lookup_resp.status_code == 200, lookup_resp.text
        lookup_data = lookup_resp.json()
        assert lookup_data["organizationName"] == "Công ty ABC"
        assert lookup_data["workspaceType"] == "ENTERPRISE"
        assert lookup_data["requireMemberApproval"] is True
        assert lookup_data["requireVoiceEnrollment"] is True
        assert [d["name"] for d in lookup_data["departments"]] == [
            "Ban Nhân sự",
            "Ban Công nghệ thông tin",
            "Ban Sale",
        ]
        it_dept_id = lookup_data["departments"][1]["id"]

        # Nhân viên đăng ký thiếu phòng ban -> 422
        missing_dept_resp = client.post(
            "/api/v1/auth/register-member",
            json={
                "companyCode": company_code,
                "email": "nv1@abc.local",
                "password": "MemberPassword123!",
                "displayName": "Trần Nhân Viên",
            },
        )
        assert missing_dept_resp.status_code == 422
        assert missing_dept_resp.json()["detail"]["code"] == "DEPARTMENT_REQUIRED"

        # Nhân viên đăng ký đúng mã doanh nghiệp + phòng ban -> PENDING + bắt buộc giọng nói
        member_resp = client.post(
            "/api/v1/auth/register-member",
            json={
                "companyCode": company_code,
                "departmentId": it_dept_id,
                "email": "nv1@abc.local",
                "password": "MemberPassword123!",
                "displayName": "Trần Nhân Viên",
            },
        )
        assert member_resp.status_code == 201, member_resp.text
        member_data = member_resp.json()
        member_user = member_data["user"]
        assert member_user["role"] == "MEMBER"
        assert member_user["departmentId"] == it_dept_id
        assert member_user["departmentName"] == "Ban Công nghệ thông tin"
        assert member_user["membershipStatus"] == "PENDING"
        assert member_user["voiceEnrollmentRequired"] is True
        assert member_user["voiceEnrollmentCompleted"] is False
        assert member_user["companyCode"] is None

        # /me trả lại đúng trạng thái PENDING và phòng ban
        me_resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {member_data['accessToken']}"},
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["membershipStatus"] == "PENDING"
        assert me_resp.json()["departmentName"] == "Ban Công nghệ thông tin"


def test_register_enterprise_requires_department(monkeypatch) -> None:
    """Doanh nghiệp không khai báo phòng ban sẽ bị từ chối với 422."""
    monkeypatch.setattr(settings, "public_registration_enabled", True)
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/auth/register-organization",
            json={
                "workspaceType": "ENTERPRISE",
                "organizationName": "Công ty Thiếu Phòng Ban",
                "departments": [],
                "adminEmail": "admin2@abc.local",
                "password": "AdminPassword123!",
                "displayName": "Admin Hai",
            },
        )
        assert resp.status_code == 422


def test_register_team_and_member_join_flow(monkeypatch) -> None:
    """Teamwork tự do không bắt buộc phòng ban, vào thẳng ACTIVE và giọng nói tùy chọn."""
    monkeypatch.setattr(settings, "public_registration_enabled", True)
    with TestClient(app) as client:
        team_resp = client.post(
            "/api/v1/auth/register-organization",
            json={
                "workspaceType": "TEAM",
                "organizationName": "Team Hackathon",
                "adminEmail": "lead@team.local",
                "password": "TeamPassword123!",
                "displayName": "Team Lead",
            },
        )
        assert team_resp.status_code == 201, team_resp.text
        team_user = team_resp.json()["user"]
        team_code = team_user["companyCode"]
        assert team_user["role"] == "ADMIN"
        assert team_user["workspaceType"] == "TEAM"
        assert team_code.startswith("TEAM-")

        join_resp = client.post(
            "/api/v1/auth/register-member",
            json={
                "companyCode": team_code,
                "email": "dev@team.local",
                "password": "DevPassword123!",
                "displayName": "Dev Member",
            },
        )
        assert join_resp.status_code == 201, join_resp.text
        member = join_resp.json()["user"]
        assert member["membershipStatus"] == "ACTIVE"
        assert member["voiceEnrollmentRequired"] is False
        assert member["departmentId"] is None


def test_lookup_unknown_company_code_returns_404(monkeypatch) -> None:
    """Tra cứu mã doanh nghiệp không tồn tại trả về 404 khi bật chế độ mở."""
    monkeypatch.setattr(settings, "public_registration_enabled", True)
    with TestClient(app) as client:
        resp = client.get("/api/v1/organizations/lookup?code=ENT-NOTFND")
        assert resp.status_code == 404
        assert resp.json()["detail"]["code"] == "ORGANIZATION_NOT_FOUND"


def test_removed_member_is_blocked_on_login_and_me(monkeypatch) -> None:
    """Nhân viên đã bị xóa (REMOVED) không thể đăng nhập hoặc dùng token cũ."""
    from dependencies import identity_repository

    monkeypatch.setattr(settings, "public_registration_enabled", True)
    with TestClient(app) as client:
        org_resp = client.post(
            "/api/v1/auth/register-organization",
            json={
                "workspaceType": "TEAM",
                "organizationName": "Team Revoke",
                "adminEmail": "owner.revoke@team.local",
                "password": "TeamPassword123!",
                "displayName": "Owner Revoke",
            },
        )
        team_code = org_resp.json()["user"]["companyCode"]
        join_resp = client.post(
            "/api/v1/auth/register-member",
            json={
                "companyCode": team_code,
                "email": "removed.member@team.local",
                "password": "MemberPassword123!",
                "displayName": "Removed Member",
            },
        )
        token = join_resp.json()["accessToken"]

        # Giả lập trạng thái REMOVED trước khi có API Phase 2
        record = identity_repository.get_by_email("removed.member@team.local")
        assert record is not None
        record.membership_status = "REMOVED"

        me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me_resp.status_code == 403
        assert me_resp.json()["detail"]["code"] == "ACCOUNT_REMOVED"

        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "removed.member@team.local", "password": "MemberPassword123!"},
        )
        assert login_resp.status_code == 403
        assert login_resp.json()["detail"]["code"] == "ACCOUNT_REMOVED"

