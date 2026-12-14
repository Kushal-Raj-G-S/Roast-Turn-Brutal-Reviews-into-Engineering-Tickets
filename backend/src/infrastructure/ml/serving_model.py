"""
The served actionability model: one featurizer shared by training and serving
(so the two cannot drift apart), and one on-disk bundle format.

mlops/train.py writes the bundle; src/api/routes/model_serving.py reads it.
"""

from pathlib import Path
from typing import Any, Dict, Iterable

import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

from .feature_engineering import FeatureExtractor

NEUTRAL_RATING = 3.0


class ReviewFeatures(BaseEstimator, TransformerMixin):
    """DataFrame with `text` and `rating` columns -> engineered feature matrix."""

    def fit(self, X: pd.DataFrame, y=None) -> "ReviewFeatures":
        self.n_features_in_ = X.shape[1]
        return self

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        extractor = FeatureExtractor()
        return np.vstack([
            extractor.extract(text=text, rating=rating).to_array()
            for text, rating in zip(X["text"], X["rating"], strict=True)
        ])


def to_frame(texts: Iterable[str], ratings: Iterable[float]) -> pd.DataFrame:
    """The single input schema every model in this project is trained and served on."""
    frame = pd.DataFrame({"text": list(texts), "rating": list(ratings)})
    frame["text"] = frame["text"].fillna("").astype(str)
    frame["rating"] = pd.to_numeric(frame["rating"], errors="coerce").fillna(NEUTRAL_RATING).astype(float)
    return frame


def input_profile(frame: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    The input properties monitored for drift. Length is logged because review
    length is heavy-tailed: one essay would otherwise squash every other value
    into a single PSI bin.
    """
    return {
        "review_length": np.log1p(frame["text"].str.len().to_numpy(dtype=float)),
        "rating": frame["rating"].to_numpy(dtype=float),
    }


def save_bundle(bundle: Dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)


def load_bundle(path: Path) -> Dict[str, Any]:
    # joblib files are pickles: only ever load a bundle this project produced.
    return joblib.load(path)
