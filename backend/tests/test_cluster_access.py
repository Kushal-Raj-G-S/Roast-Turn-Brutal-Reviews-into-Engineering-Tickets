"""Only the owner of an upload can read its clusters or spend AI calls on them."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import bulk_routes
from app.models.bulk_models import Cluster, Upload

OWNER, STRANGER = uuid4(), uuid4()

ENDPOINTS = [
    ("GET", "/clusters/1", None),
    ("GET", "/clusters/1/explain", None),
    ("POST", "/clusters/1/playground", {"prompt": ""}),
    ("GET", "/uploads/7/severity-explanations/high", None),
    ("POST", "/uploads/7/severity-explanations", None),
]


class Database:
    rows = {(Upload, 7): SimpleNamespace(user_id=OWNER), (Cluster, 1): SimpleNamespace(upload_id=7)}

    def get(self, model, key):
        return self.rows.get((model, key))

    def rollback(self):
        pass


@pytest.fixture
def app():
    app = FastAPI()
    app.include_router(bulk_routes.router)
    app.dependency_overrides[bulk_routes.get_db_session] = Database
    return app


@pytest.mark.parametrize("method, path, body", ENDPOINTS)
def test_needs_a_login(app, method, path, body):
    assert TestClient(app).request(method, path, json=body).status_code in (401, 403)


@pytest.mark.parametrize("method, path, body", ENDPOINTS)
def test_another_user_is_refused(app, method, path, body):
    app.dependency_overrides[bulk_routes.get_current_user] = lambda: SimpleNamespace(id=STRANGER)
    response = TestClient(app).request(method, path, json=body)
    assert response.status_code == 403
    assert "Not authorized" in response.json()["detail"]


def test_the_owner_gets_past_the_check(app):
    app.dependency_overrides[bulk_routes.get_current_user] = lambda: SimpleNamespace(id=OWNER)
    response = TestClient(app).post("/clusters/1/playground", json={"prompt": ""})
    assert response.json() == {"detail": "Prompt cannot be empty"}
