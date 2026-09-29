# Vunli — AI Agent Trợ lý Tài chính Cá nhân

> Người dùng có hàng trăm giao dịch mỗi tháng qua ví điện tử/ngân hàng nhưng không nắm được tiền đi đâu, không lập được ngân sách — đặc biệt là sinh viên và người mới đi làm chưa có kỹ năng kiểm soát dòng tiền. Hầu hết app chỉ liệt kê sao kê thô, không giải thích, không cảnh báo, không giúp lập kế hoạch. Vunli là một AI agent trò chuyện được (kể cả bằng giọng nói), đọc dữ liệu tài chính thật của người dùng (không đoán số), chủ động cảnh báo khi sắp vượt ngân sách, và mọi giao dịch/mục tiêu AI đề xuất đều cần người dùng xác nhận trước khi ghi (Human-in-the-loop).
>
> *Ghi chú: tên sản phẩm hiển thị là "Vunli"; một số định danh kỹ thuật nội bộ (tên database, package name, seed data...) vẫn giữ nguyên `finmate` vì đổi tên chỉ ở tầng thương hiệu/người dùng, không rename lại toàn bộ hạ tầng.*

## Vấn đề (Problem)

- Người dùng cá nhân (đặc biệt sinh viên, người mới đi làm) không có công cụ nào giải thích *tại sao* họ hết tiền cuối tháng — chỉ có bảng sao kê thô.
- Lập ngân sách thủ công trên Excel/app truyền thống đòi hỏi tự phân loại từng giao dịch, dễ bỏ cuộc sau vài tuần.
- Các app quản lý chi tiêu phổ biến (Money Lover, Sổ Thu Chi...) không có trợ lý hội thoại — muốn biết "tháng này tôi tiêu nhiều nhất vào đâu" vẫn phải tự vào từng màn hình xem.
- Giao dịch định kỳ (tiền nhà, gói cước, bảo hiểm) không được nhận diện tự động — người dùng dễ quên hoặc bị động khi khoản đó tăng giá.

## Giải pháp (Solution)

Vunli là một AI agent (LangGraph + Gemini) tích hợp trong web app quản lý chi tiêu cá nhân:

- **Chat với AI agent** — hỏi bằng ngôn ngữ tự nhiên ("tháng này tôi chi nhiều nhất vào đâu?", "tôi nên để dành bao nhiêu cho quỹ dự phòng?"), agent tự chọn tool phù hợp (tra cứu DB, RAG tài liệu nội bộ, web search có trích dẫn) — **không bao giờ tự cộng/trừ số liệu trong đầu**, mọi con số đều tính bằng SQL/code. Hỗ trợ cả **giọng nói** — nói câu hỏi bằng mic, AI đọc câu trả lời lại (browser-native speech, không tốn API).
- **Trực quan hóa động** — 5 tool vẽ biểu đồ riêng biệt theo mục đích (chi tiêu theo danh mục, thu/chi theo tháng, tiến độ mục tiêu, một danh mục theo thời gian, chi tiêu theo ngày) thay vì một tool chung — agent chọn đúng loại biểu đồ theo đúng câu hỏi, kể cả khi câu hỏi so sánh nhiều tháng/nhiều danh mục cùng lúc.
- **Human-in-the-loop (HITL)** — agent không bao giờ tự ghi giao dịch hay tạo mục tiêu; mọi đề xuất đều phải người dùng bấm "Phê duyệt" trong khung chat trước khi ghi. Riêng đặt/sửa ngân sách áp dụng ngay (không qua duyệt) vì chỉ là hạn mức theo dõi, không di chuyển tiền — vẫn ghi đầy đủ vào nhật ký audit.
- **What-if goal simulator** — "nếu tôi giảm chi ăn uống 300k/tháng thì bao lâu đạt mục tiêu tiết kiệm?" — tính từ trung bình chi tiêu thật, hiển thị biểu đồ dự phóng theo từng mục tiêu.
- **Import sao kê ngân hàng (CSV/Excel)** — tự nhận diện header, alias tên cột tiếng Việt, gợi ý danh mục bằng AI cho dòng chưa khớp.
- **Phát hiện giao dịch định kỳ** — sau khi import, hệ thống tự rà soát lịch sử giao dịch (khoảng cách ngày + số tiền lặp lại, tính bằng code, không phải AI đoán) để phát hiện khoản chi hàng tháng/quý/năm và đề xuất xác nhận.
- **Tự động phân loại danh mục (AI)** — cùng một bộ phân loại AI (`src/services/categorization.py`) được dùng ở nhiều nơi: import CSV/bank-sync (đã có), giao dịch tạo qua chat khi không nói rõ danh mục, giao dịch định kỳ phát hiện được từ dữ liệu chưa phân loại, và `scripts/backfill_categories.py` để phân loại lại dữ liệu cũ theo lô. Dưới ngưỡng tin cậy (`CLASSIFICATION_CONFIDENCE_THRESHOLD`, mặc định 0.6) luôn để trống + đánh dấu `needs_review` thay vì đoán bừa.
- **OCR hóa đơn** — chụp/tải ảnh hóa đơn, Gemini Vision trích xuất số tiền/ngày/mô tả, người dùng xác nhận trước khi lưu.
- **Cảnh báo chủ động** — vượt 90%/100% ngân sách, đạt mốc mục tiêu tiết kiệm, sắp tới giai đoạn hay chi tiêu nhiều trong tháng.
- **Bộ nhớ dài hạn + coaching chủ động** — agent ghi nhớ sở thích/hoàn cảnh người dùng tự chia sẻ (`remember_preference`, người dùng xem/xóa được ở Cài đặt), và khi người dùng nói về một khoản chi *dự định* (chưa xảy ra), agent bắt buộc đối chiếu với ngân sách/dự báo thật + bộ nhớ đã lưu trước khi khuyên, thay vì trả lời chung chung.
- **Ngày nhận lương & nhịp tài chính** — người dùng có thể khai báo ngày nhận lương/thu nhập dự kiến (qua Cài đặt hoặc nhắn trong chat), dashboard dùng số này để tính "còn bao nhiêu ngày tới lương, có thể chi bao nhiêu/ngày" — không đoán mò khi chưa có đủ lịch sử thu nhập.
- **Admin observability** — RBAC 3 cấp (`super_admin`/`reviewer`/`read_only`), Review Queue duyệt giao dịch AI phân loại độ tin cậy thấp (có che PII), trang Vận hành theo dõi cost ($/request), latency P95, error rate, backlog review — cảnh báo qua email khi vượt ngưỡng — và trang Giám sát AI theo dõi cả hiệu quả RAG (tỉ lệ tìm được tài liệu, tài liệu chưa từng được trích dẫn) tách riêng theo từng tool.
- **Rate limiting** — giới hạn request/phút cho `/auth/*` và `/chat` theo IP, chống brute-force/spam cơ bản.

## Target User

- **Primary:** Sinh viên và người mới đi làm (22–30 tuổi) tại Việt Nam, thu nhập không ổn định, chưa có thói quen lập ngân sách, muốn một trợ lý "nhắc và giải thích" thay vì tự phân tích số liệu.
- **Secondary:** Người dùng đã có thói quen quản lý chi tiêu nhưng muốn tự động hóa việc nhập liệu (import sao kê hàng loạt, OCR hóa đơn) và nhận cảnh báo sớm thay vì tự kiểm tra định kỳ.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| AI Agent | LangGraph (`create_react_agent`) + LLM provider chọn qua `LLM_PROVIDER` (`openai`/`google`/`openai_compatible`) — production đang chạy OpenAI `gpt-4o-mini`; embeddings cho RAG luôn dùng Gemini bất kể provider chat nào; `research_web` dùng Tavily để tìm kiếm (nhanh, ~1-2s) rồi `WEB_RESEARCH_MODEL` viết câu trả lời từ kết quả tìm được |
| Backend | FastAPI + Python 3.11, async SQLAlchemy 2.0 + Alembic |
| Frontend | Next.js 15 + React 19 + TypeScript + Tailwind v4 |
| Database | PostgreSQL (qua `docker compose up`, xem `docker-compose.yml`) — SQLite vẫn dùng được (chỉ đổi `DATABASE_URL`) nhưng không còn là mặc định |
| Vector Store | ChromaDB (RAG nội bộ) + Gemini embeddings |
| Auth | bcrypt password hash + JWT trong httpOnly cookie |
| Observability | Structured logging + correlation ID middleware, cost/latency/error tracking, email alerting |

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [Pitch Deck](docs/presentation/Vunli-Pitch-Deck.pptx) · [dàn ý & kịch bản demo](docs/presentation/README.md) | Slide Demo Day, cấu trúc 10 slide, kịch bản demo |
| [Product Brief](docs/Vunli_Product_Brief_A2.docx) | Tóm tắt sản phẩm |
| [Sơ đồ kiến trúc](docs/architecture_diagram.md) · [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kiến trúc hệ thống, agent loop, ERD, deploy |
| [BA Spec](docs/ba/Vunli-BA-Spec.md) | Tài liệu Business Analysis đầy đủ |
| [Luồng người dùng mẫu](docs/user-flow-mau.md) | Hành trình người dùng từ đăng ký đến báo cáo |
| [Evaluation Report](docs/eval/report.md) | Metrics, RAG quality, latency, test case với LLM thật |
| [Phản hồi người dùng](docs/feedback.md) | Tổng hợp feedback & kế hoạch cải tiến |

## Deploy lên Render (miễn phí)

Repo có sẵn [`render.yaml`](render.yaml) (Render Blueprint) tạo 2 web service: `vunli-backend` (FastAPI) và `vunli-frontend` (Next.js). Database dùng **Neon** (Postgres free).

1. **Database** — tạo project ở https://neon.tech (region Singapore), copy *connection string* (`postgresql://...?sslmode=require`). Dán nguyên văn được, `src/config.py` tự đổi sang driver asyncpg.
2. **Resend** — tạo API key ở https://resend.com (Render free chặn SMTP, OTP gửi qua Resend). `onboarding@resend.dev` chỉ gửi được tới email đã đăng ký tài khoản Resend; muốn gửi cho mọi người thì verify domain riêng.
3. **Render** — https://render.com → *New* → *Blueprint* → chọn repo này. Điền các biến Render hỏi:
   - `DATABASE_URL`: URL Neon ở bước 1
   - `CORS_ORIGINS`: `https://vunli-frontend.onrender.com`
   - `INTERNAL_API_URL`: `https://vunli-backend.onrender.com`
   - `OPENAI_API_KEY`, `GOOGLE_API_KEY`, `TAVILY_API_KEY`, `RESEND_API_KEY`, `ADMIN_ALERT_EMAIL` (bắt buộc); các biến còn lại có thể để trống.
4. Sau khi deploy xong, kiểm tra URL thật của 2 service (Render có thể thêm hậu tố nếu tên đã bị dùng). Nếu khác, sửa `CORS_ORIGINS` (backend) và `INTERNAL_API_URL` (frontend) rồi **Manual Deploy** lại — `INTERNAL_API_URL` được gắn lúc build nên phải build lại frontend.
5. Mở `https://<backend>/health` → `{"status": "ok"}`, rồi mở frontend và đăng nhập bằng tài khoản demo bên dưới (`SEED_DEMO_DATA=true` tự tạo khi backend khởi động).

Lưu ý gói free: mỗi service **ngủ sau 15 phút** không có request — lần mở đầu tiên mất ~1 phút để thức dậy. Ổ đĩa không lưu lâu dài: ảnh chat upload sẽ mất khi service restart (dữ liệu chính nằm ở Neon nên không ảnh hưởng).

Chạy toàn bộ bằng Docker ở máy local: `docker compose up -d --build` (cần file `.env`).

## Quick Start

Cần **2 terminal** — backend và frontend là 2 process riêng.

### 1. Backend (FastAPI + LangGraph agent)

```bash
# từ thư mục gốc repo
cp .env.example .env
# mở .env, điền OPENAI_API_KEY=<key của bạn> (provider chat mặc định)
# và GOOGLE_API_KEY=<Gemini key của bạn> (luôn cần — dùng cho embeddings/RAG)
# đổi SECRET_KEY=<giá trị random> — bắt buộc ngoài môi trường dev cá nhân
#   tạo bằng: python -c "import secrets; print(secrets.token_hex(32))"

pip install -r requirements.txt

# khởi động PostgreSQL (chỉ service DB, không cần build backend/frontend image)
docker compose up -d postgres

# áp dụng migration (tạo bảng trong Postgres)
python -m alembic upgrade head

# tùy chọn: seed dữ liệu demo (2 user, 9 danh mục, giao dịch/ngân sách/mục tiêu mẫu)
python scripts/seed_db.py

# index RAG đã có sẵn trong data/chroma — chỉ cần chạy lại khi sửa knowledge_base/*.md
# python scripts/ingest_knowledge.py

uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

Kiểm tra nhanh: `http://localhost:8000/health` phải trả `{"status": "ok", ...}`, `http://localhost:8000/api/v1/status` phải báo `"status": "ready"` sau khi `GOOGLE_API_KEY` được nhận.

### 2. Frontend (Next.js)

```bash
cd frontend
npm install
npm run dev
```

Mở `http://localhost:3000`. `frontend/lib/api.ts` mặc định trỏ tới `http://localhost:8000` — đặt `NEXT_PUBLIC_API_URL` trong `frontend/.env.local` nếu backend chạy ở nơi khác.

### Tài khoản demo (đăng nhập thật — bcrypt + JWT session)

| Role | Email | Password |
|---|---|---|
| User | `user@finmate.vn` | `user123` |
| Admin | `admin@finmate.vn` | `admin123` |

Chạy `python scripts/seed_db.py` cũng tạo thêm 4 tài khoản mock (`bich@finmate.vn`, `hung@finmate.vn`, `lan@finmate.vn`, `quan@finmate.vn`, mật khẩu `demo123`), mỗi tài khoản có sẵn 3 tháng lịch sử giao dịch (~20 giao dịch/tháng, thu nhập khác nhau) — dùng để demo các tính năng cần nhiều dữ liệu/nhiều người dùng (admin observability, báo cáo, so sánh xu hướng).

## Biến môi trường (Env vars)

Đầy đủ trong [`.env.example`](.env.example). Quan trọng nhất:

| Biến | Bắt buộc | Ghi chú |
|---|---|---|
| `LLM_PROVIDER` | — | `openai` (mặc định) / `google` / `openai_compatible` — chọn model chat/tool-calling |
| `OPENAI_API_KEY` | ✅ (nếu `LLM_PROVIDER=openai`, mặc định) | Bắt buộc để agent hoạt động thật với provider mặc định |
| `GOOGLE_API_KEY` | ✅ (luôn cần) | Dùng cho embeddings (RAG) bất kể chọn provider chat nào; cũng cần nếu `LLM_PROVIDER=google` |
| `SECRET_KEY` | ✅ ngoài dev | Ký JWT session — đổi khỏi giá trị mặc định insecure |
| `DATABASE_URL` | — | Mặc định `postgresql+asyncpg://finmate:finmate@localhost:5432/finmate` (khớp `docker-compose.yml`); có thể đổi lại sang `sqlite+aiosqlite:///...` nếu muốn chạy không cần Postgres |
| `CHROMA_PERSIST_DIR` | — | Nơi lưu vector index RAG |
| `EMAIL_PROVIDER` | — | `smtp` (mặc định) hoặc `resend`. Production (Render/Railway) phải dùng `resend` — các host này chặn outbound SMTP (25/465/587) ở tầng network để chống spam, nên `smtplib` luôn lỗi "Network is unreachable" dù cấu hình SMTP đúng; Resend gọi HTTPS nên không bị chặn. Local dev vẫn dùng SMTP mặc định là được |
| `RESEND_API_KEY`/`RESEND_FROM_EMAIL` | ✅ nếu `EMAIL_PROVIDER=resend` | API key Resend + địa chỉ gửi (`onboarding@resend.dev` dùng được ngay, không cần verify domain riêng) |
| `SMTP_HOST`/`SMTP_USERNAME`/`SMTP_PASSWORD`/`SMTP_FROM_EMAIL` | ✅ nếu `EMAIL_PROVIDER=smtp` ở prod | Gửi OTP thật và alert email khi dùng SMTP — bỏ trống thì OTP debug-mode + alert chỉ log warning |
| `ADMIN_ALERT_EMAIL` | — | Email nhận cảnh báo khi DB offline / thiếu API key / tỉ lệ lỗi hoặc latency P95 vượt ngưỡng |
| `WEB_SEARCH_ENABLED` | — | Bật/tắt tool tra cứu web có trích dẫn (real citations) |
| `WEB_SEARCH_CONTEXT_SIZE`/`WEB_SEARCH_MAX_ATTEMPTS` | — | `low`/`medium`/`high` và 1-3 lần thử — tool này chiếm phần lớn P95 latency của agent (~8.75s/lần gọi thật), hai biến này đánh đổi độ sâu tìm kiếm lấy tốc độ |
| `KNOWLEDGE_BASE_RELEVANCE_THRESHOLD` | — | Ngưỡng điểm liên quan (0-1, mặc định 0.48) để `search_knowledge` chấp nhận một tài liệu — dưới ngưỡng thì coi là "không tìm thấy" thay vì luôn trả đủ k kết quả bất kể có liên quan hay không |
| `SEPAY_API_TOKEN`, `SEPAY_WEBHOOK_SECRET` | ✅ (nếu dùng liên kết ngân hàng thật) | Token API + secret xác thực webhook cho tính năng đồng bộ giao dịch ngân hàng qua SePay — đầy đủ ở `.env.example` |
| `CLASSIFICATION_CONFIDENCE_THRESHOLD` | — | Ngưỡng tin cậy (0–1, mặc định 0.6) cho mọi lần AI gợi ý danh mục — dưới ngưỡng thì để trống + `needs_review` |
| `NEXT_PUBLIC_API_URL` (frontend) | — | URL backend, đặt trong `frontend/.env.local` |
| `NEXT_PUBLIC_GOOGLE_CLIENT_ID` (frontend) | — | Bật nút "Đăng nhập bằng Google" — bỏ trống thì nút này tự ẩn |

## Câu hỏi mẫu để thử (Sample queries)

Đăng nhập bằng tài khoản demo ở trên, vào **Vunli AI** (`/user/ai-chat`) và thử:

| Câu hỏi | Tool được gọi | Kết quả |
|---|---|---|
| "Cho tôi xem tổng quan tài chính tháng này" | `request_dashboard_summary` | Widget dashboard: thu/chi/số dư/ngân sách/mục tiêu, số liệu tính thẳng từ DB |
| "Tháng này tôi chi nhiều nhất vào đâu?" | `get_spending_summary` | Tổng hợp SQL theo danh mục, không phải AI ước lượng |
| "Nếu tôi giảm chi ăn uống 300k mỗi tháng thì bao lâu đạt mục tiêu tiết kiệm?" | `simulate_scenario` | Widget mô phỏng what-if với biểu đồ dự phóng từng tháng cho mỗi mục tiêu |
| "Tôi nên để dành bao nhiêu tiền cho quỹ dự phòng khẩn cấp?" | `search_knowledge` | Trả lời trích dẫn tài liệu nội bộ thật, hiện trong bảng "Nguồn tham khảo" |
| "Lãi suất gửi tiết kiệm ngân hàng nào cao nhất hiện nay?" | `research_web` | Câu hỏi có thông tin đổi theo thời gian → agent tự chuyển sang tìm kiếm web thật (Tavily), trích dẫn nguồn có URL |
| "Tôi vừa chi 50k ăn trưa" | `propose_create_transaction` | Tạo đề xuất chờ phê duyệt (HITL) — không tự ghi thẳng vào DB |
| "Tôi muốn để dành 2 triệu đi du lịch" | `request_user_input` → `propose_create_goal` | Hỏi ngày hoàn thành trước, chờ người dùng chọn, rồi mới tạo đề xuất mục tiêu |
| "Ngân sách ăn uống của tôi còn bao nhiêu?" | `request_budget_card` | Thẻ ngân sách một danh mục, có % đã dùng và số ngày còn lại |
| "So sánh chi tiêu giải trí tháng 7 và tháng 8" | `chart_category_over_time` | Biểu đồ đường một danh mục theo thời gian — không nhầm sang biểu đồ thu/chi tổng quát dù câu hỏi có chữ "so sánh...tháng" |

Ngoài chat, có thể thử trực tiếp: import file sao kê CSV/Excel ở `/user/import-csv` (sẽ tự phát hiện giao dịch định kỳ nếu có ≥2 lần lặp lại đều đặn), hoặc chụp ảnh hóa đơn ở `/user/ocr`.

## Cấu trúc dự án

```
├── src/
│   ├── agents/                # LangGraph agent + tools (db, action/HITL, finance/RAG, scenario, ui, web)
│   ├── api/                   # FastAPI routes
│   ├── services/              # llm, analytics, recurring detection, alerts, email, knowledge_base...
│   ├── db/                    # SQLAlchemy models + engine
│   ├── config.py              # Pydantic Settings (env vars)
│   └── main.py                # App entry point
├── alembic/                   # DB migrations (tự chạy mỗi lần backend khởi động)
├── frontend/                  # Next.js app (có Dockerfile riêng)
├── knowledge_base/            # Tài liệu nguồn cho RAG
├── data/chroma/               # Index RAG dựng sẵn
├── scripts/                   # seed_db.py, ingest_knowledge.py
├── docs/                      # Pitch deck, product brief, kiến trúc, BA spec, eval report
├── Dockerfile                 # Backend image
├── docker-compose.yml         # Chạy local: postgres + backend + frontend
└── render.yaml                # Render Blueprint
```

## API Endpoints (chọn lọc — đầy đủ tại `src/api/`, mọi route dưới `/api/v1` trừ `/health`)

| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/health` | Health check — DB + LLM key thật, không hardcode |
| POST | `/auth/register`, `/auth/login`, `/auth/logout` | Đăng ký/đăng nhập/đăng xuất thật (bcrypt + JWT cookie) |
| POST | `/chat` 🔒 | Gửi tin nhắn cho agent — 1 luồng hội thoại/user, LLM thật |
| GET | `/chat/history` 🔒 | Lịch sử hội thoại |
| PATCH | `/chat/history/{id}/feedback` 🔒 | Thumbs up/down một câu trả lời |
| GET/POST | `/transactions`, `/budgets`, `/goals` 🔒 | CRUD dữ liệu tài chính |
| GET/PATCH | `/proposals/{id}`, `/approve`, `/reject` 🔒 | Duyệt/từ chối đề xuất HITL |
| GET/PATCH | `/recurring-transactions` 🔒 | Xem/xác nhận/bỏ qua giao dịch định kỳ đã phát hiện |
| POST | `/transactions/import-csv/preview`, `/confirm` 🔒 | Import sao kê 2 bước (xem trước → xác nhận) |
| POST | `/transactions/ocr/preview`, `/confirm` 🔒 | OCR hóa đơn 2 bước |
| GET | `/admin/stats`, `/admin/tool-stats` 🔒admin | Cost, latency percentile, error rate, độ tin cậy theo tool |
| GET | `/admin/agent-logs`, `/admin/audit-logs` 🔒admin | Log agent + audit trail, có correlation ID |
| GET | `/admin/ops-status` 🔒admin | Trạng thái cảnh báo real-time (DB, API key, error rate, latency P95, cost, review backlog) |
| GET | `/admin/ai-oversight` 🔒admin | Độ tin cậy phân loại AI, tỉ lệ HITL được duyệt, hiệu quả RAG theo tool |
| GET/POST | `/admin/review-queue` 🔒`super_admin`/`reviewer` | Giao dịch AI phân loại độ tin cậy thấp chờ người duyệt, PII được che khi hiển thị |
| GET | `/memories`, DELETE `/memories/{id}` 🔒 | Xem/xóa các fact agent đã ghi nhớ về người dùng |

## Team

Team 212 — Tứ Quý (C401)

| Member | Role | Student ID |
|--------|------|-----------|
| Cáp Việt Anh | Trưởng nhóm — Backend, Frontend, Data Engineering, ML | 2A202601270 |
| Phạm Tiến Anh | Backend, Frontend, Business Analysis, UI/UX | 2A202601549 |
| Đỗ Đức Tiến | Machine Learning, Data Analysis, NLP, UI/UX | 2A202601130 |
| *(thành viên thứ 4 — điền khi có)* | | |

## License

MIT
