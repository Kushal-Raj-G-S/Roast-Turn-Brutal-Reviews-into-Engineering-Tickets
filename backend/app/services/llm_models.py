"""
Which LLM to call, and which one to try next when it fails.

Every LLM caller (plain generation, structured RCA, RAGAS) goes through
`call_with_fallback`, so a model that is retired, overloaded or slow costs one
failed attempt instead of taking the feature down. NVIDIA has already retired
two of this project's models (410 Gone).

  NVIDIA_MODEL            primary model
  NVIDIA_FALLBACK_MODELS  comma-separated, tried in order after the primary
"""

import logging
import os
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from dotenv import load_dotenv
from openai import APIError

load_dotenv()

logger = logging.getLogger(__name__)
T = TypeVar("T")

# Measured 2026-12-25 on a 400-token hypothesis prompt: 2.2s, 2.6s, and laguna
# anywhere from 4s to over 50s, so it is only the last resort.
DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
DEFAULT_FALLBACKS = "nvidia/nemotron-3.5-lightning-30b-a3b,poolside/laguna-xs-2.1"

# A model that just failed is skipped for a while, so an outage does not add a
# timeout to every request. Retired or unavailable models stay out for longer.
COOLDOWN_SECONDS = 60.0
GONE_COOLDOWN_SECONDS = 3600.0

_skip_until: dict[str, float] = {}


class AllModelsFailed(RuntimeError):
    """No model in the chain produced an answer."""


def model_chain() -> list[str]:
    """Primary first, then fallbacks, without duplicates."""
    names = [os.getenv("NVIDIA_MODEL") or DEFAULT_MODEL]
    names += os.getenv("NVIDIA_FALLBACK_MODELS", DEFAULT_FALLBACKS).split(",")
    return list(dict.fromkeys(name.strip() for name in names if name.strip()))


def request_options(model: str) -> dict:
    """Extra arguments this model needs on every chat completion."""
    if model.startswith("nvidia/nemotron"):
        # Left on, hidden thinking used up a 400-token limit and the answer was empty.
        return {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}}
    return {}


async def call_with_fallback(call: Callable[[str], Awaitable[T | None]]) -> tuple[T, str]:
    """
    Run `call(model)` on each model until one gives a non-empty result.
    Returns (result, model that produced it). Raises AllModelsFailed.
    """
    chain = model_chain()
    now = time.monotonic()
    ready = [m for m in chain if _skip_until.get(m, 0.0) <= now]

    errors = []
    # With every model cooling down, trying them all beats failing outright.
    for model in ready or chain:
        try:
            result = await call(model)
        except Exception as e:
            # Only API failures count against the model. Badly shaped output says
            # nothing about whether it can answer the next, different prompt.
            if isinstance(e, APIError):
                gone = getattr(e, "status_code", None) in (404, 410)
                _skip_until[model] = time.monotonic() + (GONE_COOLDOWN_SECONDS if gone else COOLDOWN_SECONDS)
            logger.warning(f"LLM {model} failed, trying the next one: {type(e).__name__}: {e}")
            errors.append(f"{model}: {type(e).__name__}")
            continue
        if result:
            _skip_until.pop(model, None)
            return result, model
        logger.warning(f"LLM {model} returned an empty answer, trying the next one")
        errors.append(f"{model}: empty answer")

    raise AllModelsFailed("; ".join(errors))
