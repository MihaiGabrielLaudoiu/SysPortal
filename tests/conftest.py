"""Conftest for SysPortal tests."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock


@pytest.fixture
def client():
    """Create a TestClient for the app."""
    from app import app
    return TestClient(app)


@pytest.fixture
def mock_psutil():
    """Mock psutil module."""
    with patch("app.psutil") as mock:
        mock.cpu_percent.return_value = 42.5
        mock.virtual_memory.return_value = MagicMock(
            total=8 * 1024 ** 3,
            used=4 * 1024 ** 3,
        )
        mock.disk_usage.return_value = MagicMock(
            total=500 * 1024 ** 3,
            used=300 * 1024 ** 3,
        )
        yield mock


@pytest.fixture
def mock_pymysql():
    """Mock pymysql module."""
    with patch("app.pymysql") as mock:
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_cursor.fetchall.return_value = []
        _mock_connect = mock.return_value  # noqa: F841
        yield mock
