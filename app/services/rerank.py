import math
from dataclasses import replace
import httpx

from app.core.config import get_settings
from app.services.retrieval import RetrievedChunk

OPENROUTER_RERANK_URL = "https://openrouter.ai/api/v1/rerank"


def _normalize_score(score: float) -> float:
    """Keep scores in [0, 1]; apply sigmoid only if a model returns raw logits outside [0, 1]."""
    if 0.0 <= score <= 1.0:
        return score
    if score >= 0:
        return 1.0 / (1.0 + math.exp(-score))
    exp_x = math.exp(score)
    return exp_x / (1.0 + exp_x)


def rerank_chunks(
    query: str,
    chunks: list[RetrievedChunk],
    *,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """Score candidate chunks with OpenRouter's rerank API and keep top_k."""
    if not chunks:
        return []
    settings = get_settings()
    k = top_k or settings.top_k_rerank

    resp = httpx.post(
        OPENROUTER_RERANK_URL,
        headers={
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": settings.rerank_model,
            "query": query,
            "documents": [c.text for c in chunks],
            "top_n": k,
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    results = resp.json().get("results", [])

    scored: list[RetrievedChunk] = []
    for item in results:
        idx = item["index"]
        raw_score = float(item["relevance_score"])
        scored.append(replace(chunks[idx], rerank_score=_normalize_score(raw_score)))

    scored.sort(key=lambda c: -c.rerank_score)
    return scored[:k]

