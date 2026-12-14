"""
Model serving and monitoring.

  POST /api/v2/model/predict  score one review with the champion model
  GET  /api/v2/model/info     which model is live, and how it was evaluated
  GET  /metrics               Prometheus scrape endpoint

Off unless ENABLE_MODEL_SERVING=true (see app/main.py). The endpoints carry no
authentication, so do not enable them on a public host without adding it.
"""

import logging
import os
import threading
import time
from collections import deque
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

from src.infrastructure.ml.input_drift import input_drift
from src.infrastructure.ml.serving_model import input_profile, load_bundle, to_frame

logger = logging.getLogger(__name__)
router = APIRouter(tags=["model-serving"])

DEFAULT_MODEL_PATH = "models/champion.joblib"
DRIFT_WINDOW = 500

PREDICTIONS = Counter("roast_predictions_total", "Predictions served", ["label", "model_version"])
LATENCY = Histogram(
    "roast_prediction_latency_seconds",
    "Model inference latency",
    buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)
SCORE = Histogram(
    "roast_prediction_score",
    "Predicted probability of actionable",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
DRIFT = Gauge("roast_input_drift_psi", "PSI of recent requests against training data", ["feature"])
MODEL_INFO = Gauge("roast_model_info", "Live model (value is always 1)", ["version", "data_sha256"])

# Recent requests, per process. Each replica judges drift on its own traffic.
_recent: deque = deque(maxlen=DRIFT_WINDOW)
_recent_lock = threading.Lock()


class PredictRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    rating: int = Field(ge=1, le=5)


class PredictResponse(BaseModel):
    actionable: bool
    score: float
    model_version: str


@lru_cache(maxsize=1)
def get_bundle() -> dict:
    # A failed load raises and is not cached, so the next request retries.
    path = Path(os.getenv("ACTIONABILITY_MODEL_PATH", DEFAULT_MODEL_PATH))
    bundle = load_bundle(path)
    MODEL_INFO.labels(bundle["version"], bundle["data_sha256"][:12]).set(1)
    logger.info(f"Loaded model {bundle['version']} from {path}")
    return bundle


def _bundle_or_503() -> dict:
    try:
        return get_bundle()
    except FileNotFoundError as e:
        raise HTTPException(503, "No model available. Run mlops/train.py first.") from e


# Plain `def`: inference is CPU-bound, so FastAPI runs it in its threadpool.
@router.post("/api/v2/model/predict", response_model=PredictResponse)
def predict(request: PredictRequest) -> PredictResponse:
    bundle = _bundle_or_503()

    started = time.perf_counter()
    frame = to_frame([request.text], [request.rating])
    score = float(bundle["pipeline"].predict_proba(frame)[0, 1])
    LATENCY.observe(time.perf_counter() - started)

    actionable = score >= 0.5
    PREDICTIONS.labels("actionable" if actionable else "non_actionable", bundle["version"]).inc()
    SCORE.observe(score)
    _track_drift(bundle, request)

    return PredictResponse(actionable=actionable, score=score, model_version=bundle["version"])


def _track_drift(bundle: dict, request: PredictRequest) -> None:
    with _recent_lock:
        _recent.append((request.text, request.rating))
        window = list(_recent)

    # Recomputing on every 25th request is plenty for a 15s scrape interval.
    if len(window) % 25 and len(window) < DRIFT_WINDOW:
        return
    frame = to_frame(*zip(*window, strict=True))
    for feature, psi in input_drift(bundle["baseline"], input_profile(frame)).items():
        DRIFT.labels(feature).set(psi)


@router.get("/api/v2/model/info")
def model_info() -> dict:
    bundle = _bundle_or_503()
    return {key: bundle[key] for key in ("version", "trained_at", "data_sha256", "params", "metrics")}


@router.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
