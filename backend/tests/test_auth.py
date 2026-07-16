from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app

client = TestClient(app)


def test_default_mock_user_and_role_switch() -> None:
    config = client.get("/api/auth/config")
    assert config.status_code == 200
    assert config.json() == {
        "mock_enabled": True,
        "oidc_enabled": False,
        "local_enabled": False,
        "login_path": "/api/auth/oidc/login",
    }

    users = client.get("/api/auth/mock-users").json()
    assert len(users) == 7

    selected = users[2]
    login = client.post("/api/auth/mock-login", json={"user_id": selected["id"]})
    assert login.status_code == 200
    assert login.json()["role"] == "DATA_STEWARD"
    assert "httponly" in login.headers["set-cookie"].lower()

    current = client.get("/api/auth/me")
    assert current.json()["id"] == selected["id"]
    assert "governance:read" in current.json()["permissions"]


def test_cookie_mutations_reject_foreign_browser_origin() -> None:
    users = client.get("/api/auth/mock-users").json()
    response = client.post(
        "/api/auth/mock-login",
        json={"user_id": users[0]["id"]},
        headers={"Origin": "https://attacker.example"},
    )
    assert response.status_code == 403


def test_authentication_is_required_when_mock_mode_is_disabled() -> None:
    production = Settings(app_env="production", mock_auth_enabled=False)
    assert production.secure_auth_cookies is True
    app.dependency_overrides[get_settings] = lambda: production
    try:
        response = client.get("/api/auth/me")
        assert response.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_logout_does_not_restore_default_mock_user_when_local_auth_is_enabled() -> None:
    settings = Settings(
        app_env="test",
        mock_auth_enabled=True,
        local_auth_enabled=True,
        local_auth_allowed_domains="example.org",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as isolated_client:
            assert isolated_client.get("/api/auth/me").status_code == 401

            login = isolated_client.post(
                "/api/auth/mock-login",
                json={"user_id": "10000000-0000-0000-0000-000000000001"},
            )
            assert login.status_code == 200
            assert isolated_client.get("/api/auth/me").status_code == 200

            logout = isolated_client.post("/api/auth/logout")
            assert logout.status_code == 200
            assert isolated_client.get("/api/auth/me").status_code == 401
    finally:
        app.dependency_overrides.clear()
