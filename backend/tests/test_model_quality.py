"""
Model quality gate and input drift checks. Runs in CI with no data download:
the golden set is a small, hand-written, hand-labelled fixture committed to the
repo, so the labels do not come from the rules the features are built on.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, recall_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.infrastructure.ml.input_drift import MIN_SAMPLES, PSI_ALERT, input_drift
from src.infrastructure.ml.serving_model import ReviewFeatures, input_profile, to_frame

GOLDEN = Path(__file__).parent / "fixtures" / "actionability_golden.csv"


def golden(split: str):
    data = pd.read_csv(GOLDEN)
    data = data[data["split"] == split]
    return to_frame(data["text"], data["rating"]), data["label"].to_numpy()


def test_model_passes_quality_gate_on_golden_set():
    X_train, y_train = golden("train")
    X_eval, y_eval = golden("eval")
    pipeline = Pipeline([
        ("features", ReviewFeatures()),
        ("scale", StandardScaler()),
        ("model", LogisticRegression()),
    ]).fit(X_train, y_train)

    predicted = pipeline.predict(X_eval)

    # A missed bug report costs more than an extra one to read, hence the
    # higher bar on recall.
    assert recall_score(y_eval, predicted) >= 0.90
    assert f1_score(y_eval, predicted) >= 0.85


def test_missing_rating_is_treated_as_neutral():
    frame = to_frame(["app crashes", None], [None, "not a number"])

    assert frame["rating"].tolist() == [3.0, 3.0]
    assert frame["text"].tolist() == ["app crashes", ""]


def reviews(length: int, rating: int, count: int):
    rng = np.random.default_rng(0)
    texts = ["x" * int(n) for n in rng.integers(length, length * 2, count)]
    return input_profile(to_frame(texts, rng.integers(rating, rating + 2, count)))


def test_same_distribution_is_not_drift():
    scores = input_drift(reviews(20, 4, 500), reviews(20, 4, 500))

    assert scores and max(scores.values()) <= PSI_ALERT


def test_shift_to_long_angry_reviews_is_drift():
    scores = input_drift(reviews(20, 4, 500), reviews(200, 1, 500))

    assert min(scores.values()) > PSI_ALERT


def test_small_samples_are_not_judged():
    assert input_drift(reviews(20, 4, 500), reviews(200, 1, MIN_SAMPLES - 1)) == {}
