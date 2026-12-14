"""
Batch drift check: does a new review export still look like the training data?

Run from backend/:
    mlops/venv/Scripts/python.exe mlops/drift_check.py uploads/1.csv

Exit code 0 = stable, 2 = drift (review samples, label, retrain), so a
scheduler or CI step can act on it. Only aggregate numbers are printed, never
review text.
"""

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.infrastructure.ml.drift_detection import DataDriftDetector  # noqa: E402
from src.infrastructure.ml.input_drift import MIN_SAMPLES, PSI_ALERT, input_drift  # noqa: E402
from src.infrastructure.ml.serving_model import input_profile, to_frame  # noqa: E402

DRIFT_EXIT_CODE = 2


def load_reviews(path: Path) -> pd.DataFrame:
    data = pd.read_csv(path)
    text = next((c for c in ("text", "content", "review") if c in data.columns), None)
    rating = next((c for c in ("rating", "score", "stars") if c in data.columns), None)
    if text is None or rating is None:
        raise SystemExit(f"{path}: need a text/content column and a rating/score column.")
    return to_frame(data[text], data[rating])


def check(baseline: pd.DataFrame, current: pd.DataFrame) -> dict:
    psi = input_drift(input_profile(baseline), input_profile(current))
    if not psi:
        raise SystemExit(f"Need at least {MIN_SAMPLES} reviews on both sides.")

    detector = DataDriftDetector()
    detector.set_baseline(np.empty((0, 0)), baseline["text"].tolist(), baseline["rating"].tolist())
    vocabulary = detector.detect_vocabulary_drift(current["text"].tolist())

    return {
        "baseline_rows": len(baseline),
        "current_rows": len(current),
        "psi": {name: round(value, 4) for name, value in psi.items()},
        "psi_alert_threshold": PSI_ALERT,
        # Informational: depends heavily on how large the two sets are.
        "vocabulary_jaccard": round(vocabulary.jaccard_similarity, 4),
        "drift": any(value > PSI_ALERT for value in psi.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("current", type=Path, help="CSV of recent reviews")
    parser.add_argument("--baseline", type=Path, help="default: newest data/training/train_*.csv")
    args = parser.parse_args()

    baseline_path = args.baseline
    if baseline_path is None:
        matches = sorted((BACKEND / "data" / "training").glob("train_*.csv"))
        if not matches:
            raise SystemExit("No training data found; pass --baseline.")
        baseline_path = matches[-1]

    report = check(load_reviews(baseline_path), load_reviews(args.current))
    print(json.dumps(report, indent=2))
    sys.exit(DRIFT_EXIT_CODE if report["drift"] else 0)


if __name__ == "__main__":
    main()
