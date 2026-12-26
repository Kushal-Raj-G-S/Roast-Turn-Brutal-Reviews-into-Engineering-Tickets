"""
RAGAS evaluation of generated RCA quality — this is what turns "we call an
LLM" into "we measure whether the LLM's output is actually grounded in the
evidence." Scores every RCA on:

  - Faithfulness: does the hypothesis only claim things supported by the
    actual user reviews (retrieved_contexts), or is it hallucinating?
  - Answer Relevancy: does the hypothesis actually address the reported
    issue (user_input), or does it wander off-topic?

Both scores are 0-1. Best-effort: evaluation failures never block RCA
generation — they're logged and the pipeline continues without a score.
"""

import logging
import os
from typing import Optional

from app.services.llm_models import call_with_fallback, request_options

logger = logging.getLogger(__name__)

NVIDIA_API_URL = os.getenv("NVIDIA_API_URL", "https://integrate.api.nvidia.com/v1")
# Per LLM request; one evaluation makes several.
TIMEOUT_SECONDS = 90.0

# One (faithfulness, answer_relevancy) pair per model.
_metrics: dict[str, tuple] = {}
_embeddings = None


def _local_embeddings():
    """
    The app's own MiniLM for RAGAS. Its HuggingFaceEmbeddings needs
    sentence-transformers, which the LITE image leaves out, so nothing was ever
    scored in production.
    """
    from ragas.embeddings.base import BaseRagasEmbedding

    from app.services.bulk_embedding import _st_encode

    class LocalEmbeddings(BaseRagasEmbedding):
        def embed_text(self, text: str, **kwargs) -> list[float]:
            return _st_encode([text])[0].tolist()

        async def aembed_text(self, text: str, **kwargs) -> list[float]:
            return self.embed_text(text)

    return LocalEmbeddings()


def _get_metrics(model: str) -> tuple:
    global _embeddings
    if model not in _metrics:
        import instructor
        from openai import AsyncOpenAI
        from ragas.llms import InstructorLLM
        from ragas.llms.base import InstructorModelArgs
        from ragas.metrics.collections import Faithfulness, AnswerRelevancy

        api_key = os.getenv("NVIDIA_API_KEY")
        raw_client = AsyncOpenAI(
            base_url=NVIDIA_API_URL, api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=0
        )
        # MD_JSON (parse JSON out of the reply text), not TOOLS:
        # poolside/laguna-xs-2.1 answers RAGAS's claim-decomposition and
        # verdict calls with the correct JSON as plain content and no tool_call,
        # so TOOLS mode raised "No tool calls found" on every call and
        # faithfulness was never scored.
        instructor_client = instructor.from_openai(raw_client, mode=instructor.Mode.MD_JSON)

        # InstructorModelArgs defaults to max_tokens=1024 -- fine for a plain
        # instruct model, not enough for the configured reasoning model
        # (nemotron-3-super-120b-a12b spends 1000-2500+ tokens on hidden
        # chain-of-thought before ever emitting the structured score, same
        # issue as repro_stub_generator.py). Silently truncated every
        # Faithfulness/AnswerRelevancy call under real load -- see
        # NEW_ARCHITECTURE_CHANGES.md for the log evidence.
        #
        # 3000 (the first fix) still wasn't always enough: Faithfulness
        # doesn't just score in one call, it internally decomposes the
        # hypothesis into individual claims via its OWN structured LLM call
        # first, then verifies each one -- the claim-decomposition call has
        # to fit the same reasoning overhead as everything else PLUS a list
        # of claims sized to the hypothesis length, and 3000 still truncated
        # under real load on a real upload (confirmed via a real background
        # RCA run, then reproduced deterministically outside the pipeline
        # against the exact cluster that failed). Raised further.
        ragas_llm = InstructorLLM(
            client=instructor_client,
            model=model,
            provider="openai",
            model_args=InstructorModelArgs(max_tokens=8000),
            # Hidden thinking off, like every other call: with it on, one score
            # was still not done after 85s, against 20-25s without it.
            **request_options(model),
        )
        if _embeddings is None:
            _embeddings = _local_embeddings()

        _metrics[model] = (
            Faithfulness(llm=ragas_llm),
            AnswerRelevancy(llm=ragas_llm, embeddings=_embeddings),
        )
        logger.info(f"✅ RAGAS evaluators initialized ({model} + local embeddings)")

    return _metrics[model]


async def _generate_score_reasoning(
    issue_title: str,
    hypothesis_text: str,
    review_contexts: list[str],
    faithfulness: float,
    answer_relevancy: float,
) -> Optional[str]:
    """
    RAGAS gives a number, not a "why" — this asks the same LLM for a short,
    concrete justification tied to THIS cluster's actual hypothesis and
    evidence, e.g. "Faithfulness is low because the hypothesis blames a
    specific SDK that no review mentions." One extra call, kept short.
    """
    try:
        from app.services.llm_service import FALLBACK_MESSAGE, get_llm_service

        evidence = "\n".join(f'- "{c}"' for c in review_contexts[:5])
        prompt = f"""In 1-2 short sentences, explain WHY this RCA hypothesis scored
faithfulness={faithfulness:.2f} and answer_relevancy={answer_relevancy:.2f} (both 0-1,
higher is better). Be concrete: point at specific claims in the hypothesis that are
or aren't backed by the reviews. No preamble, just the explanation.

Issue: {issue_title}

Hypothesis:
{hypothesis_text}

Review evidence:
{evidence}"""

        llm = get_llm_service()
        # 120 was tuned for the original instruct model; verified this cuts
        # the reasoning model's answer off mid-sentence (still on-topic and
        # coherent, just incomplete). 350 leaves headroom for a genuinely
        # short 1-2 sentence explanation to finish.
        reasoning = await llm.generate(prompt, max_tokens=350)
        if reasoning == FALLBACK_MESSAGE:
            # generate() never raises on failure -- it returns this sentinel
            # instead. Without this check it gets stored and shown to the
            # user as if it were real model output.
            return None
        return reasoning.strip()
    except Exception as e:
        logger.warning(f"⚠️  Score reasoning generation failed (non-fatal): {e}")
        return None


async def evaluate_rca(
    issue_title: str, hypothesis_text: str, review_contexts: list[str]
) -> Optional[dict]:
    """
    Scores a generated RCA hypothesis against the review evidence it was
    built from, plus a short natural-language justification for the scores.
    Returns None (never raises) if evaluation itself fails — a failed eval
    shouldn't take down RCA generation.
    """
    if not hypothesis_text or not review_contexts:
        return None

    try:
        async def score(model: str) -> tuple[float, float]:
            faithfulness, answer_relevancy = _get_metrics(model)
            faithfulness_result = await faithfulness.ascore(
                user_input=issue_title,
                response=hypothesis_text,
                retrieved_contexts=review_contexts,
            )
            relevancy_result = await answer_relevancy.ascore(
                user_input=issue_title,
                response=hypothesis_text,
            )
            return round(float(faithfulness_result.value), 3), round(float(relevancy_result.value), 3)

        (faithfulness_score, relevancy_score), _ = await call_with_fallback(score)

        reasoning = await _generate_score_reasoning(
            issue_title, hypothesis_text, review_contexts, faithfulness_score, relevancy_score
        )

        return {
            "faithfulness": faithfulness_score,
            "answer_relevancy": relevancy_score,
            "reasoning": reasoning,
        }
    except Exception as e:
        logger.warning(f"⚠️  RAGAS evaluation failed (non-fatal): {e}")
        return None
