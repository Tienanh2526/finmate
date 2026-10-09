# Architecture Diagram — Finmate

## System Overview

```mermaid
graph TB
    User([Người dùng]) -->|HTTPS, JWT cookie| UI[Next.js 15 Frontend<br/>React 19 + Tailwind v4]
    UI -->|REST /api/v1| MW[Correlation-ID + CORS middleware]
    SePayHook([SePay webhook<br/>ngân hàng thật báo giao dịch]) -->|HTTPS, HMAC signature| MW

    subgraph Backend["FastAPI Backend"]
        MW --> Routes[API Routes<br/>chat · transactions · budgets · goals · recurring ·<br/>bank_accounts/sepay/bankhub · ocr · usage · auth]
        Routes -->|role=admin, RBAC-gated| Admin[Admin routes<br/>super_admin / reviewer / read_only]
        Routes --> Agent[LangGraph Agent<br/>create_react_agent, 1 instance / user]
        Agent --> LLM[LLM via LLM_PROVIDER<br/>production: OpenAI gpt-4o-mini]
        Agent --> Tools[Agent Tools]
        Tools --> DBTools[DB read tools<br/>get_spending_summary, get_budget_status,<br/>forecast_spending, get_goals, evaluate_spending_risk]
        Tools --> HITL[propose_* tools<br/>never write directly]
        Tools --> RAG[search_knowledge<br/>ChromaDB RAG]
        Tools --> WebT[research_web<br/>Tavily search, real citations]
        Tools --> Scenario[simulate_scenario<br/>what-if goal simulator]
        Tools --> Widgets[UI widget tools<br/>chart_* / dashboard_summary / budget_card]
        Routes --> OCR[OCR hoá đơn<br/>Vision model to proposal, HITL]
        BankSync[bank_sync service<br/>LLM phân loại, chưa chắc to hàng đợi admin]
        Recurring[Recurring-transaction detector<br/>date-gap + amount math, code only]
        Alerts[Alert scheduler<br/>DB/LLM health + error-rate threshold]
        Quota[Subscription tier + quota check<br/>Free/Plus/Pro — tracked, not yet enforced]
    end

    MW --> BankSync
    BankSync --> DB[(SQLite dev /<br/>PostgreSQL prod)]
    OCR --> DB
    DBTools --> DB
    HITL -->|INSERT pending| DB
    RAG --> Vector[(ChromaDB<br/>Gemini/OpenAI embeddings)]
    WebT -.->|HTTPS API| TavilyAPI[(Tavily Search API)]
    Routes -->|after CSV import confirm| Recurring
    Recurring --> DB
    Routes --> Quota
    Quota --> DB
    Alerts --> DB
    Alerts -->|threshold breach| Email[[Email alert<br/>SMTP dev / Resend prod]]
    UI -->|approve/reject| Routes
```

## Agent Reasoning Loop (ReAct)

```mermaid
graph LR
    START((Tin nhắn user)) --> Ctx[Nạp 20 tin nhắn gần nhất<br/>làm context]
    Ctx --> Think{Agent chọn tool<br/>theo system prompt}
    Think -->|Số liệu thật của user| DBTool[get_spending_summary /<br/>get_budget_status / get_goals]
    Think -->|Tư vấn tài chính chung| RAGTool[search_knowledge<br/>RAG nội bộ, có trích dẫn]
    Think -->|Cần thông tin mới| WebTool[research_web<br/>có trích dẫn nguồn thật]
    Think -->|Muốn ghi giao dịch/mục tiêu| ProposeTool[propose_create_transaction /<br/>propose_create_goal]
    Think -->|Muốn đặt/sửa ngân sách| BudgetTool[create_or_update_budget /<br/>create_or_update_overall_budget]
    Think -->|Cần biểu đồ/tổng quan| WidgetTool[chart_* tools /<br/>request_dashboard_summary / request_budget_card]
    Think -->|"Nếu tôi giảm chi X thì..."| SimTool[simulate_scenario]
    DBTool --> Think
    RAGTool --> Think
    WebTool --> Think
    WidgetTool --> Think
    SimTool --> Think
    ProposeTool --> Pending[INSERT audit_logs<br/>approval=pending]
    Pending --> WaitUser[Chờ người dùng<br/>Phê duyệt / Từ chối]
    BudgetTool --> Applied[Ghi thẳng Budget/OverallBudget<br/>+ INSERT audit_logs approval=approved<br/>không chờ duyệt]
    Applied --> Think
    Think -->|Đủ dữ liệu để trả lời| Reply[Sinh câu trả lời<br/>+ suggest_replies]
    Reply --> END((Trả về /chat))
```

**Nguyên tắc cốt lõi (zero-hallucination numbers):** agent không bao giờ tự cộng/trừ số liệu giao dịch — mọi tổng hợp đều qua `get_spending_summary` (tính bằng SQL trong `src/services/analytics.py`). `simulate` (arithmetic thuần) chỉ dùng khi người dùng tự cho sẵn số, tuyệt đối không dùng để tổng hợp dữ liệu thật.

## HITL Approval Flow (sequence)

```mermaid
sequenceDiagram
    participant U as User
    participant FE as Frontend (chat)
    participant API as FastAPI /chat
    participant Agent as LangGraph Agent
    participant DB as Database

    U->>FE: "tôi vừa chi 50k ăn trưa"
    FE->>API: POST /api/v1/chat
    API->>Agent: agent.ainvoke(messages)
    Agent->>Agent: gọi tool propose_create_transaction
    Agent->>DB: INSERT audit_logs (source=ai_agent, approval=pending)
    Agent-->>API: "Đã tạo đề xuất #12 chờ phê duyệt"
    API-->>FE: response + proposal_ids=[12]
    FE-->>U: hiện nút "Xem đề xuất"
    U->>FE: bấm "Phê duyệt"
    FE->>API: POST /api/v1/proposals/12/approve
    API->>DB: INSERT transactions (source=ai_agent)
    API->>DB: UPDATE audit_logs SET approval='approved'
    API-->>FE: 200 OK
    FE-->>U: giao dịch xuất hiện trong Dashboard
```

## Recurring-Transaction Detection Flow

```mermaid
graph LR
    Upload[User import file sao kê<br/>CSV/Excel] --> Preview[POST .../import-csv/preview<br/>parse + AI gợi ý danh mục, chưa ghi DB]
    Preview --> Confirm[POST .../import-csv/confirm<br/>ghi transactions thật]
    Confirm --> Detect[detect_and_upsert_recurring_transactions]
    Detect --> Group[Group theo type + mô tả đã chuẩn hóa<br/>loại bỏ số tham chiếu]
    Group --> Cluster[Cluster theo số tiền<br/>dung sai ±15%]
    Cluster --> Classify{Khoảng cách ngày<br/>giữa các lần?}
    Classify -->|25-35 ngày| Monthly[Hàng tháng]
    Classify -->|80-100 ngày| Quarterly[Hàng quý]
    Classify -->|350-380 ngày| Yearly[Hàng năm]
    Classify -->|Không đều| Skip[Bỏ qua — không phải định kỳ]
    Monthly --> Card[Thẻ 'Giao dịch định kỳ'<br/>status=pending_confirmation]
    Quarterly --> Card
    Yearly --> Card
    Card --> Decide{User xác nhận?}
    Decide -->|Xác nhận| Confirmed[status=confirmed]
    Decide -->|Bỏ qua| Dismissed[status=dismissed<br/>không hỏi lại pattern này nữa]
```

## Component Details

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Frontend | Next.js 15 + React 19 + Tailwind v4 | UI, real-time chat widgets (chart/dashboard/budget-card/goal-simulator), admin portal |
| Backend | FastAPI + Uvicorn | REST API, auth, HITL orchestration, correlation-ID middleware |
| Agent | LangGraph `create_react_agent` | Tool-calling ReAct loop, 1 cached instance per user |
| LLM | Configurable via `LLM_PROVIDER` (OpenAI / Gemini / OpenAI-compatible); production runs OpenAI `gpt-4o-mini` | Chat + tool-calling; `research_web` uses Tavily (not the chat LLM) for real, cited web grounding |
| Bank sync | SePay webhook, HMAC-verified | Real bank transactions land within seconds; LLM-classified, low-confidence results route to an admin review queue instead of auto-committing |
| Database | PostgreSQL (default, what's actually deployed) / SQLite (still supported, used by the test suite) | 22 tables — `users`, `transactions`, `budgets`, `goals`, `subscriptions`, `bank_accounts`, `recurring_transactions`, `agent_logs`, `agent_tool_calls`, `audit_logs`, `notifications`, `system_settings`, `alert_history`, and more — full ER diagram in [`ARCHITECTURE.md`](ARCHITECTURE.md#entity-relationship-diagram) |
| Subscriptions | `subscriptions` + `system_settings`-backed quota | Free/Plus/Pro tiers, admin-editable limits — usage tracked and shown for real, enforcement deliberately a no-op until a real payment gateway exists |
| Vector Store | ChromaDB + Gemini embeddings (configurable to OpenAI) | RAG over 8 hand-authored personal-finance docs (`knowledge_base/`) |
| Observability | Custom (`src/services/health.py`, `cost.py`, `tool_tracking.py`, `alerts.py`, `request_context.py`) | Live health checks, per-request cost, per-tool latency/success, correlation IDs, threshold email alerts |
| Migrations | Alembic | Schema versioned, applied via `alembic upgrade head` |

## Deployment Architecture

Local dev (`docker-compose.yml`):

```mermaid
graph LR
    subgraph Docker["Docker Compose"]
        FE[Frontend container<br/>Next.js]
        BE[Backend container<br/>FastAPI + Uvicorn]
        DBC[(Database volume<br/>SQLite file / Postgres container)]
    end
    FE -->|REST| BE
    BE --> DBC
    BE -.->|chat + web search| OpenAI[(OpenAI API)]
    BE -.->|embeddings only| Gemini[(Gemini API)]
    BE -.->|SMTP by default locally| Mail[(Email — OTP + alerts)]
```

Production (Render + Neon — xem mục "Deploy lên Render" trong [`README.md`](../README.md)): 2 web service độc lập (frontend, backend) + Postgres managed trên Neon, sơ đồ đầy đủ + lý do thiết kế ở [`ARCHITECTURE.md`](ARCHITECTURE.md#deployment-architecture).
