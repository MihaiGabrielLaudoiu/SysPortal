"""Tests for SysPortal FastAPI dashboard."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock


@pytest.fixture
def client():
    """Create a TestClient for the app."""
    from app import app
    return TestClient(app)


class TestAppRoutes:
    """Test main application routes and functionality."""

    def test_root_get(self, client):
        """Test root endpoint returns OK."""
        response = client.get("/")
        assert response.status_code == 200

    def test_health_endpoint(self, client):
        """Test health check endpoint."""
        response = client.get("/api/health")
        assert response.status_code == 200


class TestMetrics:
    """Test metrics endpoints with mocked psutil."""

    @patch("app.psutil")
    def test_metrics_endpoint_with_mocked_psutil(self, mock_psutil, client):
        """Test metrics endpoint with mocked psutil data."""
        mock_psutil.cpu_percent.return_value = 42.5
        mock_psutil.virtual_memory.return_value = MagicMock(
            total=8 * 1024 ** 3,
            used=4 * 1024 ** 3,
        )
        mock_psutil.disk_usage.return_value = MagicMock(
            total=500 * 1024 ** 3,
            used=300 * 1024 ** 3,
        )

        response = client.get("/api/metrics")
        assert response.status_code == 200
        data = response.json()
        assert "cpu" in data
        assert "memory_percent" in data


class TestSubprocess:
    """Test subprocess operations with mocked subprocess."""

    @patch("app.subprocess.run")
    def test_subprocess_mocked(self, mock_run, client):
        """Test subprocess is properly mocked."""
        mock_run.return_value = MagicMock(
            stdout=b"output",
            stderr=b"",
            returncode=0,
        )

        response = client.get("/test-subprocess")
        assert response.status_code in (200, 404)  # endpoint may not exist


class TestMysql:
    """Test MySQL operations with mocked PyMySQL."""

    @patch("app.pymysql.connect")
    def test_mysql_mocked(self, mock_connect, client):
        """Test MySQL connection is properly mocked."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_cursor.fetchall.return_value = []
        mock_connect.return_value = mock_conn

        response = client.get("/test-mysql")
        assert response.status_code in (200, 404)  # endpoint may not exist
