# Pitch Deck & Demo Materials

## Files

- [`Finmate-Pitch-Deck.pptx`](Finmate-Pitch-Deck.pptx) — Slide thuyết trình Demo Day
- Video demo sản phẩm: https://www.youtube.com/watch?v=AwDKn7oMP7Y

## Pitch Deck Structure (10 slides)

Nội dung bên dưới là tài liệu nguồn để dựng slide — copy/diễn giải lại theo phong cách của bạn, không cần bê nguyên văn.

### 1. Title

**Finmate** — Trợ lý tài chính cá nhân AI
Team 212 — Tứ Quý

### 2. Problem

- Quản lý tài chính cá nhân đòi hỏi nhập liệu thủ công tốn thời gian — chép tay từng giao dịch từ sao kê ngân hàng, hóa đơn giấy.
- Các app sổ thu chi truyền thống chỉ hiển thị số liệu thô, người dùng phải tự phân tích, tự nhớ ngân sách, tự nhận ra xu hướng chi tiêu bất thường.
- Không có ai "nhắc" đúng lúc, đúng ngữ cảnh — chỉ biết mình vượt ngân sách sau khi đã tiêu hết tiền.

### 3. Solution

Finmate là trợ lý tài chính cá nhân dùng AI agent (LangGraph), trò chuyện tự nhiên bằng tiếng Việt, với các nguyên tắc thiết kế cốt lõi:

- **Số liệu tính bằng code, không phải LLM đoán** — mọi tổng thu/chi, tình trạng ngân sách, dự báo đều qua tool Python/SQL thật; LLM chỉ diễn giải, không tự bịa số.
- **HITL (Human-in-the-loop) cho hành động có ảnh hưởng thật** — tạo giao dịch, mục tiêu tiết kiệm luôn tạo đề xuất chờ người dùng duyệt trong khung chat trước khi ghi. Riêng đặt/sửa ngân sách áp dụng ngay (không qua duyệt) vì chỉ là hạn mức theo dõi, không di chuyển tiền — vẫn ghi đầy đủ vào nhật ký audit để xem lại.
- **Đa kênh nhập liệu** — gõ tay, nói bằng giọng nói (AI đọc trả lời lại), OCR hóa đơn tự nhận diện, import CSV/Excel sao kê ngân hàng, đồng bộ ngân hàng thật qua SePay.
- **Trực quan hóa động** — agent tự chọn đúng loại biểu đồ (tròn/cột/đường) theo đúng câu hỏi, không cố định một kiểu.
- **Tuân thủ PDPA** — dữ liệu định danh được mask trước khi vào bất kỳ prompt LLM nào.

### 4. Demo (gợi ý kịch bản live/video)

1. Hỏi AI một câu tổng hợp thật ("tháng này tôi chi bao nhiêu") → agent gọi tool, trả lời kèm số liệu chính xác.
2. Hỏi một câu so sánh/thống kê ("so sánh chi tiêu ăn uống tháng 7 và 8") → agent tự vẽ đúng biểu đồ tương ứng.
3. Nói một giao dịch bằng giọng nói ("cà phê 50 nghìn") → AI tạo đề xuất giao dịch, chờ xác nhận, đọc câu trả lời lại bằng giọng nói.
4. Chụp/tải một ảnh hóa đơn → OCR tự trích xuất, hiển thị để xác nhận trước khi lưu (và tự chặn nếu ảnh không phải hóa đơn).
5. Import một file CSV sao kê ngân hàng → xem trước, AI tự gợi ý danh mục, xác nhận nhập hàng loạt.
6. (Tuỳ chọn) Vào trang Admin — Giám sát Hệ thống & Người dùng, cho thấy góc nhìn quản trị: tăng trưởng người dùng, mức dùng tính năng, audit log AI.

### 5. Architecture

```
Người dùng (web/mobile browser)
        │  (chỉ 1 origin duy nhất — cookie an toàn trên mọi trình duyệt)
        ▼
Next.js frontend (Render) ───── proxy /api/* ────▶ FastAPI backend (Render)
                                                          │
                          ┌───────────────────────────────┼───────────────────────────┐
                          ▼                                ▼                           ▼
                 LangGraph Agent                    PostgreSQL (Neon)         Tích hợp ngoài:
              (tool-calling, HITL)                                             SePay (đồng bộ NH)
                          │                                                    Resend (email/OTP)
                          ▼                                                    OpenAI/Gemini (chat, OCR)
                 Tool Python/SQL thật
              (không LLM tự tính số)
```

Điểm kỹ thuật đáng chú ý: frontend và backend là 2 service Render riêng biệt, nhưng API được **proxy qua cùng một domain** thay vì gọi thẳng cross-origin — giải quyết đúng lớp lỗi "đăng nhập được trên máy tính nhưng không vào được trên điện thoại" do trình duyệt mobile chặn cookie bên thứ 3.

### 6. Tech Stack

| Lớp | Công nghệ |
|---|---|
| Frontend | Next.js (App Router), TypeScript, Tailwind, Recharts |
| Backend | FastAPI, SQLAlchemy (async), Pydantic |
| AI Agent | LangGraph (ReAct tool-calling), OpenAI (chat + web search), Gemini Vision (OCR) |
| Database | PostgreSQL (production), SQLite (dev) |
| Tích hợp thật | SePay (webhook đồng bộ ngân hàng), Resend (email/OTP), Google OAuth |
| Hạ tầng | Render (2 web service, Blueprint `render.yaml`) + Neon Postgres, Docker, Alembic (migration) |
| Chất lượng | ~400 test (pytest), ruff lint, TypeScript strict |

### 7. Traction (tiến độ kỹ thuật)

Dự án ở giai đoạn academic demo, chưa có người dùng thật ngoài team — phần này nên trình bày là **mức độ hoàn thiện kỹ thuật**, không phải traction thị trường:

- Đã triển khai và chạy thật, HTTPS hợp lệ (ban đầu trên Railway với domain riêng `finmate.io.vn`, hiện deploy trên Render + Neon).
- ~400 unit/integration test pass, CI lint sạch.
- Toàn bộ luồng chính hoạt động end-to-end với dữ liệu thật: đăng ký (OTP email thật), đăng nhập, giao dịch, ngân sách, mục tiêu, báo cáo, chat AI, OCR, import CSV, đồng bộ SePay, admin oversight.
- Nhiều vòng phát hiện & vá lỗi bảo mật thật trong quá trình phát triển (rò rỉ PII qua tính năng liên kết ngân hàng, thiếu guardrail phạm vi hội thoại AI...) — cho thấy quy trình review nghiêm túc, không chỉ ship tính năng.

*(Điền thêm số liệu thật nếu có: số lượt test nội bộ, số người dùng thử, phản hồi ban đầu...)*

### 8. Market

- Thị trường quản lý tài chính cá nhân tại Việt Nam đang tăng cùng xu hướng chuyển đổi số ngân hàng — nhiều app đã có (Money Lover, MISA Money Keeper...) nhưng phần lớn dừng ở mức "sổ ghi chép có báo cáo", chưa có trợ lý AI hội thoại tính bằng dữ liệu thật + HITL.
- *(Cần bổ sung số liệu thị trường cụ thể — quy mô người dùng smartphone, tỉ lệ dùng app tài chính... nếu muốn dẫn số liệu, nên tự tra nguồn uy tín (Statista, báo cáo ngân hàng nhà nước...) thay vì dùng số ước lượng chưa kiểm chứng.)*

### 9. Team

Team 212 — Tứ Quý (C401)

| Thành viên | MSSV | Mảng phụ trách |
|---|---|---|
| **Cáp Việt Anh** (Trưởng nhóm) | 2A202601270 | Backend, Frontend, Data Engineering, Machine Learning, Mobile, Computer Vision |
| **Phạm Tiến Anh** | 2A202601549 | Backend, Frontend, Business Analysis, UI/UX Design |
| **Đỗ Đức Tiến** | 2A202601130 | Machine Learning, Data Analysis, NLP, UI/UX Design |

### 10. Ask

- Góp ý từ giảng viên/ban giám khảo về hướng phát triển tiếp theo, đặc biệt phần chưa hoàn thiện (hệ thống thanh toán thật, mở rộng ML có nhãn thật thay vì công thức tự sinh).
- *(Điều chỉnh theo đúng nhu cầu thật của team — hỗ trợ kỹ thuật, kết nối, hay góp ý sản phẩm.)*

## Video Demo Checklist

- [ ] Giới thiệu problem (< 30 giây)
- [ ] Demo live feature chính (2-3 phút) — ưu tiên: chat AI + biểu đồ động, HITL duyệt đề xuất, OCR hóa đơn
- [ ] Hiển thị kết quả AI (1 phút) — số liệu thật, không phải giả lập
- [ ] Tóm tắt impact (< 30 giây)
