"""A retired hosted embedding model must not stop uploads."""

import asyncio
import os

import httpx
import numpy as np
import pytest

from src.infrastructure.embeddings import providers
from src.infrastructure.embeddings.providers import NvidiaEmbeddingProvider


def local(texts):
    return np.ones((len(texts), 384), dtype="float32")


@pytest.fixture(autouse=True)
def not_paused(monkeypatch):
    monkeypatch.setattr(NvidiaEmbeddingProvider, "_paused_until", 0.0)


@pytest.fixture
def answer(monkeypatch):
    """Make the hosted API give this response."""
    real = httpx.AsyncClient

    def use(handler):
        monkeypatch.setattr(
            providers.httpx, "AsyncClient",
            lambda **kw: real(transport=httpx.MockTransport(handler)),
        )
    return use


def provider(**kw):
    return NvidiaEmbeddingProvider(api_keys=["k"], models=["m"], dimension=4, api_batch_size=2, **kw)


def gone(request):
    return httpx.Response(410, json={"title": "Gone"})


def test_retired_model_uses_the_local_one_for_every_text(answer):
    answer(gone)
    vectors = asyncio.run(provider(fallback=local).embed_batch(["a", "b", "c"]))
    assert [v.dimension for v in vectors] == [384, 384, 384]


def test_a_silent_api_is_asked_once_then_the_local_model_is_used(answer):
    calls = []

    def silent(request):
        calls.append(request)
        raise httpx.ReadTimeout("no answer", request=request)

    answer(silent)
    vectors = asyncio.run(provider(fallback=local).embed_batch(["a"]))
    assert vectors[0].dimension == 384
    assert len(calls) == 1


def test_after_a_failure_the_api_is_left_alone_for_a_while(answer, monkeypatch):
    calls = []

    def count(request):
        calls.append(request)
        return gone(request)

    answer(count)
    asyncio.run(provider(fallback=local).embed_batch(["a"]))
    # Another instance too: v1 uploads create one per call
    asyncio.run(provider(fallback=local).embed_batch(["b"]))
    assert len(calls) == 1

    monkeypatch.setattr(NvidiaEmbeddingProvider, "_paused_until", 0.0)   # time is up
    asyncio.run(provider(fallback=local).embed_batch(["c"]))
    assert len(calls) == 2


def test_hosted_and_local_vectors_are_never_mixed(answer):
    p = provider(fallback=local)
    answer(lambda r: httpx.Response(200, json={"data": [{"embedding": [1.0, 0, 0, 0]}]}))
    asyncio.run(p.embed_batch(["a"]))   # cached at dimension 4
    answer(gone)
    vectors = asyncio.run(p.embed_batch(["a", "b"]))
    assert {v.dimension for v in vectors} == {384}


def test_without_a_fallback_the_error_is_raised(answer):
    answer(gone)
    with pytest.raises(RuntimeError, match="410"):
        asyncio.run(provider().embed_batch(["a"]))


@pytest.mark.skipif(not os.getenv("LOCAL_EMBEDDING_DIR"), reason="model files not present")
def test_local_model_puts_the_same_bug_closer_than_praise():
    from app.services.local_embedding import load

    model = load(128)
    crash, crash2, praise = model.encode(
        ["App crashes when I log in", "It closes itself at the login screen, every time", "Love the dark mode"]
    )
    assert np.linalg.norm(crash) == pytest.approx(1, abs=1e-5)
    assert crash @ crash2 > crash @ praise + 0.2
