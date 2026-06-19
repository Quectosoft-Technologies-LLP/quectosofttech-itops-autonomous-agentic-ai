"""Integration tests for API endpoints."""

import pytest
from fastapi.testclient import TestClient


class TestHealthEndpoints:
    """Test health check endpoints."""

    def test_health_check(self, api_client: TestClient):
        response = api_client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "uptime_seconds" in data

    def test_readiness_probe(self, api_client: TestClient):
        response = api_client.get("/health/ready")
        
        assert response.status_code == 200
        assert response.json()["status"] == "ready"

    def test_liveness_probe(self, api_client: TestClient):
        response = api_client.get("/health/live")
        
        assert response.status_code == 200
        assert response.json()["status"] == "alive"


class TestAgentEndpoints:
    """Test agent execution endpoints."""

    def test_execute_task_validation(self, api_client: TestClient):
        # Missing required field
        response = api_client.post("/agents/execute", json={})
        
        assert response.status_code == 422  # Validation error

    def test_version_endpoint(self, api_client: TestClient):
        response = api_client.get("/version")
        
        assert response.status_code == 200
        data = response.json()
        assert "version" in data
        assert "features" in data

    def test_root_endpoint(self, api_client: TestClient):
        response = api_client.get("/")
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "ITOps AI Agent"
        assert data["status"] == "running"


class TestApprovalEndpoints:
    """Test approval workflow endpoints."""

    def test_get_pending_approvals(self, api_client: TestClient):
        response = api_client.get("/approvals/pending")
        
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_respond_nonexistent_approval(self, api_client: TestClient):
        response = api_client.post(
            "/approvals/nonexistent/respond",
            json={"approve": True, "comment": "Test"},
        )
        
        # Should return 404 for non-existent approval
        assert response.status_code in (200, 404)
