# Model lifecycle: train, track, serve, monitor

All commands run from `backend/` (PowerShell).

## One-time setup

    python -m venv mlops\venv
    mlops\venv\Scripts\python.exe -m pip install -r mlops\requirements.txt

## Train, compare, promote

    mlops\venv\Scripts\python.exe mlops\train.py
    mlops\venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///mlops/mlflow.db

Five candidates are logged to MLflow. The best by cross-validated F1 is
registered as `champion` only if it beats the majority baseline and the current
champion, then exported to `models/champion.joblib`.

## Serve

    $env:ENABLE_MODEL_SERVING = "true"
    venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

`POST /api/v2/model/predict` with `{"text": "...", "rating": 1}`,
`GET /api/v2/model/info`, `GET /metrics`. No authentication: keep it local.

## Monitor

    docker compose -f ..\infra\monitoring\docker-compose.yml up
    mlops\venv\Scripts\python.exe mlops\drift_check.py uploads\1.csv

`drift_check.py` exits with code 2 on drift.

## Known limits

- **Labels are rule-generated** by `training_data_generator.py`, from the same
  signals the engineered features read. High F1 means "agrees with the rules",
  not "agrees with a human". The text-only TF-IDF run is the fairer comparison.
  Fix: hand-label a few hundred reviews (see `active_learning.py`).
- The served model is **not** used by the upload pipeline, which still ranks
  clusters by severity rules.
- Retraining is manual. Drift raises a signal; it does not retrain by itself,
  because retraining without new labels would learn nothing new.
