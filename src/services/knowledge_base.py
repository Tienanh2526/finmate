"""Retrieval over a small, real, git-tracked corpus of budgeting knowledge docs
(`knowledge_base/*.md`) — used to ground the agent's general financial-advice
answers instead of letting the model answer from unverified parametric knowledge.
The persisted Chroma index (`Settings.chroma_persist_dir`) is gitignored and
rebuilt from the source docs by `scripts/ingest_knowledge.py`.

Fails soft throughout: no index built yet, no API key, or any embedding/query
error just yields no results rather than breaking the chat turn. The one error
class that gets a bounded retry first is a rate limit (e.g. Gemini's free-tier
per-minute embedding quota) — worth a few seconds' wait since it's transient,
unlike a bad API key or a malformed query which won't succeed on retry."""

import asyncio
import logging
import re
from functools import lru_cache

from src.config import get_settings

logger = logging.getLogger(__name__)

COLLECTION_NAME = "finance_knowledge"

# Seconds to wait before each retry on a rate-limit error, e.g. Gemini's free-tier
# embedding quota (seen in practice to reject back-to-back calls after just one).
_RATE_LIMIT_RETRY_DELAYS = (2, 5, 10)


def _is_rate_limit_error(exc: Exception) -> bool:
    if getattr(exc, "code", None) == 429 or getattr(exc, "status_code", None) == 429:
        return True
    text = str(exc)
    return "429" in text or "RESOURCE_EXHAUSTED" in text or "rate limit" in text.lower()

# How much a lexical (exact-term) match can nudge the ranking on top of vector
# similarity — a secondary signal, not the primary one, since the vector score alone
# already separates relevant from irrelevant well on this corpus (see config.py).
_LEXICAL_BOOST_WEIGHT = 0.15


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def _lexical_overlap(query_terms: set[str], content: str) -> float:
    """Fraction of the query's own terms that appear literally in the doc — catches
    cases where an exact keyword (e.g. '50/30/20') matters more than the embedding
    model's sense of semantic similarity would suggest on its own."""
    if not query_terms:
        return 0.0
    content_terms = _tokenize(content)
    if not content_terms:
        return 0.0
    return len(query_terms & content_terms) / len(query_terms)


def _embeddings():
    settings = get_settings()
    if settings.embedding_provider in {"openai", "openai_compatible"}:
        from langchain_openai import OpenAIEmbeddings

        is_compatible = settings.embedding_provider == "openai_compatible"
        model_name = settings.embedding_model_name
        if is_compatible and settings.openai_compatible_embedding_model:
            model_name = settings.openai_compatible_embedding_model
        kwargs = {
            "model": model_name,
            "api_key": settings.openai_compatible_api_key if is_compatible else settings.openai_api_key,
        }
        if is_compatible:
            kwargs["base_url"] = settings.openai_compatible_base_url
        if settings.embedding_dimensions is not None:
            kwargs["dimensions"] = settings.embedding_dimensions
        return OpenAIEmbeddings(**kwargs)

    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(model=settings.embedding_model_name, google_api_key=settings.google_api_key)


def embedding_api_key_configured() -> bool:
    """Whether the configured embedding provider has a usable API key."""
    settings = get_settings()
    if settings.embedding_provider == "openai":
        return bool(settings.openai_api_key)
    if settings.embedding_provider == "openai_compatible":
        return bool(settings.openai_compatible_api_key and settings.openai_compatible_base_url)
    return bool(settings.google_api_key)


@lru_cache
def _get_vectorstore():
    import os

    settings = get_settings()
    if not embedding_api_key_configured() or not os.path.isdir(settings.chroma_persist_dir):
        return None

    from langchain_chroma import Chroma

    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=_embeddings(),
        persist_directory=settings.chroma_persist_dir,
    )


async def search_knowledge_base(query: str, k: int = 3) -> list[tuple[str, str]]:
    """Returns up to k (title, content) pairs, most relevant first — after a lightweight
    hybrid rerank (vector similarity + lexical term overlap) and a relevance-score floor
    that drops weak matches instead of always padding the result out to k regardless of
    quality. Empty list if the index isn't built, no API key is configured, the query
    fails for any reason, or nothing clears the threshold — a real "not found", not a
    forced top-k of whatever happened to be least-far-away in the embedding space."""
    store = _get_vectorstore()
    if store is None:
        return []

    settings = get_settings()
    fetch_k = max(k * 3, 8)  # over-fetch so the rerank step has real candidates to work with

    candidates = None
    for attempt in range(len(_RATE_LIMIT_RETRY_DELAYS) + 1):
        try:
            candidates = await store.asimilarity_search_with_relevance_scores(query, k=fetch_k)
            break
        except Exception as exc:
            is_last_attempt = attempt == len(_RATE_LIMIT_RETRY_DELAYS)
            if is_last_attempt or not _is_rate_limit_error(exc):
                logger.warning("Knowledge base search failed; returning no results", exc_info=True)
                return []
            delay = _RATE_LIMIT_RETRY_DELAYS[attempt]
            logger.warning(
                "Knowledge base search rate-limited, retrying in %ss (attempt %d/%d)",
                delay,
                attempt + 1,
                len(_RATE_LIMIT_RETRY_DELAYS),
            )
            await asyncio.sleep(delay)

    query_terms = _tokenize(query)
    # The relevance floor applies to the raw vector score, before the lexical boost —
    # an exact keyword match can re-rank among genuinely-relevant candidates but can't
    # rescue a semantically off-topic one past the gate.
    scored = [
        (vector_score + _LEXICAL_BOOST_WEIGHT * _lexical_overlap(query_terms, doc.page_content), doc)
        for doc, vector_score in candidates
        if vector_score >= settings.knowledge_base_relevance_threshold
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)

    return [(doc.metadata.get("title", "Không rõ nguồn"), doc.page_content) for _, doc in scored[:k]]
