"""AI explanations can be generated later, for just the ones that are missing."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import bulk_routes
from app.services import explanation_cache, explanation_pregenerate

USER = uuid4()


@pytest.fixture
def client(monkeypatch):
    """A client, the calls that would reach the AI, and what the database holds."""
    explanation_cache._store.clear()
    state = SimpleNamespace(status="completed", rows=[], calls=[])

    class Database:
        def get(self, model, key):
            return SimpleNamespace(user_id=USER, status=state.status)

        def exec(self, query):
            rows = state.rows
            return SimpleNamespace(first=lambda: rows[0] if rows else None, all=lambda: rows)

        def get_bind(self):
            return "engine"

        def close(self):
            pass

    async def generate(upload_id, engine, severities):
        state.calls.append((upload_id, engine, severities))

    monkeypatch.setattr(explanation_pregenerate, "pregenerate_for_upload", generate)
    monkeypatch.setattr(bulk_routes, "object_session", lambda user: None)
    app = FastAPI()
    app.include_router(bulk_routes.router)
    app.dependency_overrides[bulk_routes.get_db_session] = Database
    app.dependency_overrides[bulk_routes.get_current_user] = lambda: SimpleNamespace(id=USER)
    yield TestClient(app), state
    explanation_cache._store.clear()


URL = "/uploads/7/severity-explanations"


def test_only_the_missing_ones_are_generated(client):
    http, state = client
    state.rows = ["critical", "low"]  # already done
    response = http.post(URL)
    assert response.status_code == 202
    assert response.json()["started"] == ["high", "medium"]
    assert state.calls == [(7, "engine", ["high", "medium"])]


def test_a_second_click_does_not_start_them_twice(client):
    http, state = client
    http.post(URL)
    assert http.post(URL).json()["started"] == []
    assert len(state.calls) == 1
    assert http.get(URL + "/high").json()["status"] == "pending"


def test_an_unfinished_upload_is_refused(client):
    http, state = client
    state.status = "shadow_processing"
    assert http.post(URL).status_code == 409
    assert state.calls == []


def test_one_cut_short_by_a_restart_can_be_retried(client):
    http, state = client
    state.rows = [SimpleNamespace(status="generating", explanation=None)]
    assert http.get(URL + "/high").json()["status"] == "failed"
