"""Fixture condivise: path backend, token di test, client HTTP senza lifespan.

Il TestClient è creato SENZA context manager di proposito: così non viene
eseguito l'evento di startup (niente autoload modelli / avvio mesh nei test).
"""
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("OMNILOCAL_API_TOKEN", "test-token-123")

import pytest
from fastapi.testclient import TestClient

import main

TEST_TOKEN = "test-token-123"


@pytest.fixture(scope="session")
def client():
    return TestClient(main.app)


@pytest.fixture()
def auth():
    return {"Authorization": f"Bearer {TEST_TOKEN}"}