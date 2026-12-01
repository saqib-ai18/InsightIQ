import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.database import init_db, get_db_session
from app.models.database import UserModel
from app.services.auth.service import auth_service
import uuid
from datetime import timedelta


@pytest.fixture(scope="session")
def app():
    init_db()
    return create_app()


@pytest.fixture(scope="session")
def client(app):
    return TestClient(app)


@pytest.fixture
def unique_user():
    suffix = uuid.uuid4().hex[:8]
    return {
        "email": f"test_{suffix}@example.com",
        "username": f"testuser_{suffix}",
        "password": "TestPass123!",
        "full_name": "Test User",
    }


class TestAuthRegistration:
    def test_register_success(self, client, unique_user):
        response = client.post("/api/auth/register", json=unique_user)
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == unique_user["email"]
        assert data["username"] == unique_user["username"]
        assert data["full_name"] == unique_user["full_name"]
        assert data["is_active"] is True
        assert data["is_superuser"] is False
        assert "id" in data
        assert "created_at" in data

    def test_register_duplicate_email(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        response = client.post("/api/auth/register", json=unique_user)
        assert response.status_code == 400
        assert "already exists" in response.json()["detail"].lower()

    def test_register_duplicate_username(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        other_user = unique_user.copy()
        other_user["email"] = f"other_{unique_user['email']}"
        response = client.post("/api/auth/register", json=other_user)
        assert response.status_code == 400
        assert "already exists" in response.json()["detail"].lower()

    def test_register_invalid_email(self, client):
        user_data = {
            "email": "invalid-email",
            "username": "testuser",
            "password": "TestPass123!",
        }
        response = client.post("/api/auth/register", json=user_data)
        assert response.status_code == 422


class TestAuthLogin:
    def test_login_success(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        response = client.post("/api/auth/login", json={
            "username": unique_user["email"],
            "password": unique_user["password"],
        })
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] == 1800

    def test_login_wrong_password(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        response = client.post("/api/auth/login", json={
            "username": unique_user["email"],
            "password": "WrongPassword123!",
        })
        assert response.status_code == 401
        assert "incorrect" in response.json()["detail"].lower()

    def test_login_nonexistent_user(self, client):
        response = client.post("/api/auth/login", json={
            "username": "nonexistent@example.com",
            "password": "TestPass123!",
        })
        assert response.status_code == 401

    def test_login_inactive_user(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        with get_db_session() as db:
            user = db.query(UserModel).filter(UserModel.email == unique_user["email"]).first()
            user.is_active = False
            db.commit()
        response = client.post("/api/auth/login", json={
            "username": unique_user["email"],
            "password": unique_user["password"],
        })
        assert response.status_code == 401


class TestAuthMe:
    def test_me_with_valid_token(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        login_response = client.post("/api/auth/login", json={
            "username": unique_user["email"],
            "password": unique_user["password"],
        })
        token = login_response.json()["access_token"]

        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == unique_user["email"]
        assert data["username"] == unique_user["username"]

    def test_me_without_token(self, client):
        response = client.get("/api/auth/me")
        assert response.status_code == 401

    def test_me_with_invalid_token(self, client):
        response = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid_token"})
        assert response.status_code == 401

    def test_me_with_expired_token(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        expired_token = auth_service.create_access_token(
            data={"sub": "fake-id", "email": unique_user["email"]},
            expires_delta=timedelta(seconds=-1),
        )
        response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
        assert response.status_code == 401


class TestAuthAPIKeys:
    def test_create_api_key(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        login_response = client.post("/api/auth/login", json={
            "username": unique_user["email"],
            "password": unique_user["password"],
        })
        token = login_response.json()["access_token"]

        response = client.post("/api/auth/api-keys",
            json={"name": "Test Key", "expires_days": 30},
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "key" in data
        assert data["key"].startswith("iq_")
        assert data["name"] == "Test Key"
        assert data["prefix"] == data["key"][:8]

    def test_list_api_keys(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        login_response = client.post("/api/auth/login", json={
            "username": unique_user["email"],
            "password": unique_user["password"],
        })
        token = login_response.json()["access_token"]

        client.post("/api/auth/api-keys",
            json={"name": "Key 1"},
            headers={"Authorization": f"Bearer {token}"}
        )
        client.post("/api/auth/api-keys",
            json={"name": "Key 2"},
            headers={"Authorization": f"Bearer {token}"}
        )

        response = client.get("/api/auth/api-keys", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2

    def test_revoke_api_key(self, client, unique_user):
        client.post("/api/auth/register", json=unique_user)
        login_response = client.post("/api/auth/login", json={
            "username": unique_user["email"],
            "password": unique_user["password"],
        })
        token = login_response.json()["access_token"]

        create_response = client.post("/api/auth/api-keys",
            json={"name": "Key to Revoke"},
            headers={"Authorization": f"Bearer {token}"}
        )
        key_id = create_response.json()["id"]

        response = client.delete(f"/api/auth/api-keys/{key_id}", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200

        list_response = client.get("/api/auth/api-keys", headers={"Authorization": f"Bearer {token}"})
        assert len(list_response.json()) == 0

    def test_revoke_other_user_key(self, client, unique_user):
        user2 = {
            "email": f"other_{unique_user['email']}",
            "username": f"other_{unique_user['username']}",
            "password": "TestPass123!",
        }
        client.post("/api/auth/register", json=unique_user)
        client.post("/api/auth/register", json=user2)

        login1 = client.post("/api/auth/login", json={
            "username": unique_user["email"], "password": unique_user["password"]
        })
        login2 = client.post("/api/auth/login", json={
            "username": user2["email"], "password": user2["password"]
        })
        token1 = login1.json()["access_token"]
        token2 = login2.json()["access_token"]

        create_response = client.post("/api/auth/api-keys",
            json={"name": "User1 Key"},
            headers={"Authorization": f"Bearer {token1}"}
        )
        key_id = create_response.json()["id"]

        response = client.delete(f"/api/auth/api-keys/{key_id}", headers={"Authorization": f"Bearer {token2}"})
        assert response.status_code == 404


from datetime import timedelta


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
