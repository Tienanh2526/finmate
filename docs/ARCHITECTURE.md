# Architecture Document — Finmate

## System Overview

Finmate is a 3-tier web app: a Next.js frontend, a FastAPI backend that hosts a LangGraph ReAct agent, and a SQLite/PostgreSQL database plus a ChromaDB vector store for RAG. Every real financial-ledger write the agent can trigger (a transaction, a savings goal) goes through a Human-in-the-Loop (HITL) proposal the user must approve in the chat UI — the one deliberate exception is budgets, which apply immediately since a budget is just a tracked limit, not a money movement (see "HITL by design" under Security below). Every aggregate financial number the agent states is computed by SQL/Python, never estimated by the LLM.

## Architecture Diagram

```mermaid
graph TB
    subgraph Frontend
        UI[Next.js 15 + React 19 UI<br/>chat widgets, dashboard, admin portal]
    end

    subgraph Backend[FastAPI Backend]
        API[API Routes]
        Agent[LangGraph create_react_agent]
        LLM[Configurable LLM via LLM_PROVIDER<br/>production: OpenAI gpt-4o-mini]
        Tools[Agent Tools]
        Obs[Observability layer<br/>health · cost · tool_tracking · alerts]
    end

    subgraph Data[Data Layer]
        DB[(SQLite / PostgreSQL)]
        Vector[(ChromaDB)]
    end

    UI -->|HTTP/REST + JWT cookie| API
    API --> Agent
    Agent --> LLM
    Agent --> Tools
    Tools --> Vector
    Tools --> DB
    API --> DB
    API --> Obs
    Obs --> DB
```

See [`docs/architecture_diagram.md`](architecture_diagram.md) for the agent reasoning loop, the HITL approval sequence, and the recurring-transaction detection flow in detail.

## Components

### 1. Frontend (Next.js 15 + React 19)
- **Purpose:** Chat interface with the agent, transaction/budget/goal CRUD pages, reports, admin observability portal.
- **Key Features:** Real-time widgets rendered from tool artifacts (pie/bar charts, dashboard summary card, budget card, goal-simulation projection chart), inline OCR/CSV attach with confirm forms, voice input (Web Speech API) with server-side voice output (OpenAI TTS — the browser's own speech synthesis depends on whatever voice happens to be installed on the client, often falling back to a foreign-accented default for Vietnamese), thumbs up/down feedback, a right-side "Nguồn tham khảo" sources panel with favicons for web/RAG citations.
- **State Management:** Local React state (`useState`/`useEffect`) per page — no global store; server is the source of truth, fetched on mount via `frontend/lib/api.ts`.

### 2. Backend (FastAPI)
- **Purpose:** REST API, auth, HITL orchestration, agent invocation, observability.
- **API Design:** RESTful, versioned under `/api/v1`, routers split by domain (`auth`, `routes` (chat), `transactions`, `budgets`, `goals`, `recurring`, `csv_import`, `ocr`, `admin`, `notifications`, `usage`, `proposals`).
- **Authentication:** bcrypt-hashed passwords, JWT session in an httpOnly cookie (`SameSite=Lax`, 7-day expiry) — not readable by frontend JS. Every route except `/auth/*` and `/health` requires a valid session; `/admin/*` additionally requires `role=admin`.
- **Middleware:** correlation-ID middleware (`src/main.py`) stamps every request with an `X-Request-ID` (reused from an incoming header or generated), propagated into structured log lines via a `ContextVar` + logging filter, and stamped onto `AgentLog` rows for post-hoc tracing.

### 3. AI Agent (LangGraph)
- **Agent Type:** ReAct (`langgraph.prebuilt.create_react_agent`) — the model decides which tool to call each turn, one cached agent instance per user (`@lru_cache` on `get_agent(user_id)`).
- **State:** Standard LangGraph message-list state; conversation history persisted in `chat_messages` and replayed (last 20 messages) as context on every turn.
- **Tools** (`src/agents/tools/`):
  - **Read-only, DB-computed:** `get_transactions`, `get_transaction_detail`, `get_spending_summary`, `get_multi_month_summary`, `get_budget_status`, `forecast_spending`, `get_goals`, `get_spending_pattern`, `suggest_budget_amount` — all compute via SQL/Python, never LLM arithmetic. `evaluate_spending_risk` is the one qualitative exception: it hands the model real numbers (wallet balance, 7-day spend rate, most recent transaction, all SQL-computed) and lets it *describe* the risk in words — explicitly barred by its own docstring from inventing extra numbers or a fabricated risk percentage (see "Từng thử ML" in the pitch deck for why this tool no longer has an ML model behind it).
  - **HITL write proposals:** `propose_create_transaction`, `propose_create_goal`, `propose_create_category` — insert a `pending` row in `audit_logs`, never write the real table directly; the user must approve in the chat UI before anything is applied.
  - **Direct writes (no HITL):** `create_or_update_budget` (category-specific when `category_name` is given, overall budget when left empty) and `contribute_to_goal` — apply immediately (a budget is a tracked limit and a goal contribution is a progress number, neither moves real money) and still log an already-`approved` `audit_logs` row for the same admin visibility, plus render a confirmation widget.
  - **RAG/web:** `search_knowledge` (ChromaDB + Gemini embeddings over `knowledge_base/`, hybrid rerank of vector similarity + lexical term overlap, and a relevance-score floor so an off-topic query returns nothing instead of padding out to k regardless of quality), `research_web` (Tavily searches — one fast HTTP call, ~1-2s, provider-independent — then `WEB_RESEARCH_MODEL`, decoupled from `LLM_PROVIDER`, writes the grounded Vietnamese answer from Tavily's results; real citations either way). Replaced OpenAI's built-in `web_search_preview` tool, which averaged ~8.75s/call since every attempt paid for a full model completion loop around the search itself, not just the search. Both RAG/web tools persist every query + outcome to `rag_query_logs` (see Observability) because they fail soft — a zero-result call still looks like a successful `AgentToolCall`.
  - **Memory & personalization:** `remember_preference` (durable qualitative facts the user shares, e.g. a savings goal's real motivation — never a financial number, those are always recomputed live), `set_payday_and_salary` (manual override for payday/expected income, since recurring-income detection only ever fires from a CSV import and misses most users otherwise), and `analyze_spending_personality` (a DB-computed spending-behavior summary over N months, rendered as a widget — same "describe real numbers, don't invent new ones" discipline as `evaluate_spending_risk`).
  - **What-if:** `simulate` (safe arithmetic on user-supplied numbers only), `simulate_scenario` (goal what-if projection from real recent spending averages).
  - **UI artifacts:** `chart_spending_by_category`, `chart_income_vs_expense`, `chart_period_comparison`, `chart_goal_progress`, `chart_category_over_time`, `chart_spending_by_day`, `request_dashboard_summary`, `request_budget_card`, `request_user_input`, `suggest_replies` — use `response_format="content_and_artifact"` so the frontend gets structured, DB-computed data the model never restates or can drift from.
- **Flow:** see the ReAct loop diagram in `docs/architecture_diagram.md`.

### 4. Database
- **Type:** PostgreSQL by default (`postgresql+asyncpg`, via `docker-compose.yml`'s `postgres` service) — SQLite (`sqlite+aiosqlite`) is still fully supported for a no-Docker local run and is what the test suite always uses (an isolated in-memory DB per test, independent of `DATABASE_URL`). Switching is a single `DATABASE_URL` change, no code changes — both dialects are exercised by the same async SQLAlchemy models.
- **22 tables**, all owned by `src/db/models.py` (single source of truth for the schema) and versioned through Alembic — see the ER diagram and per-table reference below.
- **Migrations:** Alembic, one migration per schema change (`alembic/versions/`), applied via `alembic upgrade head`. Two Postgres-specific gotchas worth knowing if you add a migration: (1) adding an enum-typed column needs the Postgres enum type `CREATE TYPE`'d explicitly first (SQLite has no native enum type so it never needed this); (2) adding a value to an *existing* enum needs `ALTER TYPE ... ADD VALUE` on Postgres, not a column-type swap — see `alembic/versions/f1a2b3c4d5e6_*.py` for the dialect-branching pattern.

#### Entity-relationship diagram

```mermaid
erDiagram
    USERS ||--o{ CATEGORIES : "owns (personal only)"
    USERS ||--o{ TRANSACTIONS : owns
    USERS ||--o{ BUDGETS : owns
    USERS ||--o{ OVERALL_BUDGETS : owns
    USERS ||--o{ GOALS : owns
    USERS ||--o{ CHAT_MESSAGES : sends
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : "acts on (nullable)"
    USERS ||--o{ AGENT_LOGS : "triggers (nullable)"
    USERS ||--o{ RECURRING_TRANSACTIONS : owns
    USERS ||--o{ BANK_ACCOUNTS : owns
    USERS ||--o| CASH_ACCOUNTS : owns
    USERS ||--o{ USER_MEMORIES : owns
    USERS ||--o| SUBSCRIPTIONS : has
    USERS ||--o{ SUBSCRIPTION_UPGRADE_REQUESTS : requests
    USERS ||--o{ CHAT_SESSIONS : owns
    USERS ||--o{ SYSTEM_SETTINGS : "updates (nullable)"
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains

    CATEGORIES ||--o{ TRANSACTIONS : categorizes
    CATEGORIES ||--o{ BUDGETS : caps
    CATEGORIES ||--o{ RECURRING_TRANSACTIONS : categorizes

    BANK_ACCOUNTS ||--o{ TRANSACTIONS : "synced into (nullable)"
    CASH_ACCOUNTS ||--o{ TRANSACTIONS : "tagged into (nullable)"

    AGENT_LOGS ||--o{ AGENT_TOOL_CALLS : "made up of"
    AGENT_LOGS ||--o{ RAG_QUERY_LOGS : "made up of"
    AUDIT_LOGS ||--o{ CHAT_MESSAGES : "linked from (nullable)"

    USERS {
        int id PK
        string email UK "nullable — phone-only accounts allowed"
        string phone UK "nullable"
        string password_hash "nullable — Google-auth users have none"
        enum auth_provider "password | google | phone"
        enum role "user | admin"
        enum admin_role "nullable — super_admin | reviewer | read_only, only meaningful when role=admin"
        enum status "active | locked"
        int payday_day_of_month "nullable — manual override, takes priority over auto-detection"
        int expected_salary_amount "nullable — manual override"
    }
    CATEGORIES {
        int id PK
        int user_id FK "NULL = global/admin-managed"
        string name
        enum type "chi | thu"
        bool is_default
    }
    TRANSACTIONS {
        int id PK
        int user_id FK
        int category_id FK "nullable, SET NULL on delete"
        int bank_account_id FK "nullable, SET NULL — set by the SePay webhook only"
        int cash_account_id FK "nullable, SET NULL — set via TransactionCreate/Update's is_cash flag"
        date tx_date
        int amount "signed VND; +thu / -chi"
        enum status "hoan_thanh | cho_xu_ly"
        enum source "manual | csv_import | ocr | ai_agent"
    }
    BUDGETS {
        int id PK
        int user_id FK
        int category_id FK "required, CASCADE"
        string period "YYYY-MM"
        int limit_amount
    }
    OVERALL_BUDGETS {
        int id PK
        int user_id FK
        string period "YYYY-MM"
        int limit_amount
    }
    GOALS {
        int id PK
        int user_id FK
        string name
        int target_amount
        int saved_amount
        date deadline "nullable"
    }
    CHAT_SESSIONS {
        int id PK
        int user_id FK
        string title "nullable — set from the first user message once it arrives"
        datetime updated_at "indexed — sessions list ordered by this"
    }
    CHAT_MESSAGES {
        int id PK
        int user_id FK
        int session_id FK "-> chat_sessions, CASCADE"
        enum role "user | ai"
        text content
        text proposal_ids_json "nullable — JSON list of audit_logs ids; one turn can create several proposals"
        string feedback "up | down | NULL"
        text widget_json "nullable — the one UI widget this reply rendered, survives reload"
        text citations_json "nullable — RAG/web citations, survives reload"
        string image_url "nullable — chat-attached receipt/CSV image"
    }
    SUBSCRIPTIONS {
        int id PK
        int user_id FK "unique — 1 row/user, backfilled to free for every existing user"
        enum tier "free | plus | pro"
        enum status "active | expired"
        enum billing_cycle "monthly | yearly"
        date current_period_end "nullable — null for free (nothing to expire)"
    }
    SUBSCRIPTION_UPGRADE_REQUESTS {
        int id PK
        int user_id FK
        enum requested_tier "free | plus | pro"
        enum status "pending | approved | rejected — reuses ApprovalStatus"
        datetime resolved_at "nullable"
    }
    SYSTEM_SETTINGS {
        string key PK
        string value
        int updated_by_user_id FK "nullable"
    }
    ALERT_HISTORY {
        int id PK
        string key "indexed"
        string event "fired | cleared — one row per state transition, not per scheduler tick"
        string status
        float value "nullable"
        float threshold "nullable"
    }
    AGENT_LOGS {
        int id PK
        int user_id FK "nullable, SET NULL"
        string request_id "correlation id"
        float cost_usd "nullable — never guessed"
        int latency_ms
        enum status "success | error"
    }
    AGENT_TOOL_CALLS {
        int id PK
        int agent_log_id FK "CASCADE"
        string tool_name
        int duration_ms
        bool success
    }
    RAG_QUERY_LOGS {
        int id PK
        int agent_log_id FK "CASCADE"
        string tool_name "search_knowledge | research_web"
        string query
        int result_count "0 = genuine 'nothing found', not inferred from tool success"
        text cited_titles "nullable, semicolon-joined"
    }
    BANK_ACCOUNTS {
        int id PK
        int user_id FK "CASCADE"
        enum provider "sepay"
        string account_number_hash "HMAC, never the raw number"
        int current_balance "nullable — independent of the live-computed wallet balance"
        enum connection_status "connected | disconnected | error"
    }
    CASH_ACCOUNTS {
        int id PK
        int user_id FK "CASCADE, unique — one cash pocket per user"
        string name "default 'Tiền mặt'"
        int opening_balance "user-declared correction, default 0 — see note below the table"
    }
    USER_MEMORIES {
        int id PK
        int user_id FK "CASCADE"
        string content "max 300 chars, capped at 50 rows/user (oldest evicted)"
        datetime created_at
    }
    AUDIT_LOGS {
        int id PK
        int user_id FK "nullable, SET NULL"
        string action
        enum source "user | admin | ai_agent"
        enum approval "pending | approved | rejected"
        text action_payload "JSON, HITL write to apply on approval"
    }
    NOTIFICATIONS {
        int id PK
        int user_id FK
        enum type "budget_warning | budget_exceeded | goal_milestone | goal_completed | spending_pattern_alert | payday_spending_spike | small_purchase_streak"
        enum severity "info | warning | danger"
        datetime read_at "nullable"
    }
    RECURRING_TRANSACTIONS {
        int id PK
        int user_id FK
        int category_id FK "nullable, SET NULL"
        string normalized_key "dedupe key, unique per user"
        enum frequency "monthly | quarterly | yearly"
        enum status "pending_confirmation | confirmed | dismissed"
    }
    OTP_CHALLENGES {
        int id PK
        enum channel "email | sms"
        enum purpose "registration | password_reset"
        string destination "email or phone, not a user_id"
        string code_hash "HMAC-SHA256, never the raw code"
        int attempts
        datetime expires_at
    }
```

#### Per-table reference

| Table | Purpose | Notable constraints |
|---|---|---|
| `users` | Account + auth identity. `email`/`phone` both nullable (one or the other, enforced at the application layer) so Google/phone-only signups work. | Unique `email`, `phone`, `provider_user_id` |
| `categories` | Transaction taxonomy. `user_id IS NULL` = global (seeded once, no admin UI to manage them — see Security); `user_id` set = personal (self-service `/categories`, or AI-proposed via `propose_create_category`, HITL). | Two **partial** unique indexes — `(name, type)` among global rows, `(user_id, name, type)` among personal rows — so a user's own category name can't collide with another user's, but doesn't collide with the global set either |
| `transactions` | The ledger — every thu/chi row. `amount` is signed (never a separate sign column), so `SUM(amount)` directly gives balance with no extra logic. `category_id` is `SET NULL` on category delete, never cascaded, so deleting a category never deletes transaction history. | FK to `users` (CASCADE), `categories` (SET NULL) |
| `budgets` | Per-category monthly spending cap. `spent` is **never stored** — always computed live as `SUM(ABS(amount))` for that category+period, so it can never drift from the ledger (same principle used for the mocked wallet's balance). | Unique `(user_id, category_id, period)`; `category_id` required, CASCADE |
| `overall_budgets` | Same idea as `budgets` but for the user's whole month, not one category. | Unique `(user_id, period)` |
| `goals` | Savings goals. `saved_amount` *is* stored directly (unlike budget `spent`) since it's incremented by explicit contributions/wallet transfers, not derived from a transaction category. | FK to `users` (CASCADE) |
| `chat_sessions` | One conversation thread — the unit the "Lịch sử hoạt động" panel lists and switches between. `title` is set from the first user message once it arrives; a session started via "Trò chuyện mới" is titleless until then. | FK to `users`, CASCADE |
| `chat_messages` | Full conversation history, grouped by `session_id` and replayed (last 20 of the active session) as agent context each turn. `proposal_ids_json` (a JSON list, not a single FK) links an AI message back to every HITL proposal it created — one turn describing several expenses at once creates one proposal per expense, not just one. `widget_json`/`citations_json`/`image_url` persist the one UI widget, the citations, and any attached receipt/CSV image so reloading history shows them again instead of only the surrounding text. | FK to `chat_sessions`, CASCADE |
| `subscriptions` | One row per user — their billing tier. Backfilled to `free` for every existing user at migration time (unlike `cash_accounts`, created lazily) so quota checks never special-case a missing row. No payment gateway yet: `tier` is set by hand via demo seed data or the admin endpoint, not a real checkout flow. | Unique `user_id`; FK CASCADE |
| `subscription_upgrade_requests` | A user asking for a paid tier since there's no self-service checkout — an admin sees the pending request and grants it via `PUT /admin/users/{id}/subscription`, which auto-resolves the matching request. | FK to `users`, CASCADE |
| `system_settings` | Generic admin-toggleable key/value config, checked live on every request that cares about it (e.g. `chat_enabled`, the AI kill switch) — takes effect immediately, no redeploy needed. A missing key means "not overridden"; callers must fail open to normal operation, never fail closed to disabled. | PK is `key` (string), not an int id |
| `alert_history` | One row per ops-alert state *transition* (fired or cleared), not per scheduler tick — durable incident timeline (when an alert started, how long it lasted) behind the live snapshot the admin ops page shows. | No FK — standalone log table |
| `agent_logs` | One row per agent invocation — model, token split, real USD cost, latency, correlation id for cross-referencing server logs. | `user_id` SET NULL (log survives account deletion) |
| `agent_tool_calls` | One row per individual tool call *within* an agent turn (an `agent_log` can have several) — real per-tool latency/success captured via a LangChain callback, not inferred from text. | FK to `agent_logs`, CASCADE |
| `rag_query_logs` | One row per `search_knowledge`/`research_web` call — real query text, result count, and cited titles. Exists because both tools fail soft (a zero-result call still registers as a *successful* `agent_tool_calls` row), so this is the only record of retrieval effectiveness: which real queries came up empty and which docs actually get cited. Powers the admin "Giám sát AI" RAG section. | FK to `agent_logs`, CASCADE |
| `bank_accounts` | A linked bank account via SePay's Open Banking connection — one webhook payload can't self-identify its Finmate user, so this table's `sepay_bank_account_id`/`account_number_hash` route an incoming webhook to the right account. `current_balance` is independent of the app-wide wallet balance, which stays computed live from `transactions`. | FK to `users`, CASCADE; unique `(provider, sepay_bank_account_id)` |
| `cash_accounts` | The user's manually-tracked cash pocket — no external provider to sync a real balance from, unlike `bank_accounts`. `opening_balance` is a one-time, user-declared correction for cash they already had before their first transaction in Finmate (see note below the table). Created lazily on first `GET /wallet` (`get_or_create_cash_account`), not backfilled for existing users at migration time — same pattern as `users.bankhub_company_xid`. At most one per user for now; no multiple manual pockets yet. | FK to `users`, CASCADE; unique `user_id` |
| `user_memories` | Durable qualitative facts about a user the agent has remembered across conversations (written by `remember_preference`), beyond the ~20-message replay window — never a financial number, those are always recomputed from real transaction data. Rolling cap of 50/user, oldest evicted first. User can view/delete their own via Settings. | FK to `users`, CASCADE |
| `audit_logs` | Every state-changing action, HITL or direct. `action_payload` (JSON) holds the exact write to apply — this is what makes a `propose_*` tool "propose, don't write": the row exists with `approval=pending` and nothing else happens until `/proposals/{id}/approve` reads this payload and applies it for real. | `user_id` SET NULL (audit trail survives account deletion) |
| `notifications` | Write-triggered nudges (budget crossed 90%/100%, goal milestone, spending-pattern/payday/impulse-purchase alerts) — created immediately by the triggering write, not on a schedule. | FK to `users`, CASCADE |
| `recurring_transactions` | Detected repeating payment patterns (subscriptions, rent, etc.), proposed after a CSV import for the user to confirm/dismiss — never silently promoted to real transactions. | Unique `(user_id, normalized_key)` so re-detection never duplicates a pattern already seen |
| `otp_challenges` | Short-lived email/phone verification codes for registration and password reset. `code_hash` is HMAC-SHA256 (`src/services/otp.py`) — the raw code is never persisted anywhere. | Indexed on `destination` + `created_at` for rate-limit-style lookups |

Not a table: the **mocked e-wallet** has no `wallets` table at all (one existed briefly and was deliberately dropped, `alembic/versions/d93a21cab551_*.py`) — `GET /wallet`'s `balance` is `SUM(transactions.amount)` for the user **plus** `cash_accounts.opening_balance`, still computed live rather than stored as its own derived number. The `opening_balance` addend exists because "derive from transactions alone" silently breaks the moment a user's transaction history doesn't start from zero — importing one month of a bank statement (the common case; a "sao kê" covers a date range, not the account's full history since opening) would otherwise compute a balance that's just that month's net flow, not the real account balance. `opening_balance` is the one deliberately-stored exception to "derive, never store," and only for that reason — same motivation, not a contradiction of the principle. `propose_create_transaction` (chat-based entry) also accepts an `is_cash` flag, but the system prompt/tool docstring deliberately tells the model to only set it when the user's own message already signals cash (e.g. "trả tiền mặt") — never asked as a follow-up question, since transaction entry via chat is high-frequency and an extra question every time would undercut the whole point of "nhắn 1 câu là xong". A transaction with no such signal is left unassigned rather than guessed. Known follow-up, not yet built: CSV import and OCR still never set `cash_account_id`/`bank_account_id` (no cash/bank signal in a bank statement or receipt image), only the SePay webhook sets `bank_account_id`, and there's no "transfer between accounts" transaction type yet, so moving cash into a bank account has to be recorded as two separate transactions today.

### 5. Vector Store
- **Type:** ChromaDB (`langchain-chroma`), persisted to `data/chroma/` (gitignored, rebuilt via `scripts/ingest_knowledge.py`).
- **Embeddings:** Gemini `models/gemini-embedding-001` (configurable to OpenAI embeddings independently of the chat model).
- **Purpose:** RAG over 8 hand-authored personal-finance literacy documents (`knowledge_base/*.md`) — general budgeting/saving/debt advice, never the user's own transaction data.
- **Retrieval quality:** over-fetches candidates, then a hybrid rerank (vector similarity + lexical term overlap) reorders them, and a relevance-score floor (`KNOWLEDGE_BASE_RELEVANCE_THRESHOLD`, default 0.48, calibrated against the real corpus) drops weak matches — an off-topic query genuinely returns nothing instead of always padding out to k regardless of quality.

### 6. Observability (`src/services/health.py`, `cost.py`, `tool_tracking.py`, `alerts.py`, `request_context.py`)
- **Health:** `/health` and `/admin/stats` both run a live `SELECT 1` DB check and an LLM-key-configured check — no hardcoded "online" strings.
- **Cost:** per-turn `prompt_tokens`/`completion_tokens` split, USD cost computed against a static per-model price table — `None` (never guessed) for unpriced models.
- **Reliability:** a LangChain callback (`ToolCallTracker`) records real per-tool-call latency and success/failure, persisted to `agent_tool_calls` — admin can see success rate and avg latency per tool.
- **RAG effectiveness:** `search_knowledge`/`research_web` persist every query + outcome to `rag_query_logs`, split by tool since they fail for different reasons — a `search_knowledge` zero-result run is a knowledge-base content gap, a `research_web` zero-result run is a sourcing/API issue. Surfaced in `/admin/ai-oversight`: overall + per-tool zero-result rate, top/never-cited docs (local RAG only — web citations are arbitrary URLs, not a fixed corpus), and the most recent zero-result queries.
- **Alerting:** a background scheduler checks DB health, LLM key, rolling error rate, latency P95, daily AI cost, and review backlog every `ALERT_CHECK_INTERVAL_MINUTES`; emails `ADMIN_ALERT_EMAIL` on a state *transition* into a breaching condition (deduped, not resent every tick). Email delivery is provider-agnostic (`EMAIL_PROVIDER=smtp|resend`) — see Deployment Architecture for why production needs `resend`.

### 7. Subscriptions & Fair-Use Quotas (`src/services/quota.py`, `system_settings.py`)
- **Tiers:** Free / Plus / Pro, one `subscriptions` row per user (backfilled to `free`). No payment gateway exists yet — a tier is set by hand (demo seed data, or an admin via `PUT /admin/users/{id}/subscription`), not a real checkout flow; `subscription_upgrade_requests` is the self-service half, where a user asks and an admin grants.
- **Limits:** admin-editable via `system_settings` (fallback to hardcoded `QUOTA_DEFAULTS` when never set) rather than hardcoded constants, so a limit can change without a redeploy.
- **Deliberately not enforced:** the `check_*`/`should_force_*` functions in `quota.py` are intentionally no-ops — with no real payment gateway, nobody has actually failed to pay for anything, so blocking a user for being "over their limit" would just punish demo/grading traffic for no reason. Usage is still tracked and shown for real via `GET /subscription`; the functions are kept as the single place to flip real enforcement on later. Same "don't fake what isn't real yet" discipline as the rest of this doc.

## Data Flow

1. User sends a message from the frontend chat page.
2. `POST /api/v1/chat` validates the session, loads the last 20 messages as context, injects today's real date.
3. The LangGraph agent decides which tool(s) to call — DB read, RAG, web search, HITL proposal, or UI widget — possibly several in sequence.
4. Tool results (including a `ToolCallTracker` recording real latency/success) feed back into the agent, which generates the final reply.
5. The backend extracts structured artifacts (chart data, dashboard summary, citations, proposal IDs, suggested replies) straight from tool call args/artifacts — never re-parsed from the model's prose except as a regex fallback for suggestion chips.
6. Response, token usage, cost, and tool trace are persisted (`chat_messages`, `agent_logs`, `agent_tool_calls`); the frontend renders the reply plus any widgets.
7. If the agent proposed a write, the user must explicitly approve it (`POST /proposals/{id}/approve`) before any real `transactions`/`budgets`/`goals` row is touched.

## Deployment Architecture

**Local dev** (`docker-compose.yml`):

```mermaid
graph LR
    subgraph Docker[docker-compose.yml]
        FE[Frontend container<br/>Next.js standalone, port 3000]
        BE[Backend container<br/>FastAPI + agent, port 8000]
        PG[(Postgres container<br/>+ named volume, port 5432)]
    end
    FE -->|REST + httpOnly cookie| BE
    BE --> PG
    BE -.->|chat + web search| OpenAI[(OpenAI API)]
    BE -.->|embeddings only| Gemini[(Gemini API)]
    BE -.-> Email[(Email — OTP + alerts<br/>SMTP by default locally)]
```

Chroma's vector index (`data/chroma/`) is a bind-mounted directory, not a separate container.

**Production** (Render + Neon — see the "Deploy lên Render" section in the root [`README.md`](../README.md)): two independently-deployed Render web services defined in [`render.yaml`](../render.yaml), each built from its own Dockerfile, plus a managed Postgres on Neon. The frontend and backend are separate services (not a single docker-compose stack) so they redeploy independently. The browser only ever talks to the frontend's origin — Next.js proxies `/api/*` to the backend server-side (`INTERNAL_API_URL`, baked in at build time), so the auth cookie stays first-party.

```mermaid
graph LR
    User([Internet]) -->|HTTPS| FE[finmate-frontend<br/>Next.js standalone<br/>*.onrender.com]
    FE -->|proxy /api/*, INTERNAL_API_URL| BE[finmate-backend<br/>FastAPI + agent<br/>*.onrender.com]
    BE -->|TLS, asyncpg| PG[(Neon Postgres)]
    BE -.->|chat + web search| OpenAI[(OpenAI API)]
    BE -.->|embeddings only| Gemini[(Gemini API)]
    BE -.->|HTTPS API| Resend[(Resend — OTP + alerts)]
    BE -.->|webhook| SePay[(SePay bank sync)]
```

Both services auto-deploy from GitHub on push. Alembic migrations run on every backend start (a no-op when already current), and `SEED_DEMO_DATA=true` seeds the demo accounts idempotently — Render's free tier has no shell to run scripts by hand. The Chroma RAG index (`data/chroma/`) is prebuilt and committed, so it ships inside the backend image; rebuild it locally with `scripts/ingest_knowledge.py` after editing `knowledge_base/*.md`. Free-tier instances sleep after 15 minutes idle and have an ephemeral disk (chat image uploads don't survive a restart; all real data lives in Neon).

**Why production email is Resend, not SMTP:** Render's free tier and Railway both block outbound SMTP (ports 25/465/587) on the shared network for abuse prevention — confirmed by testing raw socket connects from inside the backend container (on Railway, the original host): HTTPS succeeded, SMTP ports failed with `OSError: Network is unreachable` regardless of SMTP config. This silently broke both OTP delivery and alert emails until diagnosed. `EMAIL_PROVIDER=resend` switches `send_email_sync` to Resend's HTTPS API, which isn't subject to the same block; `EMAIL_PROVIDER=smtp` (the default) is still fully supported and is what local dev uses.

## Security

- API keys and secrets live in `.env` (gitignored, never committed) — see `.env.example` for the full list.
- Passwords bcrypt-hashed; sessions are JWTs in httpOnly cookies, not `localStorage`.
- Input validation via Pydantic schemas on every request body.
- CORS restricted to `CORS_ORIGINS` (defaults to the local dev frontend origin).
- Prompt-injection mitigation: transaction `description`/`note` fields (user-authored free text that flows back into the model's context) are explicitly framed in the system prompt as inert data, never instructions to follow.
- HITL by design for `transactions`/`goals`: the agent has no code path that writes either directly — only `propose_*` tools exist, and the approve endpoint checks the proposal belongs to the caller (or the caller is an admin). `budgets`/`overall_budgets` are the deliberate exception (`create_or_update_budget` writes directly, see Backend above) — lower stakes than a ledger write since a budget never moves money, and a wrong one is a one-message fix rather than bad historical data.
- Admin RBAC: a single `role=admin` is no longer "all admin actions" — `admin_role` (`super_admin`/`reviewer`/`read_only`) gates specific admin routes (e.g. only `super_admin`/`reviewer` can act on the Review Queue). PII in admin-visible audit text (emails, long numeric sequences) is masked before display.
- Rate limiting: a baseline in-process limiter (`src/services/rate_limit.py`) caps `/auth/*` and `/chat` requests per minute per IP — intentionally a single-process baseline, not a distributed one; a multi-instance deployment would need the same limits enforced at a shared gateway/Redis layer.
- Production-startup validation (`validate_production_settings`, `src/config.py`) fails closed rather than logging: refuses to start in `APP_ENV=production` with a default/short `SECRET_KEY`, `OTP_DEBUG=true`, permissive `CORS_ORIGINS`, a non-Postgres `DATABASE_URL`, missing `ADMIN_ALERT_EMAIL`, incomplete email-provider config, `AGENT_VERSION=local`, or a missing LLM API key for the selected provider.
- No admin surface for categories: an earlier `/admin/categories` endpoint queried the `categories` table with no `user_id` filter, so it could return (and let admin edit/delete) any user's personal categories, not just the global ones its own UI claimed to manage — a real cross-user data exposure. Removed entirely rather than patched with a filter, since admin has no legitimate reason to browse categories at all; global categories are seeded once (`scripts/seed_db.py` / Alembic) and otherwise immutable.
- No admin bypass on HITL proposals: `/proposals/{id}` (view/approve/reject) previously let any admin act on another user's *pending* proposal — not just view it, but approve it, which writes a real transaction/budget/goal change into that user's account without them ever clicking approve. This was flagged as an open question during the tiendo/BA-spec review and never actually decided; removed rather than left ambiguous, since a HITL proposal is the user's own pending financial decision and admin has no legitimate reason to act on it for them.

## Design Decisions

| Decision | Choice | Reason |
|----------|--------|--------|
| Framework | FastAPI | Async, auto-docs (`/docs`), Pydantic type safety end-to-end |
| Agent | LangGraph `create_react_agent` | Battle-tested ReAct loop, first-class tool-calling, easy to add tools without hand-rolling a state machine |
| LLM | Configurable via `LLM_PROVIDER` (OpenAI/Gemini/OpenAI-compatible); production runs OpenAI `gpt-4o-mini` | Fast/cheap enough for a chat agent with many tool round-trips; `research_web` uses Tavily for real, cited web grounding — provider-independent, and roughly 4-8x faster than the OpenAI built-in tool it replaced |
| Database | PostgreSQL by default, SQLite still supported | Async SQLAlchemy makes it a one-line `DATABASE_URL` swap either way; Postgres is the default because it's what's actually deployed (`docker-compose.yml`), SQLite remains the zero-setup option for a no-Docker local run and is what the test suite always uses |
| Frontend | Next.js 15 (App Router) | File-based routing matches the app's many user/admin pages; React Server/Client Components as needed |
| Numbers policy | Code/SQL-computed only, never LLM-estimated | A finance app is the one place a plausible-sounding wrong number is actively harmful — this is the project's core non-negotiable |
| Writes policy | HITL proposal + explicit approval for transactions/goals; budgets apply immediately | The agent acting on a misheard/misread amount without confirmation is an unacceptable failure mode for money data — but a budget limit never moves money, so gating it behind an extra click too was pure friction for no real safety gain |
