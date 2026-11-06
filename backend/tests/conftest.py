"""Pytest configuration and shared fixtures for UniteCare backend tests."""

import sys
from collections.abc import Generator
from pathlib import Path

# Ensure the backend directory is in sys.path so 'app' modules can be imported
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def test_client() -> Generator[TestClient]:
    """Provide a TestClient instance against the UniteCare application."""
    app = create_app()
    with TestClient(app) as client:
        yield client
