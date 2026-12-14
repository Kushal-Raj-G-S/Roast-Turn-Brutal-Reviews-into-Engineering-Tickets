"""
Input drift between a baseline and a current window of reviews, as PSI per
monitored property. Uses the PSI implementation in drift_detection.py.
"""

from typing import Dict

import numpy as np

from .drift_detection import DataDriftDetector

# Below this, empty histogram bins dominate PSI and it reports drift that
# is only sampling noise.
MIN_SAMPLES = 100
PSI_ALERT = 0.25
PSI_BINS = 5


def input_drift(baseline: Dict[str, np.ndarray], current: Dict[str, np.ndarray]) -> Dict[str, float]:
    """PSI per property. Empty when either side is too small to judge."""
    detector = DataDriftDetector()
    scores = {}
    for name, reference in baseline.items():
        observed = np.asarray(current[name], dtype=float)
        if len(reference) < MIN_SAMPLES or len(observed) < MIN_SAMPLES:
            continue
        scores[name] = detector._calculate_psi(np.asarray(reference, dtype=float), observed, bins=PSI_BINS)
    return scores
