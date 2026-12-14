"""The serving contract: request validation, prediction, and Prometheus metrics."""

from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.api.routes import model_serving
from src.infrastructure.ml.serving_model import ReviewFeatures, input_profile, save_bundle, to_frame

GOLDEN = Path(__file__).parent / "fixtures" / "actionability_golden.csv"


@pytest.fixture
def client(tmp_path, monkeypatch):
    data = pd.read_csv(GOLDEN)
    frame = to_frame(data["text"], data["rating"])
    pipeline = Pipeline([
        ("features", ReviewFeatures()),
        ("scale", StandardScaler()),
        ("model", LogisticRegression()),
    ])
    save_bundle({
        "pipeline": pipeline.fit(frame, data["label"]),
        "version": "test",
        "trained_at": "2026-01-01T00:00:00+00:00",
        "data_sha256": "0" * 64,
        "params": {},
        "metrics": {},
        "baseline": input_profile(frame),
    }, tmp_path / "model.joblib")

    monkeypatch.setenv("ACTIONABILITY_MODEL_PATH", str(tmp_path / "model.joblib"))
    model_serving.get_bundle.cache_clear()
    app = FastAPI()
    app.include_router(model_serving.router)
    yield TestClient(app)
    model_serving.get_bundle.cache_clear()


def test_predict_returns_label_score_and_version(client):
    response = client.post(
        "/api/v2/model/predict", json={"text": "app crashes on login, please fix", "rating": 1}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["actionable"] is True
    assert 0.5 <= body["score"] <= 1.0
    assert body["model_version"] == "test"


@pytest.mark.parametrize("payload", [{"text": "", "rating": 3}, {"text": "fine", "rating": 9}])
def test_predict_rejects_bad_input(client, payload):
    assert client.post("/api/v2/model/predict", json=payload).status_code == 422


def test_metrics_exposes_prediction_counters(client):
    client.post("/api/v2/model/predict", json={"text": "good", "rating": 5})

    text = client.get("/metrics").text

    assert "roast_predictions_total" in text
    assert "roast_prediction_latency_seconds_bucket" in text


def test_missing_model_is_503_not_500(client, monkeypatch, tmp_path):
    monkeypatch.setenv("ACTIONABILITY_MODEL_PATH", str(tmp_path / "absent.joblib"))
    model_serving.get_bundle.cache_clear()

    assert client.get("/api/v2/model/info").status_code == 503
