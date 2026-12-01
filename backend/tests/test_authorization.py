import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.database import init_db, get_db_session
from app.models.database import UserModel, DatasetModel
from app.services.auth.service import auth_service
from app.services.ingestion.service import IngestionService
import pandas as pd
import uuid


@pytest.fixture(scope="session")
def app():
    init_db()
    return create_app()


@pytest.fixture(scope="session")
def client(app):
    return TestClient(app)


@pytest.fixture
def user1(client):
    user_data = {
        "email": f"user1_{uuid.uuid4().hex[:8]}@example.com",
        "username": f"user1_{uuid.uuid4().hex[:8]}",
        "password": "TestPass123!",
        "full_name": "User One",
    }
    resp = client.post("/api/auth/register", json=user_data)
    assert resp.status_code == 200
    login = client.post("/api/auth/login", json={
        "username": user_data["email"],
        "password": user_data["password"],
    })
    token = login.json()["access_token"]
    return {"user": user_data, "token": token, "headers": {"Authorization": f"Bearer {token}"}}


@pytest.fixture
def user2(client):
    user_data = {
        "email": f"user2_{uuid.uuid4().hex[:8]}@example.com",
        "username": f"user2_{uuid.uuid4().hex[:8]}",
        "password": "TestPass123!",
        "full_name": "User Two",
    }
    resp = client.post("/api/auth/register", json=user_data)
    assert resp.status_code == 200
    login = client.post("/api/auth/login", json={
        "username": user_data["email"],
        "password": user_data["password"],
    })
    token = login.json()["access_token"]
    return {"user": user_data, "token": token, "headers": {"Authorization": f"Bearer {token}"}}


@pytest.fixture
def user1_dataset(client, user1):
    csv_content = "name,value,category\nA,10,X\nB,20,Y\nC,30,X\nD,40,Z\nE,50,Y"
    files = {"file": ("test.csv", csv_content, "text/csv")}
    resp = client.post("/api/datasets/upload", files=files, headers=user1["headers"])
    assert resp.status_code == 200
    dataset_id = resp.json()["dataset_id"]
    return dataset_id


@pytest.fixture
def user2_dataset(client, user2):
    csv_content = "name,value,category\nP,100,X\nQ,200,Y\nR,300,X\nS,400,Z\nT,500,Y"
    files = {"file": ("test2.csv", csv_content, "text/csv")}
    resp = client.post("/api/datasets/upload", files=files, headers=user2["headers"])
    assert resp.status_code == 200
    dataset_id = resp.json()["dataset_id"]
    return dataset_id


class TestDatasetAuthorization:
    def test_user_can_list_own_datasets(self, client, user1, user1_dataset):
        resp = client.get("/api/datasets", headers=user1["headers"])
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["datasets"][0]["id"] == user1_dataset

    def test_user_cannot_see_other_user_datasets(self, client, user1, user2_dataset):
        resp = client.get("/api/datasets", headers=user1["headers"])
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0

    def test_user_can_get_own_dataset(self, client, user1, user1_dataset):
        resp = client.get(f"/api/datasets/{user1_dataset}", headers=user1["headers"])
        assert resp.status_code == 200
        assert resp.json()["id"] == user1_dataset

    def test_user_cannot_get_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.get(f"/api/datasets/{user2_dataset}", headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_preview_own_dataset(self, client, user1, user1_dataset):
        resp = client.get(f"/api/datasets/{user1_dataset}/preview", headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_preview_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.get(f"/api/datasets/{user2_dataset}/preview", headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_profile_own_dataset(self, client, user1, user1_dataset):
        resp = client.get(f"/api/datasets/{user1_dataset}/profile", headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_profile_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.get(f"/api/datasets/{user2_dataset}/profile", headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_get_columns_own_dataset(self, client, user1, user1_dataset):
        resp = client.get(f"/api/datasets/{user1_dataset}/columns", headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_get_columns_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.get(f"/api/datasets/{user2_dataset}/columns", headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_update_own_dataset(self, client, user1, user1_dataset):
        resp = client.patch(f"/api/datasets/{user1_dataset}", json={"name": "Updated Name"}, headers=user1["headers"])
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Name"

    def test_user_cannot_update_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.patch(f"/api/datasets/{user2_dataset}", json={"name": "Hacked"}, headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_delete_own_dataset(self, client, user1):
        csv_content = "name,value\nA,1\nB,2"
        files = {"file": ("todelete.csv", csv_content, "text/csv")}
        resp = client.post("/api/datasets/upload", files=files, headers=user1["headers"])
        dataset_id = resp.json()["dataset_id"]

        resp = client.delete(f"/api/datasets/{dataset_id}", headers=user1["headers"])
        assert resp.status_code == 200

        # Verify it's gone
        resp = client.get(f"/api/datasets/{dataset_id}", headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_cannot_delete_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.delete(f"/api/datasets/{user2_dataset}", headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_download_own_dataset(self, client, user1, user1_dataset):
        resp = client.get(f"/api/datasets/{user1_dataset}/download", headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_download_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.get(f"/api/datasets/{user2_dataset}/download", headers=user1["headers"])
        assert resp.status_code == 404


class TestAnalyticsAuthorization:
    def test_user_can_execute_analytics_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/analytics/execute?dataset_id={user1_dataset}",
            json={"operation": "statistical_summary", "parameters": {}},
            headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_execute_analytics_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/analytics/execute?dataset_id={user2_dataset}",
            json={"operation": "statistical_summary", "parameters": {}},
            headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_query_sql_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/analytics/query?dataset_id={user1_dataset}",
            json={"query": "SELECT * FROM dataset LIMIT 5"},
            headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_query_sql_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/analytics/query?dataset_id={user2_dataset}",
            json={"query": "SELECT * FROM dataset LIMIT 5"},
            headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_get_correlation_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/analytics/correlation?dataset_id={user1_dataset}",
            json={"columns": ["value"], "method": "pearson"},
            headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_get_correlation_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/analytics/correlation?dataset_id={user2_dataset}",
            json={"columns": ["value"], "method": "pearson"},
            headers=user1["headers"])
        assert resp.status_code == 404


class TestAIAuthorization:
    @pytest.mark.skipif(True, reason="Requires LLM API key")
    def test_user_can_ask_ai_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/ai/ask",
            json={"dataset_id": user1_dataset, "question": "What is the average value?"},
            headers=user1["headers"])
        assert resp.status_code == 200

    @pytest.mark.skipif(True, reason="Requires LLM API key")
    def test_user_cannot_ask_ai_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/ai/ask",
            json={"dataset_id": user2_dataset, "question": "What is the average value?"},
            headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_get_suggestions_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.get(f"/api/ai/suggestions?dataset_id={user1_dataset}", headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_get_suggestions_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.get(f"/api/ai/suggestions?dataset_id={user2_dataset}", headers=user1["headers"])
        assert resp.status_code == 404


class TestVisualizationAuthorization:
    def test_user_can_suggest_charts_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/visualizations/suggest?dataset_id={user1_dataset}", headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_suggest_charts_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/visualizations/suggest?dataset_id={user2_dataset}", headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_generate_chart_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/visualizations/generate",
            json={"dataset_id": user1_dataset, "chart_type": "bar", "x_column": "category", "y_columns": ["value"]},
            headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_generate_chart_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/visualizations/generate",
            json={"dataset_id": user2_dataset, "chart_type": "bar", "x_column": "category", "y_columns": ["value"]},
            headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_save_chart_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/visualizations",
            json={"dataset_id": user1_dataset, "title": "Test Chart", "chart_type": "bar", "config": {}},
            headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_save_chart_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/visualizations",
            json={"dataset_id": user2_dataset, "title": "Test Chart", "chart_type": "bar", "config": {}},
            headers=user1["headers"])
        assert resp.status_code == 404


class TestDashboardAuthorization:
    def test_user_can_create_dashboard_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/dashboards",
            json={"name": "Test Dashboard", "dataset_id": user1_dataset},
            headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_create_dashboard_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/dashboards",
            json={"name": "Test Dashboard", "dataset_id": user2_dataset},
            headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_list_dashboards_for_own_dataset(self, client, user1, user1_dataset):
        resp = client.get(f"/api/dashboards?dataset_id={user1_dataset}", headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_list_dashboards_for_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.get(f"/api/dashboards?dataset_id={user2_dataset}", headers=user1["headers"])
        assert resp.status_code == 404


class TestReportsAuthorization:
    def test_user_can_create_report_on_own_dataset(self, client, user1, user1_dataset):
        resp = client.post(f"/api/reports",
            json={"title": "Test Report", "dataset_id": user1_dataset, "format": "pdf"},
            headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_create_report_on_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.post(f"/api/reports",
            json={"title": "Test Report", "dataset_id": user2_dataset, "format": "pdf"},
            headers=user1["headers"])
        assert resp.status_code == 404

    def test_user_can_list_reports_for_own_dataset(self, client, user1, user1_dataset):
        resp = client.get(f"/api/reports?dataset_id={user1_dataset}", headers=user1["headers"])
        assert resp.status_code == 200

    def test_user_cannot_list_reports_for_other_user_dataset(self, client, user1, user2_dataset):
        resp = client.get(f"/api/reports?dataset_id={user2_dataset}", headers=user1["headers"])
        assert resp.status_code == 404


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
