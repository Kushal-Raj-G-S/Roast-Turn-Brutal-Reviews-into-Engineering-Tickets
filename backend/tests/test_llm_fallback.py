"""One LLM failing must not take the feature down: the next model answers."""

import httpx
import pytest
from openai import APIStatusError, APITimeoutError

from app.services import llm_models
from app.services.llm_models import AllModelsFailed, call_with_fallback, model_chain

REQUEST = httpx.Request("POST", "http://llm.test")


@pytest.fixture(autouse=True)
def chain(monkeypatch):
    monkeypatch.setenv("NVIDIA_MODEL", "main")
    monkeypatch.setenv("NVIDIA_FALLBACK_MODELS", "second, third,main")
    monkeypatch.setattr(llm_models, "_skip_until", {})


def scripted(**answers):
    """A fake LLM call: returns or raises per model, and records the order."""
    calls = []

    async def call(model):
        calls.append(model)
        answer = answers[model]
        if isinstance(answer, Exception):
            raise answer
        return answer

    return call, calls


def gone():
    return APIStatusError("gone", response=httpx.Response(410, request=REQUEST), body=None)


def test_chain_is_primary_then_fallbacks_without_duplicates():
    assert model_chain() == ["main", "second", "third"]


async def test_healthy_primary_is_the_only_model_called():
    call, calls = scripted(main="hi")
    assert await call_with_fallback(call) == ("hi", "main")
    assert calls == ["main"]


@pytest.mark.parametrize("failure", [gone(), APITimeoutError(REQUEST), "", None])
async def test_next_model_answers_when_primary_fails(failure):
    call, calls = scripted(main=failure, second="hi")
    assert await call_with_fallback(call) == ("hi", "second")
    assert calls == ["main", "second"]


async def test_failed_model_is_skipped_until_its_cooldown_ends(monkeypatch):
    call, calls = scripted(main=APITimeoutError(REQUEST), second="hi")
    await call_with_fallback(call)
    await call_with_fallback(call)
    assert calls == ["main", "second", "second"]

    now = llm_models.time.monotonic()
    monkeypatch.setattr(llm_models.time, "monotonic", lambda: now + llm_models.COOLDOWN_SECONDS + 1)
    await call_with_fallback(call)
    assert calls[3:] == ["main", "second"]


async def test_bad_output_does_not_bench_the_model():
    call, calls = scripted(main=ValueError("wrong shape"), second="hi")
    await call_with_fallback(call)
    await call_with_fallback(call)
    assert calls == ["main", "second", "main", "second"]


async def test_all_failing_raises_and_still_retries_everything_next_time():
    call, calls = scripted(main=gone(), second=gone(), third=gone())
    for _ in range(2):
        with pytest.raises(AllModelsFailed):
            await call_with_fallback(call)
    assert calls == ["main", "second", "third"] * 2
