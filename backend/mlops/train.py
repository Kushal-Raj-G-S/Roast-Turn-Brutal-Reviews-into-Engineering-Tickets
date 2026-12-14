"""
Train, track, compare and promote the actionability model.

Run from backend/:
    mlops/venv/Scripts/python.exe mlops/train.py
    mlops/venv/Scripts/mlflow.exe ui --backend-store-uri sqlite:///mlops/mlflow.db

Every candidate is one MLflow run (params, metrics, data fingerprint, git
commit, model artifact). The candidate with the best cross-validated F1 is the
challenger; it is registered as `champion` and exported for serving only if it
beats both the majority-class baseline and the current champion.

The test split is reported, never used to choose a model.
"""

import argparse
import hashlib
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import mlflow  # noqa: E402
import pandas as pd  # noqa: E402
from mlflow.tracking import MlflowClient  # noqa: E402
from sklearn.compose import ColumnTransformer  # noqa: E402
from sklearn.dummy import DummyClassifier  # noqa: E402
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from src.infrastructure.ml.serving_model import (  # noqa: E402
    ReviewFeatures,
    input_profile,
    save_bundle,
    to_frame,
)

EXPERIMENT = "actionability"
REGISTERED_MODEL = "roast-actionability"
TRACKING_URI = f"sqlite:///{(BACKEND / 'mlops' / 'mlflow.db').as_posix()}"
SEED = 42


def latest(pattern: str) -> Path:
    matches = sorted((BACKEND / "data" / "training").glob(pattern))
    if not matches:
        raise SystemExit(f"No data/training/{pattern}. Generate it with src/infrastructure/ml/train_model.py.")
    return matches[-1]


def load_split(path: Path):
    data = pd.read_csv(path)
    ratings = data["rating"] if "rating" in data else data["score"]
    return to_frame(data["text"], ratings), data["label"].astype(int)


def fingerprint(*paths: Path) -> str:
    """Data version: identical hash means identical training and test bytes."""
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def git_commit() -> str:
    result = subprocess.run(  # noqa: S603
        ["git", "rev-parse", "--short", "HEAD"], cwd=BACKEND, capture_output=True, text=True, check=False  # noqa: S607
    )
    return result.stdout.strip() or "unknown"


def candidates() -> dict:
    def engineered(model):
        return Pipeline([("features", ReviewFeatures()), ("scale", StandardScaler()), ("model", model)])

    text_only = ColumnTransformer([("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2), "text")])
    return {
        "majority_baseline": (
            Pipeline([("model", DummyClassifier(strategy="most_frequent"))]),
            {"strategy": "most_frequent"},
        ),
        "tfidf_logreg": (
            Pipeline([("features", text_only), ("model", LogisticRegression(max_iter=2000))]),
            {"ngram_range": "1-2", "min_df": 2, "C": 1.0},
        ),
        "features_logreg": (engineered(LogisticRegression(max_iter=2000)), {"C": 1.0}),
        "features_gbm": (
            engineered(GradientBoostingClassifier(n_estimators=50, max_depth=4, random_state=SEED)),
            {"n_estimators": 50, "max_depth": 4},
        ),
        "features_random_forest": (
            engineered(RandomForestClassifier(n_estimators=200, max_depth=8, random_state=SEED)),
            {"n_estimators": 200, "max_depth": 8},
        ),
    }


def evaluate(pipeline, X_train, y_train, X_test, y_test) -> dict:
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    cv_f1 = cross_val_score(pipeline, X_train, y_train, cv=folds, scoring="f1")
    pipeline.fit(X_train, y_train)

    started = time.perf_counter()
    scores = pipeline.predict_proba(X_test)[:, 1]
    latency_ms = (time.perf_counter() - started) * 1000 / len(X_test)
    predicted = (scores >= 0.5).astype(int)

    return {
        "cv_f1_mean": float(cv_f1.mean()),
        "cv_f1_std": float(cv_f1.std()),
        "test_accuracy": float(accuracy_score(y_test, predicted)),
        "test_precision": float(precision_score(y_test, predicted, zero_division=0)),
        "test_recall": float(recall_score(y_test, predicted, zero_division=0)),
        "test_f1": float(f1_score(y_test, predicted, zero_division=0)),
        "test_roc_auc": float(roc_auc_score(y_test, scores)),
        "batch_latency_ms_per_review": latency_ms,
    }


def champion_cv_f1(client: MlflowClient):
    try:
        version = client.get_model_version_by_alias(REGISTERED_MODEL, "champion")
    except mlflow.exceptions.MlflowException:
        return None
    return client.get_run(version.run_id).data.metrics["cv_f1_mean"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--train", type=Path, help="default: newest data/training/train_*.csv")
    parser.add_argument("--test", type=Path, help="default: newest data/training/test_*.csv")
    parser.add_argument("--out", type=Path, default=BACKEND / "models" / "champion.joblib")
    args = parser.parse_args()

    train_path = args.train or latest("train_*.csv")
    test_path = args.test or latest("test_*.csv")
    X_train, y_train = load_split(train_path)
    X_test, y_test = load_split(test_path)
    data_sha = fingerprint(train_path, test_path)

    mlflow.set_tracking_uri(TRACKING_URI)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(BACKEND / "mlops" / "mlartifacts").as_uri())
    mlflow.set_experiment(EXPERIMENT)

    results = {}
    for name, (pipeline, params) in candidates().items():
        with mlflow.start_run(run_name=name) as run:
            metrics = evaluate(pipeline, X_train, y_train, X_test, y_test)
            mlflow.log_params({"candidate": name, "seed": SEED, **params})
            mlflow.log_metrics(metrics)
            mlflow.set_tags({
                "data_sha256": data_sha,
                "train_file": train_path.name,
                "test_file": test_path.name,
                "train_rows": len(X_train),
                "git_commit": git_commit(),
                "label_source": "rule-generated (training_data_generator.py)",
            })
            info = mlflow.sklearn.log_model(pipeline, name="model", serialization_format="cloudpickle")
        results[name] = (pipeline, params, metrics, run.info.run_id, info.model_uri)
        print(f"{name:24s} cv_f1={metrics['cv_f1_mean']:.3f}  test_f1={metrics['test_f1']:.3f}")

    baseline_f1 = results.pop("majority_baseline")[2]["cv_f1_mean"]
    best = max(results, key=lambda n: results[n][2]["cv_f1_mean"])
    pipeline, params, metrics, run_id, model_uri = results[best]

    client = MlflowClient()
    current = champion_cv_f1(client)
    if metrics["cv_f1_mean"] <= baseline_f1:
        raise SystemExit(f"Gate failed: {best} does not beat the majority baseline ({baseline_f1:.3f}).")

    if current is not None and metrics["cv_f1_mean"] <= current:
        print(f"Champion kept: {best} cv_f1={metrics['cv_f1_mean']:.3f} does not beat {current:.3f}.")
        if args.out.exists():
            return
        # The registry has a champion but the file is gone: rebuild it below.
        version = client.get_model_version_by_alias(REGISTERED_MODEL, "champion")
        pipeline = mlflow.sklearn.load_model(f"models:/{REGISTERED_MODEL}@champion")
        metrics = client.get_run(version.run_id).data.metrics
        params = client.get_run(version.run_id).data.params
        data_sha = client.get_run(version.run_id).data.tags["data_sha256"]
    else:
        version = mlflow.register_model(model_uri, REGISTERED_MODEL)
        client.set_registered_model_alias(REGISTERED_MODEL, "champion", version.version)
        print(f"Promoted {best} to champion (version {version.version}).")

    save_bundle({
        "pipeline": pipeline,
        "version": f"v{version.version}",
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_sha256": data_sha,
        "params": params,
        "metrics": metrics,
        "baseline": input_profile(X_train),
    }, args.out)
    print(f"Serving bundle written to {args.out}")


if __name__ == "__main__":
    main()
