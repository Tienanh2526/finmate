from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "AI20K Agent"
    app_env: Literal["development", "production", "test"] = "development"
    app_port: int = Field(default=8000, ge=1, le=65535)
    app_host: str = "0.0.0.0"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: str = "http://localhost:3000"
    # "lax" works for same-site setups (localhost, or frontend+backend behind one
    # domain). Cross-origin deployments — e.g. frontend and backend on two different
    # tunnel/subdomains — need "none", which browsers only honor when the cookie is
    # also Secure (HTTPS), so secure is forced on automatically whenever this is "none".
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # LLM
    llm_provider: Literal["google", "openai", "openai_compatible"] = "openai"
    openai_api_key: str = ""
    openai_compatible_base_url: str = ""
    openai_compatible_api_key: str = ""
    openai_compatible_model: str = ""
    google_api_key: str = ""
    model_name: str = "gpt-4o-mini"
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    # Per-request caps on the main chat LLM call — previously unbounded: a stuck/looping
    # generation had no output limit and a hung provider connection had no timeout,
    # so either could run indefinitely at real cost. 2000 tokens comfortably covers the
    # app's normal reply lengths (typically well under 500) with room for longer
    # advice-seeking answers; web_research.py's own cheaper synthesis call already caps
    # itself tighter (max_tokens=300) via .bind(), which overrides this default.
    llm_max_output_tokens: int = Field(default=2000, ge=1)
    llm_request_timeout_seconds: float = Field(default=30.0, gt=0)

    # Circuit breaker for the LLM provider (src/services/circuit_breaker.py) — distinct
    # from the cost circuit breaker above, which is deliberately one-directional. This
    # one opens after this many consecutive provider-classified failures (rate limit,
    # timeout, provider down/erroring — see classify_llm_error) and short-circuits new
    # chat requests for cooldown_seconds before auto-probing whether the provider has
    # recovered.
    circuit_breaker_failure_threshold: int = Field(default=5, ge=1)
    circuit_breaker_cooldown_seconds: float = Field(default=60.0, gt=0)

    # Embeddings can use a different provider from the chat model. This lets the
    # app keep Gemini for the agent while using OpenAI embeddings when configured.
    embedding_provider: Literal["google", "openai", "openai_compatible"] = "google"
    embedding_model_name: str = "models/gemini-embedding-001"
    openai_compatible_embedding_model: str = ""
    embedding_dimensions: int | None = Field(default=None, ge=1)
    # Below this Chroma relevance score, search_knowledge treats a candidate as noise
    # rather than padding the result out to k regardless of quality. Calibrated against
    # the real local corpus: genuinely relevant top-1 scores land ~0.55-0.79, off-topic
    # queries top out ~0.40-0.45 — 0.48 sits with margin on both sides.
    knowledge_base_relevance_threshold: float = Field(default=0.48, ge=0.0, le=1.0)

    # Web-grounded research: Tavily does the actual search (fast, purpose-built for
    # agent use — one HTTP call returns several pre-summarized, cross-checkable
    # results), then web_research_model (decoupled from the main chat model, see
    # get_llm()) writes the grounded Vietnamese answer from those results. Was OpenAI's
    # web_search_preview tool end-to-end (search + writing in one built-in-tool call) —
    # averaged ~8.75s/call, the dominant driver of P95 latency, because every attempt
    # paid for a full model completion loop around the search itself, not just the
    # search. Splitting search (Tavily, ~1-2s) from writing (a plain non-search chat
    # completion) removes that overhead.
    web_search_enabled: bool = True
    tavily_api_key: str = ""
    web_research_model: str = "gpt-4o-mini"
    web_search_context_size: Literal["low", "medium", "high"] = "medium"
    web_search_max_attempts: int = Field(default=2, ge=1, le=3)
    web_cache_ttl_hours: int = Field(default=24, ge=1, le=720)
    web_cache_relevance_threshold: float = Field(default=0.75, ge=0.0, le=1.0)

    # LangSmith tracing — field names mirror the env vars exactly (LangChain's own
    # tracing bootstrap reads these from os.environ directly, not through this Settings
    # object) so no Field(alias=...) is needed; main.py exports them into os.environ at
    # startup when configured, since loading .env via pydantic-settings does not itself
    # populate os.environ the way a real process env var (e.g. on Railway) would.
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "finmate-agent"

    # Database — PostgreSQL everywhere (see docker-compose.yml's postgres service).
    # SQLite is still supported (async driver swap is just this URL, e.g.
    # sqlite+aiosqlite:///./data/app.db) and is what tests run on for speed/isolation
    # (tests/conftest.py builds its own in-memory engine, ignoring this setting), but
    # it's no longer the default for the running app.
    database_url: str = "postgresql+asyncpg://finmate:finmate@localhost:5432/finmate"

    # Vector Store — persisted, gitignored index built from knowledge_base_dir by
    # scripts/ingest_knowledge.py; the source documents themselves are tracked in git.
    chroma_persist_dir: str = "./data/chroma"
    knowledge_base_dir: str = "./knowledge_base"

    # Voice mode TTS (src/services/tts.py) — server-side synthesis via OpenAI, replacing
    # the browser's Web Speech API, whose Vietnamese voice quality depends entirely on
    # whatever the client OS has installed (often nothing, falling back to a
    # foreign-accented default that users found hard to understand).
    tts_enabled: bool = True
    tts_model: str = "gpt-4o-mini-tts"
    tts_voice: str = "shimmer"
    tts_max_chars: int = Field(default=600, ge=1, le=4096)

    # Calendar-triggered background checks (src/services/scheduler.py) — not
    # write-triggered, so they run on their own interval for as long as the app lives.
    spending_pattern_check_interval_minutes: int = Field(default=60, ge=1)

    # Ops alerting (src/services/alerts.py) — email sent to this address on a state
    # transition (e.g. DB goes offline, error rate crosses the threshold). Empty
    # string disables delivery; the check still runs and logs a warning either way.
    admin_alert_email: str = ""
    error_rate_alert_threshold: float = Field(default=20.0, ge=0.0, le=100.0)
    latency_p95_alert_threshold_ms: int = Field(default=8000, ge=100)
    daily_ai_cost_alert_threshold_usd: float = Field(default=10.0, ge=0.0)
    review_backlog_alert_threshold: int = Field(default=25, ge=1)
    alert_check_interval_minutes: int = Field(default=15, ge=1)
    # How far back "recent" latency percentiles (admin dashboard + the latency_p95_spike
    # alert above) look — a fixed time window, not a fixed call count, so the number
    # means the same thing regardless of traffic volume (a count-based window like
    # "last 100 calls" can span seconds at peak traffic or days when quiet, so it can't
    # reliably answer "is latency degraded right now").
    latency_window_minutes: int = Field(default=30, ge=1)

    # Included in every agent trace so a production regression can be tied to the
    # exact prompt/deployment without storing raw prompts or user messages.
    prompt_version: str = "finmate-v1"
    agent_version: str = "local"

    # Auth — override secret_key via .env in any shared/deployed environment
    secret_key: str = "dev-insecure-secret-change-in-production"
    access_token_expire_minutes: int = Field(default=60 * 24 * 7, ge=1)  # 7 days
    auth_cookie_name: str = "access_token"

    # Authentication (Google Identity Services + email password recovery)
    google_client_id: str = ""
    otp_expire_minutes: int = Field(default=5, ge=1, le=30)
    otp_resend_seconds: int = Field(default=60, ge=10, le=600)
    otp_max_attempts: int = Field(default=5, ge=1, le=10)
    # When true (and app_env != "production"), the real OTP is both skipped from
    # email delivery AND returned in the API response — convenient for local dev
    # without SMTP configured, but a full unauthenticated account-takeover primitive
    # if it's ever true on a real deployment. Defaults to False so "forgot to set an
    # env var" fails safe; opt in explicitly per-environment (e.g. in a local .env)
    # rather than relying on app_env alone to gate it.
    otp_debug: bool = False

    # Email delivery. Used for email OTP, password recovery, and ops alerts.
    # "resend" talks HTTPS to the Resend API — needed on hosts (e.g. Railway) that block
    # outbound SMTP ports (25/465/587) for abuse prevention, where raw smtplib silently
    # fails with "Network is unreachable" no matter how the SMTP fields are configured.
    email_provider: Literal["smtp", "resend"] = "smtp"
    resend_api_key: str = ""
    resend_from_email: str = "onboarding@resend.dev"

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True

    # SePay bank-sync integration (src/api/sepay.py webhook, src/api/bank_accounts.py).
    # One SePay merchant account backs the whole app — SEPAY_API_TOKEN calls SePay's
    # own API (GET /v2/bank-accounts) to list bank accounts already linked there, which
    # the user then picks from to link in Finmate. SEPAY_MODE is informational only
    # (surfaced in the UI as "Test Mode"); SePay's sandbox/live behavior is controlled
    # on their own dashboard, not by this app.
    sepay_api_base_url: str = "https://userapi.sepay.vn"
    sepay_api_token: str = ""
    sepay_mode: Literal["test", "live"] = "test"
    # Webhook auth — SePay supports both; HMAC-SHA256 is what SePay recommends for
    # production (see src/api/sepay.py _verify_webhook_signature), API Key is the
    # simpler fallback. Only the one matching sepay_webhook_auth_method needs to be set.
    sepay_webhook_auth_method: Literal["hmac", "apikey"] = "hmac"
    sepay_webhook_secret: str = ""  # HMAC-SHA256 signing secret ("whsec_...")
    sepay_webhook_api_key: str = ""  # API Key mode alternative
    # HMAC secret for account_number_hash (src/db/models.py BankAccount) — never the
    # bank account number itself, so a leaked DB dump can't recover real account numbers.
    sepay_account_hash_secret: str = "dev-insecure-change-in-production"

    # Shared threshold for every AI category-suggestion call site (SePay webhook,
    # propose_create_transaction, recurring-transaction detection, the category
    # backfill script) — below this, a suggestion is marked needs_review instead of
    # applied outright (src/services/categorization.py).
    classification_confidence_threshold: float = Field(default=0.6, ge=0.0, le=1.0)

    # Baseline per-process abuse protection. A multi-instance deployment should also
    # enforce distributed limits at the gateway/Redis layer.
    auth_rate_limit_per_minute: int = Field(default=10, ge=1)
    chat_rate_limit_per_minute: int = Field(default=30, ge=1)
    tts_rate_limit_per_minute: int = Field(default=20, ge=1)
    # Per-ACCOUNT wrong-password counter (User.failed_login_attempts) — distinct from
    # auth_rate_limit_per_minute above, which is per-IP and resets every minute. This one
    # persists across IPs/time and, once hit, blocks login outright (even with the right
    # password) until the user resets it via "Quên mật khẩu" — see src/api/auth.py.
    login_lockout_threshold: int = Field(default=5, ge=1)

    # SePay Bank Hub (src/services/bankhub_client.py, src/api/bankhub.py) — lets each
    # FinMate user self-link THEIR OWN bank account via a hosted iframe flow (fill
    # info + bank OTP, no admin involved), unlike the sepay_* settings above where
    # every linkable account must first be added by hand to one shared SePay merchant.
    # Sandbox and production use different base URLs and different client credentials.
    sepay_bankhub_base_url: str = "https://bankhub-api-sandbox.sepay.vn"
    sepay_bankhub_client_id: str = ""
    sepay_bankhub_client_secret: str = ""
    # Verifies incoming Balance Change IPN (Authorization: "Apikey <this>") — set to
    # whatever "Notify API Key" is configured for this merchant on the Bank Hub dashboard.
    sepay_bankhub_notify_api_key: str = ""

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, url: str) -> str:
        """Accept the plain `postgres://` / `postgresql://...?sslmode=require` URLs that
        managed Postgres hosts (Neon, Render, Supabase) hand out, so they can be pasted
        as-is: swap in the asyncpg driver, and translate libpq-only query params that
        asyncpg rejects (sslmode -> ssl, channel_binding dropped)."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+asyncpg://" + url[len(prefix) :]
                break
        if not url.startswith("postgresql+asyncpg://") or "?" not in url:
            return url
        base, query = url.split("?", 1)
        params = dict(parse_qsl(query, keep_blank_values=True))
        params.pop("channel_binding", None)
        sslmode = params.pop("sslmode", None)
        if sslmode and sslmode != "disable" and "ssl" not in params:
            params["ssl"] = "require"
        return f"{base}?{urlencode(params)}" if params else base


def validate_production_settings(settings: Settings) -> None:
    """Fail closed on unsafe production defaults instead of merely logging them."""
    if settings.app_env != "production":
        return

    errors: list[str] = []
    origins = [origin.strip().lower() for origin in settings.cors_origins.split(",") if origin.strip()]
    if settings.secret_key == "dev-insecure-secret-change-in-production" or len(settings.secret_key) < 32:
        errors.append("SECRET_KEY must be a unique value of at least 32 characters")
    if settings.sepay_account_hash_secret == "dev-insecure-change-in-production":
        errors.append("SEPAY_ACCOUNT_HASH_SECRET must not use the development default")
    if settings.otp_debug:
        errors.append("OTP_DEBUG must be false")
    if not origins or "*" in origins or any("localhost" in origin for origin in origins):
        errors.append("CORS_ORIGINS must contain explicit production origins")
    if not settings.database_url.startswith("postgresql+"):
        errors.append("DATABASE_URL must use PostgreSQL in production")
    if not settings.admin_alert_email:
        errors.append("ADMIN_ALERT_EMAIL is required")
    if settings.email_provider == "resend":
        if not settings.resend_api_key or not settings.resend_from_email:
            errors.append("RESEND_API_KEY and RESEND_FROM_EMAIL are required when EMAIL_PROVIDER=resend")
    elif not settings.smtp_host or not settings.smtp_from_email:
        errors.append("SMTP_HOST and SMTP_FROM_EMAIL are required for OTP recovery")
    if settings.agent_version == "local":
        errors.append("AGENT_VERSION must identify the deployed release or git SHA")
    if not settings.prompt_version.strip():
        errors.append("PROMPT_VERSION must not be empty")
    if settings.llm_provider == "openai" and not settings.openai_api_key:
        errors.append("OPENAI_API_KEY is required for the selected LLM provider")
    if settings.llm_provider == "google" and not settings.google_api_key:
        errors.append("GOOGLE_API_KEY is required for the selected LLM provider")
    if settings.llm_provider == "openai_compatible" and (
        not settings.openai_compatible_base_url or not settings.openai_compatible_api_key
    ):
        errors.append("OpenAI-compatible base URL and API key are required")
    if settings.sepay_mode == "live" and (
        not settings.sepay_api_token
        or (settings.sepay_webhook_auth_method == "hmac" and not settings.sepay_webhook_secret)
        or (settings.sepay_webhook_auth_method == "apikey" and not settings.sepay_webhook_api_key)
    ):
        errors.append("Live SePay requires API token and configured webhook authentication")

    if errors:
        raise RuntimeError("Unsafe production configuration:\n- " + "\n- ".join(errors))


@lru_cache
def get_settings() -> Settings:
    return Settings()
