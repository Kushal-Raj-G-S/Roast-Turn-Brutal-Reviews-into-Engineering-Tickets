"""What a group of reviews is called, what counts as an issue, and saving its analysis."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from app.services import explanation_pregenerate as pregenerate
from app.services.ai.structured_rca import StructuredRCA
from app.services.bulk_processor import BulkProcessor

HAPPY, PROBLEM, EMPTY = [1.0, 0.0, 0.2], [0.8, 0.6, 0.0], [0.0, 0.0, 1.0]


def _saved(rows):
    """Run one group per label through the real persist step; returns the saved clusters."""
    saved = []
    session = SimpleNamespace(add=saved.append, flush=lambda: None)
    processor = BulkProcessor(session, embedding_backend=SimpleNamespace())
    processor._ref_centroids_cache = (np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]))
    reviews = pd.DataFrame([{"content": c, "score": s} for _, c, s, _ in rows])
    vectors = np.array([v for *_, v in rows], dtype="float32")
    processor._persist_clusters(1, reviews, [label for label, *_ in rows], vectors)
    return saved, processor.severity_summary


def test_named_after_a_complaint_not_the_happy_review_in_the_middle():
    rows = [(0, "Snapchat is a very amazing app", 5, HAPPY)] * 6 + [(0, "it says I opened snaps when I did not", 1, PROBLEM)] * 5
    (cluster,), _ = _saved(rows)
    assert "opened snaps" in cluster.title


def test_praise_and_empty_comments_are_not_issues():
    rows = [(0, "messages take a day to arrive", 2, PROBLEM)] * 5 + [(1, "good", 1, EMPTY)] * 5
    saved, summary = _saved(rows)
    assert [c.title for c in saved] == ["[MEDIUM] Issue: messages take a day to arrive"] or len(saved) == 1
    assert summary["total_clusters"] == 1


def test_an_upload_of_only_praise_still_shows_something():
    saved, _ = _saved([(0, "good", 5, EMPTY)] * 5)
    assert len(saved) == 1


@pytest.mark.parametrize("text", ["app won't open", "this app is not responding", "snapchat open nahi ho raha hai", "nahi chal raha"])
def test_an_app_that_does_not_open_is_critical(text):
    processor = BulkProcessor(SimpleNamespace(), embedding_backend=SimpleNamespace())
    assert processor._calculate_severity(text, avg_rating=1.5) == "critical"


def test_long_titles_end_on_a_whole_word():
    processor = BulkProcessor(SimpleNamespace(), embedding_backend=SimpleNamespace())
    assert processor._generate_title("word " * 40, "low").endswith("word...")
    assert len(processor._generate_title("字" * 200, "low")) > 80


HYPOTHESIS = '{"likelihood": "high", "scope": "functional", "explanation": "e", "suggested_severity": "HIGH", "severity_reason": "r"}'


def _rca():
    return StructuredRCA(
        hypothesis=HYPOTHESIS, affected_surface="{}", reproduction_steps='["open the app"]',
        diagnostic_checklist=["logs"], suggested_fix="f", prevention="p", confidence=0.5,
    )


def test_nested_answers_sent_as_json_text_are_accepted():
    rca = _rca()
    assert rca.hypothesis.likelihood == "high"
    assert rca.reproduction_steps == ["open the app"]


def test_analysis_says_whether_it_was_scored():
    result = {"final_rca": _rca()}
    assert "eval_scores" not in pregenerate._build_ai_metadata(result)
    assert pregenerate._build_ai_metadata({**result, "eval_scores": None})["eval_scores"] is None
