"""Kiểm thử hành vi API và miền: xác thực API."""

from fastapi.testclient import TestClient

from main import app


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
        assert data["user"]["role"] == "OWNER"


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


def test_register_and_authenticate_flow() -> None:
    """Kiểm tra đăng ký and authenticate flow theo hợp đồng của hệ thống."""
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


def test_register_duplicate_email() -> None:
    """Kiểm tra đăng ký duplicate email theo hợp đồng của hệ thống."""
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
