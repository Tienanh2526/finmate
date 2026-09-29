import openai
from langchain_core.language_models import BaseChatModel

from src.config import get_settings

# Coarse, actionable buckets for a failed LLM call — an admin needs to react
# differently to each: back off and retry ("rate_limit"), the request itself hung
# ("timeout"), the key is invalid/revoked ("auth"), the provider itself is failing or
# unreachable ("provider_unavailable" — the strongest single signal of a full outage),
# or some other provider-side error ("provider_error"). Order matters below:
# APITimeoutError is a subclass of APIConnectionError, so it must be checked first.
_ERROR_CATEGORIES: tuple[tuple[type[Exception], str], ...] = (
    (openai.RateLimitError, "rate_limit"),
    (openai.APITimeoutError, "timeout"),
    (openai.AuthenticationError, "auth"),
    (openai.APIConnectionError, "provider_unavailable"),
    (openai.InternalServerError, "provider_unavailable"),
    (openai.APIError, "provider_error"),
)


def classify_llm_error(exc: Exception) -> str | None:
    """Category name for a failed LLM call, or None when it isn't a recognized
    provider-SDK exception (e.g. a bug in our own code) — never guessed. Only
    classifies the openai SDK's exception hierarchy, which also covers the
    "openai_compatible" provider (same ChatOpenAI client, different base_url); the
    "google" provider isn't classified since it raises an entirely different hierarchy
    that hasn't been verified here, and it isn't the provider actually deployed."""
    for exc_type, category in _ERROR_CATEGORIES:
        if isinstance(exc, exc_type):
            return category
    return None


def llm_api_key_configured() -> bool:
    """Whether the selected chat provider has a configured API key."""
    settings = get_settings()
    if settings.llm_provider == "google":
        return bool(settings.google_api_key)
    if settings.llm_provider == "openai_compatible":
        return bool(settings.openai_compatible_api_key and settings.openai_compatible_base_url)
    return bool(settings.openai_api_key)


def resolved_llm_model_name() -> str:
    """Return the model identifier sent to the selected chat provider."""
    settings = get_settings()
    if settings.llm_provider == "openai_compatible" and settings.openai_compatible_model:
        return settings.openai_compatible_model
    return settings.model_name


def get_llm(model: str | None = None) -> BaseChatModel:
    """model overrides the resolved chat model for this one client — e.g. web_research
    uses settings.web_research_model (a cheaper/faster model) for search-result
    synthesis, decoupled from whatever model the main chat agent uses. Same provider
    (llm_provider) and credentials either way; only the model id changes."""
    settings = get_settings()
    resolved_model = model or resolved_llm_model_name()

    if settings.llm_provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=resolved_model,
            google_api_key=settings.google_api_key,
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_output_tokens,
            timeout=settings.llm_request_timeout_seconds,
        )

    from langchain_openai import ChatOpenAI

    if settings.llm_provider == "openai_compatible":
        return ChatOpenAI(
            model=resolved_model,
            api_key=settings.openai_compatible_api_key,
            base_url=settings.openai_compatible_base_url,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_output_tokens,
            request_timeout=settings.llm_request_timeout_seconds,
        )

    return ChatOpenAI(
        model=resolved_model,
        api_key=settings.openai_api_key,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_output_tokens,
        request_timeout=settings.llm_request_timeout_seconds,
    )


def fallback_llm_configured() -> bool:
    """Whether a fallback provider is ready to use — independent of settings
    llm_provider, which always stays the primary. Currently the openai_compatible slot
    (DeepSeek, live-verified this session against the real 31-tool agent — unlike the
    "google" provider, which fails tool-calling entirely with the pinned
    langchain-google-genai version)."""
    settings = get_settings()
    return bool(settings.openai_compatible_api_key and settings.openai_compatible_base_url)


def resolved_fallback_model_name() -> str:
    settings = get_settings()
    return settings.openai_compatible_model or "deepseek-chat"


def get_fallback_llm() -> BaseChatModel:
    """The fallback provider — used only when the primary's circuit breaker is open
    (src/services/circuit_breaker.py) or the daily cost circuit breaker has tripped
    (src/services/alerts.py). Independent of settings.llm_provider, which stays
    "openai" as the primary the whole time this is active."""
    from langchain_openai import ChatOpenAI

    settings = get_settings()
    return ChatOpenAI(
        model=resolved_fallback_model_name(),
        api_key=settings.openai_compatible_api_key,
        base_url=settings.openai_compatible_base_url,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_output_tokens,
        request_timeout=settings.llm_request_timeout_seconds,
    )
