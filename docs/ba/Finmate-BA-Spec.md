# Tài liệu Business Analysis – Dự án Finmate (AI Agent hỗ trợ quản lý tài chính cá nhân)

| Thông tin | Nội dung |
|---|---|
| Phiên bản | 2.1 (Bản hoàn thiện) |
| Ngày cập nhật | 2026-09-04 |
| Người soạn | BA |
| Trạng thái | **Bản chính thức, phản ánh đúng sản phẩm đã hoàn thiện.** Toàn bộ nội dung đã đối chiếu trực tiếp với mã nguồn hiện tại. Các hạn chế kỹ thuật đã biết được gắn nhãn "**Tồn đọng kỹ thuật**" (Phần 8, không chặn release). Mục 22 của từng FR ở Phần 4 vẫn còn một số `[CẦN XÁC NHẬN]` là quyết định thiết kế nhỏ (vd. độ phức tạp mật khẩu, soft-delete, ngưỡng cảnh báo có nên cho tự chỉnh); quan trọng nhất — vì ảnh hưởng trực tiếp tới việc đối chiếu với đề bài gốc — là phạm vi HITL, nêu ở mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau Phần 2. |

> Quy ước mã tài liệu: `BR-xx` = Business Requirement, `FR-xx` = Functional Requirement (chức năng), `US-xx` = User Story, `AC-xx-yy` = Acceptance Criteria, `BRULE-xx` = Business Rule.

> **Về sơ đồ trong tài liệu**: các sơ đồ dùng cú pháp Mermaid, render tự động trên GitHub và VS Code (có extension Markdown Preview Mermaid). Khi dán nội dung này sang Word/Google Docs, các khối sơ đồ sẽ hiện dưới dạng văn bản thô (code) chứ không phải hình vẽ — nếu cần hình để dán vào Word, hãy mở file này trên GitHub/VS Code, chụp ảnh phần sơ đồ đã render rồi dán ảnh vào.

---

## MỤC LỤC

- **Phần 1 – Tổng quan dự án** ✅
  - 1.1 Tên và mục tiêu dự án
  - 1.2 Vấn đề cần giải quyết
  - 1.3 Đối tượng người dùng
  - 1.4 Phạm vi sản phẩm
  - 1.5 Chức năng thuộc MVP
  - 1.6 Chức năng chưa thuộc phạm vi MVP
  - 1.7 Thuật ngữ và định nghĩa
- **Phần 2 – Actor và quyền hạn** ✅
- **Phần 3 – Danh sách chức năng** ✅
- **Phần 4 – Đặc tả chi tiết từng chức năng (FR-01 → FR-14)** ✅ đủ cả 14 chức năng
- **Phần 5 – Đặc tả dữ liệu (Data Dictionary)** ✅
- **Phần 6 – Quy tắc nghiệp vụ quan trọng (BRULE-01 → BRULE-14, đầy đủ)** ✅
- **Phần 7 – Ma trận truy vết yêu cầu** ✅
- **Phần 8 – Definition of Done** ✅
- **Lưu ý quan trọng: Phạm vi HITL cho hành động AI thay đổi dữ liệu tài chính** — nằm ngay sau Phần 2
- **Phần 9 – Tính năng ngoài phạm vi 14 chức năng cốt lõi** ✅ — kết nối ngân hàng (SePay/BankHub), tài khoản tiền mặt, đa phiên hội thoại, AI ghi nhớ dài hạn, voice mode, gói dịch vụ, admin RBAC, khoá tài khoản sau đăng nhập sai nhiều lần

### Bảng mã hoá tạm thời cho Business Rules (dùng để tham chiếu trong Phần 4, sẽ viết đầy đủ ở Phần 6)

| Mã | Nội dung rút gọn |
|---|---|
| BRULE-01 | Giao dịch phải thuộc đúng người dùng |
| BRULE-02 | Người dùng không được xem/sửa dữ liệu của người dùng khác |
| BRULE-03 | Số tiền phải lớn hơn 0 |
| BRULE-04 | Đơn vị tiền mặc định là VND |
| BRULE-05 | AI chỉ được đề xuất, không được tự ý thay đổi dữ liệu |
| BRULE-06 | Hành động tạo/sửa/xoá do AI đề xuất phải qua bước xác nhận |
| BRULE-07 | AI phải hiển thị rõ dữ liệu sẽ thay đổi trước khi xác nhận |
| BRULE-08 | Dữ liệu chỉ thay đổi sau khi người dùng bấm "Xác nhận" |
| BRULE-09 | Nếu người dùng hủy, hệ thống không thay đổi dữ liệu |
| BRULE-10 | Mọi phép tính tài chính phải do backend/Python thực hiện |
| BRULE-11 | Hệ thống phải lưu audit log cho hành động quan trọng |
| BRULE-12 | Import CSV phải báo rõ dòng thành công/dòng lỗi |
| BRULE-13 | Kết quả phân loại ML phải có category + confidence score |
| BRULE-14 | Khi confidence thấp hơn ngưỡng cấu hình, hệ thống yêu cầu người dùng kiểm tra lại |

---

## Phần 1 – Tổng quan dự án

### 1.1 Tên và mục tiêu dự án

**Finmate – AI Agent hỗ trợ quản lý tài chính cá nhân.** Mục tiêu: xây dựng một web app quản lý thu/chi cá nhân có AI Agent trò chuyện tích hợp, giúp người dùng tự động phân loại giao dịch, theo dõi ngân sách, nhận cảnh báo chi tiêu, và được tư vấn tiết kiệm bằng ngôn ngữ tự nhiên — với 2 ràng buộc xuyên suốt: (1) mọi số liệu tài chính hiển thị phải do backend tính (SQL/code), AI không được tự bịa số; (2) mọi hành động do AI đề xuất làm thay đổi dữ liệu phải được chính người dùng xác nhận trước khi áp dụng (HITL).

### 1.2 Vấn đề cần giải quyết

Người dùng trẻ (sinh viên, người mới đi làm) thường có nhiều giao dịch nhỏ lẻ mỗi tháng nhưng thiếu công cụ theo dõi có hệ thống: không biết tiền chi vào đâu nhiều nhất, không có thói quen đặt ngân sách, không nhận ra mình sắp/đã vượt hạn mức cho tới khi hết tiền. Vì thiếu kiến thức tài chính/kế toán, họ khó tự phân tích số liệu chi tiêu hay tự đặt kế hoạch tiết kiệm hợp lý. Các app ví điện tử/ngân hàng phổ biến hiện chỉ liệt kê lịch sử giao dịch, không chủ động phân tích hay trò chuyện tư vấn.

### 1.3 Đối tượng người dùng

- **Chính**: sinh viên và người đi làm trẻ (khoảng 20–30 tuổi), có nhu cầu quản lý thu nhập/chi tiêu/ngân sách, không có nhiều kiến thức tài chính/kế toán — cần giao diện đơn giản và một trợ lý AI giải thích số liệu bằng ngôn ngữ tự nhiên thay vì bảng biểu/thuật ngữ kế toán phức tạp.
- **Phụ**: Admin — quản trị viên vận hành hệ thống (quản lý tài khoản người dùng, danh mục dùng chung, theo dõi tình trạng hoạt động của AI Agent).

### 1.4 Phạm vi sản phẩm

- Web app (chưa có ứng dụng di động riêng — vẫn ngoài phạm vi ở bản hoàn thiện).
- Backend FastAPI, database SQLAlchemy async (SQLite khi phát triển, PostgreSQL khi triển khai).
- AI Agent dùng LangGraph (ReAct agent) + LLM (hiện chạy Gemini; có cấu hình sẵn để chuyển sang OpenAI), có tra cứu kiến thức tài chính nội bộ qua RAG (Chroma) và tra cứu web khi cần thông tin cập nhật. Lịch sử chat được tổ chức theo nhiều phiên hội thoại riêng biệt cho mỗi người dùng (`ChatSession`, giống mô hình ChatGPT) — xem Phần 5 và Phần 9 mục "Đa phiên hội thoại".
- Có kết nối tài khoản ngân hàng thật qua SePay/BankHub (không phải mock) để đồng bộ giao dịch tự động, **chỉ một chiều, chỉ đọc** — không có khả năng rút/chuyển tiền ra khỏi tài khoản ngân hàng đã liên kết. Xem Phần 9 mục "Kết nối tài khoản ngân hàng (SePay/BankHub)".
- **Ngoài phạm vi**: thanh toán thật (không có API rút/chuyển tiền ra ngoài hệ thống), tư vấn đầu tư cá nhân hoá (hệ thống chủ động từ chối tư vấn đầu tư — xem system prompt của agent ở FR-13). Gói dịch vụ trả phí (`SubscriptionTier`) đã có khung dữ liệu và luồng duyệt thủ công nhưng **chưa có cổng thanh toán thật** — xem Phần 9 mục "Gói dịch vụ".

### 1.5 Chức năng thuộc MVP

14 chức năng (FR-01 → FR-14) liệt kê ở Phần 3, được tách chi tiết từ 11 chức năng chính do Product Owner cung cấp ban đầu (xem ghi chú tách nhóm ở đầu Phần 3). Đây là toàn bộ phạm vi MVP chính thức của sản phẩm.

### 1.6 Chức năng chưa thuộc phạm vi MVP

**Đã có sẵn trong code, ngoài 14 FR chính thức** (danh sách đầy đủ + trích dẫn file:line tại mục "Chức năng phát hiện thêm trong mã nguồn" và Phần 9): quên/đặt lại mật khẩu qua OTP, đổi mật khẩu, cập nhật hồ sơ cá nhân, quét hoá đơn bằng OCR, admin khoá/mở khoá tài khoản, admin seed/reset dữ liệu demo, xem nhật ký hoạt động AI Agent, phát hiện giao dịch định kỳ, cảnh báo vận hành cho admin, theo dõi chi phí/độ tin cậy LLM, kết nối ngân hàng thật (SePay/BankHub, chỉ đọc), tài khoản tiền mặt riêng (`CashAccount`), đa phiên hội thoại (`ChatSession`), AI ghi nhớ dài hạn (`UserMemory`), voice mode (TTS), gói dịch vụ (`SubscriptionTier`), phân quyền admin theo vai trò (RBAC), khoá tài khoản sau nhiều lần đăng nhập sai. Lưu ý: CRUD danh mục là chức năng của **User** (danh mục cá nhân, `POST/DELETE /categories`), không phải đặc quyền admin — xem Phần 9.

**Hoàn toàn ngoài phạm vi** (không có trong code, không được yêu cầu): thanh toán thật (rút/chuyển tiền ra khỏi hệ thống), tư vấn/khuyến nghị đầu tư cá nhân hoá, ứng dụng di động riêng.

### 1.7 Thuật ngữ và định nghĩa

| Thuật ngữ | Định nghĩa |
|---|---|
| HITL (Human-In-The-Loop) | Nguyên tắc bắt buộc: AI Agent chỉ được **đề xuất** thay đổi dữ liệu, không bao giờ tự ghi. Dữ liệu chỉ thay đổi sau khi người dùng bấm "Xác nhận" trên đúng đề xuất đó. |
| AI Agent | Tiến trình LangGraph (ReAct agent) chạy nhân danh 1 người dùng trong phiên chat của họ, có thể gọi các "tool" để đọc dữ liệu thật hoặc tạo đề xuất (proposal). |
| Đề xuất (Proposal) | Một bản ghi trong bảng `audit_logs` với `source=ai_agent`, `approval=pending`, kèm `action_payload` (JSON) mô tả thay đổi dự kiến — chờ người dùng duyệt hoặc từ chối. |
| Danh mục (Category) | Nhãn phân loại giao dịch (ví dụ "Ăn uống", "Di chuyển"). Có 2 loại: danh mục dùng chung (mặc định, toàn hệ thống) và danh mục cá nhân do chính user tạo (qua form hoặc qua AI Agent đề xuất, có HITL). |
| Ngân sách theo danh mục (Budget) | Hạn mức chi tiêu người dùng tự đặt cho 1 danh mục trong 1 tháng (`period`, định dạng "YYYY-MM"). |
| Ngân sách tổng (Overall Budget) | Hạn mức tổng chi tiêu cả tháng, không theo danh mục cụ thể — độc lập với Budget theo danh mục. |
| Mục tiêu tiết kiệm (Goal) | Một khoản tiền người dùng muốn tích luỹ tới, có tên/số tiền mục tiêu/số đã tiết kiệm/hạn (tuỳ chọn). |
| Ví điện tử (Wallet, mock) | Khái niệm giao diện, không phải bảng dữ liệu riêng — "số dư ví" tính live bằng tổng các giao dịch thu/chi của người dùng. Không kết nối ngân hàng/ví thật. |
| Audit Log | Bảng ghi lại mọi hành động thay đổi dữ liệu quan trọng; đồng thời đóng vai trò bảng lưu các "đề xuất" AI đang/đã chờ duyệt (xem Phần 5). |
| Confidence score | Độ tin cậy (0–1) mà mô hình gán khi dự đoán danh mục cho một giao dịch (FR-08) — hiện do LLM (Gemini) trả về, không phải mô hình ML truyền thống. |
| OTP (One-Time Password) | Mã 6 số dùng một lần, gửi qua email, dùng để xác minh khi đăng ký hoặc đặt lại mật khẩu. |
| JWT / cookie phiên đăng nhập | Token xác thực (JWT) được lưu trong cookie `httpOnly` sau khi đăng nhập — trình duyệt tự gửi kèm mỗi request, không lưu ở `localStorage`. |
| PDPA | Luật/khung pháp lý bảo vệ dữ liệu cá nhân — đề bài gốc yêu cầu tuân thủ khi xử lý dữ liệu tài chính cá nhân. |
| RAG (Retrieval-Augmented Generation) | Kỹ thuật tra cứu tài liệu nội bộ (kiến thức tài chính, lưu trong Chroma) trước khi AI trả lời, để câu trả lời có trích dẫn nguồn thay vì tự bịa. |

---

## Phần 2 – Danh sách Actor và quyền hạn

| Actor | Mô tả | Được phép làm gì | Bị giới hạn / không được làm gì |
|---|---|---|---|
| **Guest** | Người dùng chưa đăng nhập | Đăng ký (FR-01), đăng nhập Email/Google (FR-02/FR-03), yêu cầu đặt lại mật khẩu | Không truy cập bất kỳ dữ liệu tài chính hay endpoint nào yêu cầu `get_current_user` (trả `401`) |
| **User** | Tài khoản đã đăng nhập, `role=user` | CRUD giao dịch/ngân sách/mục tiêu **của chính mình** (FR-04→FR-11); chat với AI, xem/xoá lịch sử chat của chính mình (FR-12/FR-13); duyệt/từ chối đề xuất AI **của chính mình** (FR-14); xem/đánh dấu đã đọc thông báo của chính mình | Không xem/sửa/xoá dữ liệu của user khác (chặn ở tầng service qua so khớp `user_id`, trả `404` thay vì `403` để không lộ dữ liệu có tồn tại hay không — xem `_get_owned_transaction`, `_get_owned_budget`, `_get_owned_goal`); không tạo/sửa/xoá danh mục dùng chung; không vào được route `/admin/*` (`require_admin` chặn, trả `403`) |
| **Admin** | Tài khoản đã đăng nhập, `role=admin`, có phân quyền chi tiết hơn theo `admin_role` (`super_admin`/`reviewer`/`read_only`) — xem Phần 9 | Mọi quyền của User (trên dữ liệu cá nhân của chính admin đó) **+** quản lý tài khoản người dùng (khoá/mở khoá, chỉ `super_admin`), xem thống kê vận hành + agent logs + audit logs toàn hệ thống, seed/reset dữ liệu demo | Admin **không** được duyệt/từ chối đề xuất AI thay user khác — `_check_owner` (`proposals.py:33-39`) chặn `403` cho bất kỳ ai không phải chủ đề xuất, kể cả admin. CRUD danh mục **không phải** đặc quyền admin — đó là chức năng của User (danh mục cá nhân). Toàn bộ route `/admin/*` được bảo vệ bởi `dependencies=[Depends(require_admin)]` ở cấp router, cộng thêm `require_admin_roles(...)` theo từng endpoint để giới hạn theo `admin_role` |
| **AI Agent** | Không phải một tài khoản — một tiến trình LangGraph chạy **nhân danh 1 user cụ thể** trong đúng phiên chat của họ (`get_agent(user_id)`) | Đọc dữ liệu tài chính thật của user đó qua các "tool" chỉ-đọc (`get_transactions`, `get_spending_summary`, `forecast_spending`...); **tạo đề xuất** (proposal) chờ duyệt qua các tool `propose_*` (bao gồm `propose_create_transaction`, `propose_create_goal`, `propose_create_category`) | Không bao giờ tự ghi `Transaction` (giao dịch, ảnh hưởng số dư ví thật) — luôn qua `propose_create_transaction` → `POST /proposals/{id}/approve` (chỉ chủ đề xuất được gọi, admin không được duyệt thay). Có 2 ngoại lệ: tool `contribute_to_goal` và `create_or_update_budget` ghi ngay `Goal.saved_amount`/`Budget.limit_amount`, không qua bước duyệt — xem mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau bảng này |
| **Hệ thống backend** (tiến trình nền, không gắn 1 request cụ thể) | Scheduler kiểm tra spending pattern theo lịch (mặc định mỗi 60 phút — `spending_pattern_check_interval_minutes`), scheduler cảnh báo vận hành cho admin (mặc định mỗi 15 phút — `alert_check_interval_minutes`), và logic tính lại % ngân sách/tạo Notification ngay sau mỗi lần ghi giao dịch | Có quyền truy cập toàn bộ DB (không bị giới hạn theo `user_id` như User) nhưng bị giới hạn bởi chính logic nghiệp vụ đã viết sẵn: chỉ tạo `Notification`, không tự sửa dữ liệu tài chính (`Transaction`/`Budget`/`Goal`) của bất kỳ user nào | Không có khái niệm "đăng nhập" — chạy độc lập trong tiến trình backend (`src/main.py`), không phải một actor con người |

---

## Lưu ý quan trọng: Phạm vi HITL cho hành động AI thay đổi dữ liệu tài chính

Ràng buộc lõi của đề bài gốc: *"HITL BẮT BUỘC trước khi agent thực hiện bất kỳ hành động thay đổi tiền (đặt lệnh tiết kiệm tự động, chuyển tiền)"*. Đây là điểm BA khuyến nghị Product Owner đọc kỹ nhất trong toàn tài liệu.

**Hiện trạng đã xác nhận qua code:**
- Mọi tool AI tạo **`Transaction`** thật (`propose_create_transaction`, `src/agents/tools/action_tools.py:313-431`) đều đi qua đúng luồng `AuditLog(approval=pending)` → `POST /proposals/{id}/approve` như FR-14 mô tả — không có tool nào của AI Agent tạo `Transaction` (ảnh hưởng số dư ví) mà bỏ qua HITL. Không tồn tại tool "chuyển tiền" (đến người khác hay đến mục tiêu) nào trong code hiện tại.
- Ngược lại, 2 tool `contribute_to_goal` và `create_or_update_budget` (`action_tools.py:41-178, 263-310`) **ghi ngay lập tức** `Goal.saved_amount`/`Budget.limit_amount`, không tạo `AuditLog(approval=pending)`, không cần người dùng xác nhận trước. Docstring của `contribute_to_goal` nêu rõ lý do: *"Ghi nhận NGAY... không qua HITL"* — không tạo `Transaction` nào, nên số dư ví (`SUM(Transaction.amount)`) không đổi, chỉ 2 con số "kế hoạch" thay đổi.

**Đánh giá của BA:**
- **Về tiền thật (ảnh hưởng số dư ví)**: nguyên tắc HITL được tuân thủ đầy đủ — mọi `Transaction` do AI khởi tạo đều qua duyệt.
- **Về "đặt lệnh tiết kiệm tự động"**: đề bài gốc liệt kê hành động này ngang hàng với "chuyển tiền", cùng bắt buộc phải HITL. `contribute_to_goal` đúng là kiểu hành động này (AI tự quyết định đưa bao nhiêu tiền vào mục tiêu tiết kiệm) nhưng lại không qua duyệt — lý do trong code là "không phải tiền di chuyển thật, chỉ là con số theo dõi", một cách diễn giải hẹp của "tiết kiệm" có thể không khớp với ý định gốc của đề bài.

**[CẦN XÁC NHẬN — quyết định sản phẩm duy nhất còn mở trong toàn tài liệu]**: Product Owner cần xác nhận rõ (a) chấp nhận cách diễn giải hiện tại (chỉ `Transaction` thật mới cần HITL, `Goal`/`Budget` là "kế hoạch" nên AI được tự ghi ngay), hay (b) đưa `contribute_to_goal`/`create_or_update_budget` về lại mô hình `propose_*` để bám sát nghĩa đen "đặt lệnh tiết kiệm tự động phải HITL". Quyết định này ảnh hưởng trực tiếp tới việc đối chiếu sản phẩm với đề bài gốc.

---

## Chức năng ngoài 14 chức năng cốt lõi đã có trong mã nguồn

Các mục dưới đây đã được code nhưng nằm ngoài 11 chức năng chính PO liệt kê ban đầu (được tách thành 14 FR ở Phần 3) — liệt kê ở đây để PO quyết định có đưa vào phạm vi tài liệu chính thức hay giữ ngoài phạm vi MVP:
- Quên mật khẩu / đặt lại mật khẩu qua OTP email (`auth.py:230,322`)
- Đổi mật khẩu, cập nhật hồ sơ cá nhân (`auth.py:362,378`)
- Quét hoá đơn bằng OCR để tạo giao dịch (`src/api/ocr.py`)
- Admin khoá/mở khoá tài khoản người dùng (`admin.py:39`)
- Admin seed/reset dữ liệu demo (`admin.py:199,204`)
- Xem nhật ký hoạt động của agent AI dành cho admin (bảng `agent_logs`, `src/db/models.py:231`)
- Phát hiện giao dịch định kỳ (`services/recurring.py`, `api/recurring.py`, bảng `recurring_transactions`): hệ thống tự nhận diện giao dịch lặp lại (nhóm theo mô tả đã chuẩn hoá + số tiền dao động ±15% + khoảng cách ngày khớp chu kỳ tháng/quý/năm), rồi đề xuất người dùng "Xác nhận"/"Bỏ qua". Không phải lịch tự động trừ tiền — xác nhận chỉ ghi nhận "đây là khoản định kỳ", không tạo giao dịch mới nào.
- Cảnh báo vận hành cho admin qua email khi DB/LLM lỗi hoặc tỷ lệ lỗi agent cao (`services/alerts.py`) — khác với thông báo ngân sách/thói quen chi tiêu cho người dùng ở FR-11.
- Theo dõi chi phí token LLM và độ tin cậy từng tool cho admin (`services/cost.py`, `services/tool_tracking.py`, endpoint `GET /admin/tool-stats`)
- Kết nối tài khoản ngân hàng thật qua SePay/BankHub, chỉ đọc (`api/bank_accounts.py`, `api/sepay.py`, `api/bankhub.py`) — xem Phần 9
- Tài khoản tiền mặt riêng, `CashAccount` (`src/db/models.py:296-318`) — xem Phần 9
- Đa phiên hội thoại AI, `ChatSession` (`src/db/models.py:501-515`) — xem Phần 5 và Phần 9
- AI ghi nhớ dài hạn ngoài tài chính, `UserMemory` + tool `remember_preference` (`api/memory.py`) — xem Phần 9
- Voice mode — chuyển văn bản AI thành giọng nói (TTS một chiều, chưa có speech-to-text) (`api/tts.py`) — xem Phần 9
- Gói dịch vụ Free/Plus/Pro, yêu cầu nâng cấp do admin duyệt tay, chưa có cổng thanh toán thật (`SubscriptionTier`, `SubscriptionUpgradeRequest`) — xem Phần 9
- Phân quyền admin theo vai trò `super_admin`/`reviewer`/`read_only` (RBAC), lớp trên `role=admin` cũ (`src/services/auth.py:70-90`) — xem Phần 9
- Khoá tài khoản tạm thời sau nhiều lần đăng nhập sai liên tiếp (`src/api/auth.py:149-163`, cấu hình `login_lockout_threshold`)

---

## Phần 3 – Danh sách chức năng

> Ghi chú về phạm vi: 11 chức năng chính do Product Owner cung cấp được tách thành **14 chức năng (FR)** để mỗi chức năng có một đặc tả độc lập, dễ giao việc: mục "Đăng ký, đăng nhập Email/Google" tách thành FR-01/02/03; mục "Thêm/sửa/xoá giao dịch" tách thành FR-04/05/06; mục "Xác nhận trước khi AI thay đổi dữ liệu" được tách thành FR-14 vì đây là một màn hình/luồng riêng biệt (duyệt đề xuất). Không có chức năng nào bị thêm ngoài 11 mục đã nêu.

| Mã | Tên chức năng | Actor | Mô tả | Mức độ ưu tiên | Phụ thuộc | Trạng thái |
|---|---|---|---|---|---|---|
| FR-01 | Đăng ký tài khoản bằng Email | Guest | Người dùng tạo tài khoản mới bằng họ tên, email, mật khẩu; hệ thống kiểm tra email chưa tồn tại, mã hoá (hash) mật khẩu và tạo user với vai trò mặc định "user". | Bắt buộc (Must) | Không | **Hoàn thiện** — 2 luồng song song vẫn cùng tồn tại ở bản release (trực tiếp và qua OTP email); đây là lựa chọn thiết kế cuối cùng, không phải khoảng trống chờ quyết định |
| FR-02 | Đăng nhập bằng Email | Guest | Người dùng nhập email/mật khẩu; hệ thống xác thực và cấp phiên đăng nhập (cookie JWT httpOnly) để dùng các chức năng còn lại. | Bắt buộc (Must) | FR-01 | **Đã triển khai** |
| FR-03 | Đăng nhập/Đăng ký qua Google | Guest | Người dùng chọn "Đăng nhập bằng Google"; hệ thống xác thực qua OAuth Google (xác minh ID token thật), tự tạo tài khoản nếu email chưa tồn tại hoặc đăng nhập nếu đã có, rồi cấp phiên đăng nhập. | Bắt buộc (Must) | Không | **Đã triển khai đầy đủ** |
| FR-04 | Thêm giao dịch thu/chi thủ công | User | Người dùng nhập loại (thu/chi), số tiền, danh mục, ngày, mô tả/ghi chú; hệ thống kiểm tra hợp lệ và lưu giao dịch gắn đúng user_id. | Bắt buộc (Must) | FR-02/FR-03 | **Đã triển khai** — đặc tả chi tiết ở Phần 4 đã cập nhật khớp code |
| FR-05 | Sửa giao dịch | User | Người dùng chỉnh sửa một giao dịch do chính mình tạo; hệ thống kiểm tra quyền sở hữu trước khi cập nhật. | Bắt buộc (Must) | FR-04 | **Đã triển khai** |
| FR-06 | Xoá giao dịch | User | Người dùng xoá một giao dịch do chính mình tạo; hệ thống kiểm tra quyền sở hữu trước khi xoá. | Bắt buộc (Must) | FR-04 | **Đã triển khai** (chưa ghi audit log — xem BRULE-11 ở Phần 6) |
| FR-07 | Import giao dịch bằng file CSV | User | Người dùng tải lên file CSV chứa danh sách giao dịch; hệ thống đọc, kiểm tra từng dòng, báo rõ dòng hợp lệ/dòng lỗi trước khi lưu (luồng preview → confirm). | Nên có (Should) | FR-04 | **Đã triển khai** |
| FR-08 | Phân loại giao dịch tự động bằng Machine Learning | Hệ thống backend (AI Service) | Khi có giao dịch mới chưa gán danh mục (nhập tay hoặc import CSV), hệ thống gọi mô hình dự đoán category kèm confidence score; nếu confidence dưới ngưỡng cấu hình, đánh dấu để người dùng kiểm tra lại. | Nên có (Should) | FR-04, FR-07 | **Hoàn thiện, dùng LLM thay ML truyền thống** — dùng Gemini (structured output) thay vì mô hình ML huấn luyện riêng; ngưỡng confidence (`classification_confidence_threshold=0.6`) đã được cấu hình đầy đủ ở bản hoàn thiện, đáp ứng BRULE-14 |
| FR-09 | Dashboard chi tiêu theo tuần/tháng/danh mục | User | Người dùng xem tổng quan thu/chi theo tuần hoặc tháng và theo danh mục dưới dạng biểu đồ; số liệu do backend tổng hợp từ dữ liệu giao dịch thật. | Bắt buộc (Must) | FR-04 | **Đã triển khai** |
| FR-10 | Thiết lập ngân sách theo danh mục | User | Người dùng đặt hạn mức chi tiêu cho từng danh mục theo kỳ (tháng); hệ thống lưu và dùng làm cơ sở tính % đã sử dụng. | Bắt buộc (Must) | FR-04 | **Đã triển khai** |
| FR-11 | Cảnh báo vượt/sắp vượt ngân sách | Hệ thống backend | Sau mỗi giao dịch chi tiêu, hệ thống tính lại % ngân sách đã dùng theo danh mục; nếu đạt/vượt ngưỡng cấu hình, tạo thông báo cho người dùng. | Bắt buộc (Must) | FR-10 | **Đã triển khai** |
| FR-12 | Chat với Finmate AI bằng ngôn ngữ tự nhiên | User, AI Agent | Người dùng đặt câu hỏi tiếng Việt tự nhiên về tài chính của mình; AI Agent trả lời dựa trên số liệu do backend tính, không tự bịa số liệu. | Bắt buộc (Must) | FR-04, FR-09 | **Đã triển khai** |
| FR-13 | AI phân tích chi tiêu & đề xuất tiết kiệm | AI Agent | Trong hội thoại, AI Agent phân tích xu hướng chi tiêu (dựa trên số liệu backend cung cấp), giải thích nguyên nhân tăng/giảm và đề xuất cách tiết kiệm phù hợp. | Bắt buộc (Must) | FR-12 | **Đã triển khai** |
| FR-14 | Xác nhận đề xuất của AI (tạo/sửa/xoá dữ liệu) | User, AI Agent | Khi AI Agent muốn tạo/sửa/xoá dữ liệu, hệ thống chỉ tạo đề xuất chờ duyệt; người dùng xem chi tiết thay đổi và bấm Xác nhận/Huỷ trước khi dữ liệu thật sự thay đổi. | Bắt buộc (Must) | FR-13 | **Đã triển khai, có test tự động** |

### Sơ đồ phụ thuộc giữa các chức năng

Trực quan hoá cột "Phụ thuộc" của bảng trên — mũi tên A → B nghĩa là "B cần A chạy được trước":

```mermaid
flowchart LR
    subgraph XT["Xác thực"]
        FR01["FR-01<br/>Đăng ký Email"]
        FR02["FR-02<br/>Đăng nhập Email"]
        FR03["FR-03<br/>Đăng nhập Google"]
    end
    subgraph GD["Giao dịch"]
        FR04["FR-04<br/>Thêm giao dịch"]
        FR05["FR-05<br/>Sửa giao dịch"]
        FR06["FR-06<br/>Xoá giao dịch"]
        FR07["FR-07<br/>Import CSV"]
        FR08["FR-08<br/>Phân loại ML"]
    end
    subgraph NS["Ngân sách & Dashboard"]
        FR09["FR-09<br/>Dashboard"]
        FR10["FR-10<br/>Thiết lập ngân sách"]
        FR11["FR-11<br/>Cảnh báo ngân sách"]
    end
    subgraph AI["Trợ lý AI"]
        FR12["FR-12<br/>Chat AI"]
        FR13["FR-13<br/>AI phân tích & đề xuất"]
        FR14["FR-14<br/>Xác nhận đề xuất AI (HITL)"]
    end

    FR01 --> FR02
    FR02 --> FR04
    FR03 --> FR04
    FR04 --> FR05
    FR04 --> FR06
    FR04 --> FR07
    FR04 --> FR08
    FR07 --> FR08
    FR04 --> FR09
    FR04 --> FR10
    FR10 --> FR11
    FR04 --> FR12
    FR09 --> FR12
    FR12 --> FR13
    FR13 --> FR14
```

### Sơ đồ trạng thái: luồng HITL (FR-14) khi AI đề xuất thay đổi dữ liệu

Minh hoạ BRULE-05 → BRULE-09 (AI chỉ đề xuất, dữ liệu chỉ đổi sau khi người dùng bấm Xác nhận) — dựa trên hành vi thật của bảng `audit_logs` và `POST /proposals/{id}/approve|reject`:

```mermaid
stateDiagram-v2
    [*] --> ChoDuyet: AI Agent tạo đề xuất<br/>(audit_logs: source=ai_agent,<br/>approval=pending, action_payload=...)
    ChoDuyet --> DaApDung: Người dùng bấm "Xác nhận"<br/>POST /proposals/{id}/approve
    ChoDuyet --> DaHuy: Người dùng bấm "Huỷ"<br/>POST /proposals/{id}/reject
    DaApDung --> [*]: Ghi dữ liệu thật<br/>(Transaction/Budget/Goal)
    DaHuy --> [*]: Không có gì thay đổi
```

**Lưu ý về "Mức độ ưu tiên":** cột này ban đầu là đề xuất của BA dựa trên phân tích phụ thuộc; sau khi đối chiếu mã nguồn, gần như toàn bộ đã ở trạng thái "Đã triển khai" nên ý nghĩa thực dụng của cột này chuyển từ "làm gì trước" sang "cái gì phải ổn định/không được thoái lui khi refactor". FR-03 (Google login) được nâng từ "Nên có" lên "Bắt buộc" vì thực tế đã triển khai đầy đủ và là một trong hai đường đăng nhập chính đang chạy.

### Ghi chú bổ sung ở cấp danh sách chức năng

- "Quên mật khẩu" (`POST /auth/forgot-password/request-otp` + `/reset`) và "Đăng xuất" (`POST /auth/logout`) đã có sẵn trong code nhưng giữ ngoài phạm vi 14 FR chính thức — xem mục "Chức năng ngoài 14 chức năng cốt lõi" ở trên.
- [CẦN XÁC NHẬN] Ngưỡng % cảnh báo ngân sách ở FR-11 hard-code `90%`/`100%` (ngân sách) và `50%`/`100%` (mục tiêu) trong `src/services/notifications.py:33-46` — chấp nhận giữ cứng hay cần cho người dùng tự chỉnh?
- Quyết định về phạm vi HITL cho `contribute_to_goal`/`create_or_update_budget` — xem mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau Phần 2.

---

## Phần 4 – Đặc tả chi tiết chức năng (FR-01 → FR-14)

### FR-04 — Thêm giao dịch thu/chi thủ công

**1. Mã chức năng:** FR-04

**2. Tên chức năng:** Thêm giao dịch thu/chi thủ công

**3. Mục tiêu:** Cho phép người dùng tự ghi nhận nhanh một khoản thu hoặc chi vào hệ thống để dữ liệu tài chính được cập nhật đầy đủ, làm nền tảng dữ liệu cho dashboard (FR-09), ngân sách (FR-10/FR-11) và AI phân tích (FR-12/FR-13).

**4. Actor:** User (đã đăng nhập — vai trò user hoặc admin dùng tài khoản cá nhân của mình).

**5. User Story:**
> **US-04**: Là một người dùng đã đăng nhập, tôi muốn thêm một giao dịch thu/chi thủ công với đầy đủ số tiền, danh mục, ngày và ghi chú, để tôi có thể theo dõi chính xác dòng tiền của mình.

**6. Trigger:** Người dùng bấm nút "Thêm giao dịch" trên trang Giao dịch hoặc Dashboard và điền form.

**7. Tiền điều kiện:**
- Người dùng đã đăng nhập thành công (có phiên đăng nhập hợp lệ).
- Có ít nhất 1 danh mục khả dụng để chọn, lấy từ danh sách danh mục dùng chung do hệ thống/admin quản lý *(đã xác nhận qua mã nguồn: người dùng không tự tạo danh mục riêng — bảng `Category` không gắn `user_id`)*.

**8. Hậu điều kiện:**
- Một bản ghi giao dịch mới được lưu trong bảng `Transaction`, gắn đúng `user_id` của người thực hiện.
- Dashboard, báo cáo và số dư liên quan sẽ phản ánh giao dịch mới ở lần tải tiếp theo.
- Nếu giao dịch chi tiêu thuộc danh mục có thiết lập ngân sách, % ngân sách đã dùng được tính lại (liên kết FR-11).
- ⚠️ **Khác với thiết kế ban đầu**: theo mã nguồn hiện tại, hành động này **chưa** tạo bản ghi Audit Log (`src/api/transactions.py` không insert `AuditLog`). Mục 21 bên dưới ghi rõ đây là việc cần bổ sung, chờ PO xác nhận phạm vi.

**9. Luồng chính:**

| Bước | Hành động của người dùng | Xử lý của hệ thống |
|---|---|---|
| 1 | Bấm nút "Thêm giao dịch" | Hiển thị form: Loại (Thu/Chi), Mô tả, Số tiền, Danh mục, Ngày giao dịch, Phương thức thanh toán (tuỳ chọn), Ghi chú (tuỳ chọn) |
| 2 | Chọn loại giao dịch (Thu/Chi) | Frontend lọc danh sách danh mục hiển thị đúng theo loại đã chọn (gọi `GET /categories?type=...`) |
| 3 | Nhập mô tả giao dịch (ví dụ "Ăn trưa") | Frontend bắt buộc nhập, tối đa 500 ký tự |
| 4 | Nhập số tiền | Frontend chỉ cho nhập số, chặn ký tự chữ, cảnh báo ngay nếu = 0 |
| 5 | Chọn danh mục (tuỳ chọn — xem ghi chú validation ở mục 13) | Frontend hiển thị danh mục khả dụng theo loại đã chọn ở bước 2 |
| 6 | Chọn ngày giao dịch (mặc định hôm nay) | Frontend cho chọn ngày trong quá khứ hoặc hôm nay |
| 7 | (Tuỳ chọn) nhập phương thức thanh toán, ghi chú | Frontend giới hạn ghi chú theo độ dài hợp lý |
| 8 | Bấm "Lưu" | Frontend gửi `POST /transactions` (phiên đăng nhập gửi tự động qua cookie), chuyển nút Lưu sang trạng thái loading |
| 9 | — | Backend xác thực phiên đăng nhập, lấy `user_id` từ session (không nhận từ client), kiểm tra dữ liệu theo mục 13 |
| 10 | — | Backend lưu giao dịch mới, tính lại % ngân sách liên quan nếu có (gọi `evaluate_budget_notification`) |
| 11 | — | *(Chưa triển khai — xem mục 21)* Ghi 1 bản ghi Audit Log |
| 12 | — | Backend trả về HTTP 201 kèm dữ liệu giao dịch vừa tạo |
| 13 | Nhận phản hồi | Frontend đóng form, hiển thị thông báo thành công, thêm giao dịch mới vào đầu danh sách mà không cần tải lại trang |

**Sơ đồ tuần tự (sequence diagram) cho luồng chính:**

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant FE as Frontend
    participant BE as Backend (FastAPI)
    participant DB as Database

    U->>FE: Bấm "Thêm giao dịch", điền form
    FE->>FE: Validate cơ bản (bắt buộc, định dạng số)
    U->>FE: Bấm "Lưu"
    FE->>BE: POST /transactions<br/>(cookie phiên đăng nhập gửi tự động)
    BE->>BE: Xác thực phiên đăng nhập, lấy user_id
    BE->>DB: INSERT Transaction(user_id, ...)
    DB-->>BE: Transaction đã lưu
    BE->>DB: Tính lại % ngân sách liên quan (nếu có)
    Note over BE,DB: Chưa ghi Audit Log ở bước này — xem mục 21
    BE-->>FE: 201 Created + dữ liệu giao dịch
    FE-->>U: Đóng form, hiện thông báo thành công,<br/>thêm vào đầu danh sách
```

**10. Luồng thay thế:**
- **10a.** Người dùng bấm "Hủy" khi đang điền form → Frontend đóng form, không gửi request, không dữ liệu nào bị thay đổi.
- **10b.** Người dùng bỏ trống ghi chú → Hệ thống vẫn cho lưu vì đây là trường tuỳ chọn.
- **10c.** Người dùng chọn ngày trong tương lai → [CẦN XÁC NHẬN: có cho phép ghi nhận giao dịch với ngày tương lai hay chặn lại?]

**11. Luồng ngoại lệ:**
- **11a.** Phiên đăng nhập hết hạn khi bấm Lưu → Backend trả `401`; Frontend chuyển hướng về trang đăng nhập kèm thông báo "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại." *(Lưu ý: nội dung `detail` thật mà backend trả hiện là tiếng Anh — `"Not authenticated"` / `"Invalid or expired session"`, xem `src/services/auth.py:44-59` — Frontend cần tự map sang thông báo tiếng Việt, không hiển thị thẳng chuỗi `detail` cho người dùng.)*
- **11b.** Số tiền = 0 hoặc dữ liệu không hợp lệ → Backend trả `422`; Frontend highlight ô nhập sai. ⚠️ Xem cảnh báo ở mục 12 — hiện backend **chưa enforce** ràng buộc số tiền qua validation, cần xác nhận trước khi Dev thêm rule.
- **11c.** `category_id` không tồn tại → Vì `category_id` hiện là **tuỳ chọn** ở tầng schema (không bắt buộc, xem mục 13), backend hiện **không kiểm tra** category_id có tồn tại/hợp lệ trước khi lưu (không có FK-check tường minh trong `create_transaction`). ⚠️ Đây là một gap nên vá: nếu client gửi `category_id` không tồn tại, lỗi sẽ chỉ lộ ra ở tầng DB (IntegrityError) thay vì một thông báo nghiệp vụ rõ ràng.
- **11d.** Lỗi kết nối mạng khi gửi request → Frontend hiển thị "Không thể kết nối máy chủ, vui lòng thử lại." và giữ nguyên dữ liệu đã nhập để người dùng không phải nhập lại.
- **11e.** Lỗi hệ thống phía backend (`500`) → Frontend hiển thị "Đã có lỗi xảy ra, vui lòng thử lại sau."; chi tiết lỗi được ghi ở log kỹ thuật server (ngoài phạm vi audit log nghiệp vụ).

**12. Business Rules áp dụng:**
- **BRULE-01**: `user_id` của giao dịch luôn lấy từ phiên đăng nhập (cookie), không cho phép client tự truyền `user_id`. ✅ Đã đúng theo code (`src/api/transactions.py:56-59`, `user_id=user.id` lấy từ dependency `get_current_user`).
- **BRULE-03 ⚠️ MÂU THUẪN VỚI CODE HIỆN TẠI**: Yêu cầu gốc là "số tiền phải > 0", nhưng schema thật (`src/models/schemas.py:178`) định nghĩa `amount` là **số nguyên có dấu** (dương = thu, âm = chi) và **không có validation nào** ép khác 0 hoặc ép dấu khớp với `type`. → Xem câu hỏi bắt buộc xác nhận ở mục 22, đây là điểm phải chốt trước khi code FE/BE tiếp.
- **BRULE-04**: Đơn vị tiền mặc định VND, lưu dạng số nguyên đồng (`amount: Mapped[int]`, không có phần thập phân) — đã khớp code, không cần hỗ trợ hào/xu.
- **BRULE-11 ⚠️ CHƯA ĐÁP ỨNG**: Hệ thống *nên* ghi audit log cho hành động tạo giao dịch nhưng code hiện tại (`transactions.py`) **chưa làm việc này** — chỉ AI-proposal, admin action và demo-seed mới ghi `audit_logs`. Cần xác nhận có bổ sung hay không (mục 22).
- **Ghi chú quan trọng**: Đây là hành động do chính người dùng trực tiếp thực hiện (không phải AI đề xuất), nên **không** áp dụng luồng xác nhận đề xuất AI (BRULE-05 → BRULE-09, xem FR-14). Việc bấm "Lưu" trên form chính là bước xác nhận cuối cùng của người dùng.

**13. Validation Rules:**
- `type`: bắt buộc, chỉ nhận `"chi"` (chi) hoặc `"thu"` (thu) — đúng theo enum `TxType` trong code, không phải `"income"/"expense"`.
- `description`: bắt buộc, 1–500 ký tự (đây là trường "diễn giải" chính của giao dịch, tách biệt với `note`).
- `amount`: bắt buộc, kiểu số nguyên. ⚠️ Hiện **không có** ràng buộc `!= 0` hay giới hạn giá trị tối đa ở tầng schema — xem mục 12/22.
- `category_id`: **không bắt buộc** ở tầng API hiện tại (schema cho phép `null`) — khác với giả định ban đầu là bắt buộc. [CẦN XÁC NHẬN: có nên bắt buộc ở tầng UI dù backend cho phép null, để tránh giao dịch "chưa phân loại" tràn lan? Hay việc để trống là chủ đích, nhằm sau đó FR-08 tự động gán category?]
- `tx_date` (tên trường thật trong code, không phải `transaction_date`): bắt buộc, định dạng `YYYY-MM-DD`.
- `payment_method`: không bắt buộc, chuỗi ngắn (tối đa 50 ký tự theo cột DB).
- `note`: không bắt buộc, kiểu Text (không giới hạn cứng ở DB, nhưng nên giới hạn hợp lý ở FE, ví dụ 500 ký tự), không chứa mã HTML/script (chống XSS khi hiển thị lại).

**14. Dữ liệu đầu vào** *(đã cập nhật đúng tên trường thật trong `TransactionCreate`, `src/models/schemas.py:173-180`)*:

| Tên trường | Tên kỹ thuật thật | Kiểu dữ liệu | Bắt buộc | Ghi chú |
|---|---|---|---|---|
| Loại giao dịch | `type` | enum(`chi`,`thu`) | Có | Quyết định danh sách danh mục hiển thị |
| Diễn giải | `description` | string(500) | Có | Tên/ghi chú ngắn của giao dịch |
| Ngày giao dịch | `tx_date` | date (`YYYY-MM-DD`) | Có | |
| Số tiền | `amount` | integer (có dấu) | Có | ⚠️ Quy ước dấu đang chờ PO xác nhận, xem mục 12 |
| Danh mục | `category_id` | Integer (FK → Category), nullable | **Không** | Cho phép null ở tầng API hiện tại |
| Phương thức thanh toán | `payment_method` | string(50) | Không | |
| Ghi chú | `note` | text | Không | |

**15. Dữ liệu đầu ra** *(đúng theo `TransactionOut`, `src/models/schemas.py:194-208` — lưu ý: trả `category_id` thô, KHÔNG trả kèm object category có tên; FE cần tự map qua `GET /categories`)*:

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Ghi chú |
|---|---|---|---|
| Mã giao dịch | `id` | integer | Sinh tự động |
| Người sở hữu | `user_id` | integer | Lấy từ session, không trả lộ dữ liệu user khác |
| Danh mục | `category_id` | integer \| null | FE tự tra tên/màu qua danh sách `GET /categories` |
| Ngày giao dịch | `tx_date` | date | |
| Diễn giải | `description` | string | |
| Loại giao dịch | `type` | enum | `chi`/`thu` |
| Số tiền | `amount` | integer | VND |
| Phương thức thanh toán | `payment_method` | string \| null | |
| Ghi chú | `note` | string \| null | |
| Trạng thái | `status` | enum(`hoan_thanh`,`cho_xu_ly`) | Mặc định `hoan_thanh`. Quyết định trực tiếp giao dịch có được tính là "tiền thật" hay không — cả backend (`REAL_MONEY_FILTERS`, `src/services/analytics.py:19`; tính số dư ví, `src/services/wallet.py:29-35`) và frontend (`frontend/lib/analytics.ts:10-17`) đều loại giao dịch không ở trạng thái `hoan_thanh` khỏi mọi số liệu |
| Nguồn tạo | `source` | enum(`manual`,`csv_import`,`ocr`,`ai_agent`) | Giao dịch tạo ở FR-04 sẽ có `source="manual"` |
| Thời điểm tạo | `created_at` | datetime (ISO 8601, UTC) | |

**16. Thông báo thành công và lỗi** *(đây là đề xuất UX cho Frontend — API thật hiện trả `detail` kỹ thuật, không phải các câu tiếng Việt này; FE cần tự map)*:
- Thành công: *"Đã thêm giao dịch thành công."*
- Lỗi số tiền không hợp lệ: *"Số tiền không được để trống hoặc bằng 0."*
- Lỗi thiếu mô tả: *"Vui lòng nhập mô tả cho giao dịch."*
- Lỗi phiên đăng nhập (map từ `"Not authenticated"`/`"Invalid or expired session"`): *"Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại."*
- Lỗi mạng: *"Không thể kết nối máy chủ, vui lòng thử lại."*
- Lỗi hệ thống: *"Đã có lỗi xảy ra, vui lòng thử lại sau."*

**17. Acceptance Criteria (Given – When – Then)** *(viết ở mức nghiệp vụ, không phụ thuộc quy ước dấu `amount` đang chờ chốt — xem mục 22)*:
- **AC-04-01**: Given người dùng đã đăng nhập và đang ở form thêm giao dịch, When họ chọn loại Chi, nhập mô tả "Ăn trưa", số tiền tương ứng 150.000 VND, danh mục "Ăn uống", ngày hôm nay, và bấm Lưu, Then hệ thống tạo giao dịch mới đúng các giá trị đã nhập, trả về mã `201`, và giao dịch xuất hiện ngay trong danh sách của người dùng đó.
- **AC-04-02**: Given người dùng đang điền form, When họ để trống hoặc nhập số tiền = 0 và bấm Lưu, Then hệ thống không tạo giao dịch, trả về `422`, và hiển thị thông báo lỗi số tiền không hợp lệ. *(Cần Dev bổ sung validation này ở backend — hiện chưa có, xem mục 12.)*
- **AC-04-03**: Given người dùng đang điền form, When họ để trống trường mô tả (`description`) và bấm Lưu, Then hệ thống chặn submit và hiển thị "Vui lòng nhập mô tả cho giao dịch."
- **AC-04-04**: Given người dùng A đã đăng nhập, When họ gửi request tạo giao dịch (kể cả khi cố tình gửi kèm `user_id` khác trong body), Then giao dịch luôn được lưu với `user_id` thật của người dùng A, lấy từ phiên đăng nhập.
- **AC-04-05**: Given phiên đăng nhập đã hết hạn, When người dùng bấm Lưu, Then hệ thống trả về `401` và không có giao dịch nào được tạo.
- **AC-04-06**: *(Chỉ áp dụng sau khi mục 21 được triển khai)* Given giao dịch vừa tạo thành công, When kiểm tra bảng Audit Log, Then có đúng 1 bản ghi mới tương ứng, thời điểm khớp thời điểm tạo giao dịch.
- **AC-04-07**: Given danh mục đã chọn có thiết lập ngân sách trong tháng hiện tại, When giao dịch chi tiêu mới được tạo, Then % ngân sách đã dùng của danh mục đó được backend tính lại chính xác (không do AI ước lượng) — đã xác nhận đúng qua `_check_budget_notification` trong `transactions.py`.

**18. Yêu cầu giao diện (Frontend):**
- Form dạng modal hoặc trang riêng: dropdown Loại giao dịch, input số tiền (hiển thị có phân tách hàng nghìn), dropdown Danh mục (lọc theo loại đã chọn), date picker (mặc định hôm nay), textarea ghi chú (đếm ký tự còn lại).
- Nút "Lưu" chuyển sang trạng thái loading (disable + spinner) trong lúc chờ phản hồi, để tránh bấm 2 lần tạo trùng giao dịch.
- Validate inline ngay khi người dùng rời khỏi trường (blur), không chỉ chờ lỗi trả về từ backend.
- Sau khi lưu thành công: đóng form, hiển thị toast/snackbar, cập nhật danh sách giao dịch và các số liệu tóm tắt liên quan mà không cần tải lại toàn trang.

**19. Yêu cầu API thật** *(đây là API đang chạy thật trong code, ghi lại để Dev đối chiếu — không phải chỉ là đề xuất; vẫn có thể điều chỉnh nếu PO đổi quy tắc ở mục 22)*:

```
POST /transactions
Xác thực: phiên đăng nhập qua cookie httpOnly (đặt bởi /auth/login, /auth/register, /auth/google/login),
          trình duyệt tự động gửi kèm cookie — Frontend KHÔNG cần tự set header Authorization/Bearer.

Request body:
{
  "type": "chi",
  "description": "Ăn trưa",
  "tx_date": "2026-08-13",
  "amount": 150000,
  "category_id": 3,
  "payment_method": "Tiền mặt",
  "note": "Quán cơm gần công ty"
}

Response 201:
{
  "id": 101,
  "user_id": 7,
  "category_id": 3,
  "tx_date": "2026-08-13",
  "description": "Ăn trưa",
  "type": "chi",
  "amount": 150000,
  "payment_method": "Tiền mặt",
  "note": "Quán cơm gần công ty",
  "status": "hoan_thanh",
  "source": "manual",
  "created_at": "2026-08-13T10:00:00Z"
}
```
Mã lỗi thật: `401` (chưa đăng nhập/hết hạn — `src/services/auth.py:48,52`), `422` (Pydantic validation lỗi định dạng, ví dụ thiếu `description`). **Chưa có** `404`/`422` nghiệp vụ riêng cho "category không tồn tại" — đây là gap ở mục 11c cần vá nếu PO muốn category_id bắt buộc hợp lệ.

**20. Yêu cầu bảo mật và phân quyền:**
- Xác thực qua cookie httpOnly (`httponly=True`, `samesite="lax"`, `secure=True` khi production — `src/services/auth.py:114-125`), không lộ token cho JavaScript phía client (giảm rủi ro XSS đánh cắp token so với lưu ở `localStorage`).
- `user_id` không bao giờ lấy từ dữ liệu client gửi lên (body/query) — luôn suy ra từ session đã xác thực ở backend (`get_current_user`), chống giả mạo tạo giao dịch cho người khác. ✅ Đã đúng theo code.
- ⚠️ [CẦN XÁC NHẬN VỚI BACKEND DEV] Vì dùng cookie thay vì Bearer token trong header, các request `POST/PUT/DELETE` về nguyên tắc có thể là mục tiêu CSRF. `SameSite=Lax` giảm phần lớn rủi ro nhưng không tuyệt đối — cần xác nhận nhóm Backend có chủ đích chấp nhận rủi ro còn lại này hay cần thêm cơ chế CSRF token.
- `category_id` **hiện chưa** được kiểm tra tồn tại/hợp lệ trước khi lưu — cần bổ sung nếu category_id trở thành bắt buộc (xem mục 11c, 13).
- `note`/`description` phải được escape/sanitize khi hiển thị lại trên frontend để tránh XSS (backend hiện lưu nguyên văn, không sanitize).
- Giao tiếp qua HTTPS ở môi trường triển khai (bắt buộc để cookie `secure` hoạt động đúng).

**21. Logging/Audit log cần lưu:**
- ⚠️ **Hiện tại: KHÔNG có.** Đây là điểm khác biệt quan trọng nhất so với bản nháp trước — `create_transaction` không insert `AuditLog`.
- Nếu PO xác nhận cần bổ sung (xem mục 22), đề xuất ghi vào bảng `audit_logs` sẵn có: `user_id`, `action="create_transaction"`, `source="user"` (dùng đúng enum `ActionSource` đã có), `new_value` = snapshot JSON của giao dịch vừa tạo, `approval="approved"` (vì đây không phải đề xuất chờ duyệt), `result="success"`. Không cần `old_value` vì là hành động tạo mới.

**22. Những câu hỏi BA cần xác nhận lại với Product Owner:**
- **[QUAN TRỌNG] Quy ước dấu `amount`**: giữ nguyên "số có dấu, dương=thu/âm=chi" như code hiện tại (và cập nhật lại BRULE-03), hay đổi code để `amount` luôn dương và dấu suy hoàn toàn từ `type`? Cả FE, BE, Data Dictionary (Phần 5) đều phụ thuộc quyết định này.
- **[QUAN TRỌNG] Audit log cho CRUD thủ công**: có bắt buộc ghi audit log khi user tự thêm/sửa/xoá giao dịch (như BRULE-11 yêu cầu), hay audit log chỉ dành cho hành động AI/admin như hiện tại?
- `category_id` có nên bắt buộc ở tầng UI/API (hiện đang tuỳ chọn) hay cố ý để trống được, nhằm sau đó FR-08 tự động gán category cho giao dịch "chưa phân loại"?
- Có cho phép tạo giao dịch với ngày trong tương lai không? (Hiện không bị chặn.)
- Có giới hạn số tiền tối đa cho mỗi giao dịch không (tránh nhập nhầm, ví dụ 1 tỷ VND)? Hiện backend không giới hạn.
- Có cần giới hạn số lượng giao dịch tạo liên tiếp trong thời gian ngắn (rate limit) để chống spam/lỗi double-submit không? Hiện chưa có.
- `status` (`hoan_thanh`/`cho_xu_ly`) loại giao dịch khỏi mọi số liệu tài chính khi không ở trạng thái `hoan_thanh` (xem Phần 5) — cần xác nhận người dùng có nên tự đặt trạng thái này khi tạo giao dịch thủ công không, vì hiện đang cho phép qua form sửa (xem FR-05 mục 13).

---

### FR-01 — Đăng ký tài khoản bằng Email

**1. Mã chức năng:** FR-01 · **2. Tên chức năng:** Đăng ký tài khoản bằng Email

**3. Mục tiêu:** Cho phép Guest tạo tài khoản mới bằng email để bắt đầu sử dụng Finmate.

**4. Actor:** Guest.

**5. User Story:** US-01 — "Là một người dùng mới, tôi muốn đăng ký tài khoản bằng email và mật khẩu, để tôi có thể bắt đầu ghi nhận chi tiêu của mình."

**6. Trigger:** Guest bấm "Đăng ký" trên trang đăng nhập, điền form.

**7. Tiền điều kiện:** Guest chưa có tài khoản, chưa đăng nhập.

**8. Hậu điều kiện:** 1 bản ghi `User` mới (`role=user`, `status=active`), phiên đăng nhập được cấp ngay (cookie), Guest trở thành User.

⚠️ **Quan trọng**: code hiện có **2 luồng đăng ký song song** — cần PO xác nhận luồng nào là chính thức cho MVP:
- **Luồng A (trực tiếp, không xác minh email)**: `POST /auth/register` — tạo tài khoản ngay, `email_verified=False` mặc định.
- **Luồng B (có xác minh OTP qua email)**: `POST /auth/email/request-otp` (gửi OTP 6 số) → `POST /auth/otp/verify` (xác minh) — tạo tài khoản với `email_verified=True`.

**9. Luồng chính** (theo Luồng B — đầy đủ hơn về bảo mật; Luồng A tương tự nhưng bỏ qua bước 2–3):

| Bước | Hành động người dùng | Xử lý hệ thống |
|---|---|---|
| 1 | Điền họ tên, email, mật khẩu, bấm "Gửi mã xác minh" | Backend kiểm tra email chưa tồn tại (`409` nếu đã có), hash mật khẩu ngay (chưa lưu User), tạo `OtpChallenge` (mã 6 số, hash mã, hạn 5 phút), gửi email chứa mã |
| 2 | Nhập mã 6 số nhận được, bấm "Xác nhận" | Backend kiểm tra mã đúng/còn hạn/chưa vượt số lần thử (`otp_max_attempts=5`) |
| 3 | — | Nếu đúng: tạo `User` thật (`email_verified=True`), đánh dấu challenge đã dùng (`consumed_at`), cấp cookie phiên đăng nhập |
| 4 | Nhận phản hồi | Frontend chuyển vào app, đã đăng nhập sẵn |

**10. Luồng thay thế:** Guest bấm "Gửi lại mã" trước khi hết hạn → bị chặn nếu chưa đủ `otp_resend_seconds` (mặc định 60s) kể từ lần gửi trước, trả `429`.

**11. Luồng ngoại lệ:**
- Email đã tồn tại → `409` "Email đã được sử dụng".
- Mã OTP sai → `400`, tăng đếm `attempts`; sai quá `otp_max_attempts` (5 lần) → `429`.
- Mã OTP hết hạn (>5 phút) → `400` "Mã OTP đã hết hạn".
- Mật khẩu < 6 ký tự → `422` (validation Pydantic, `min_length=6`).

**12. Business Rules:** Vai trò mặc định luôn là `user`, không thể tự đăng ký làm `admin`.

**13. Validation Rules:** `full_name` 1–255 ký tự; `email` 3–255 ký tự (luồng OTP có regex kiểm tra định dạng email, luồng A không có regex tường minh — chỉ kiểm tra độ dài, [CẦN XÁC NHẬN] có nên bổ sung); `password` 6–200 ký tự (không yêu cầu độ phức tạp — không bắt buộc chữ hoa/số/ký tự đặc biệt).

**14. Dữ liệu đầu vào** (Luồng B): `full_name`, `email`, `password` (bước 1); `challenge_id`, `code` (bước 2).

**15. Dữ liệu đầu ra:** `AuthUserOut{id, full_name, email, phone, avatar_url, auth_provider, role}` (không bao giờ trả `password_hash`).

**16. Thông báo:** Thành công — "Đăng ký thành công, chào mừng bạn đến với Finmate!"; lỗi email trùng — "Email đã được sử dụng."; lỗi OTP sai — "Mã OTP không đúng."; hết hạn — "Mã OTP đã hết hạn, vui lòng yêu cầu mã mới."

**17. Acceptance Criteria:**
- AC-01-01: Given email chưa tồn tại, When Guest đăng ký với email/mật khẩu hợp lệ và xác minh đúng OTP, Then tài khoản được tạo với `role=user`, `email_verified=True`, và Guest được đăng nhập ngay.
- AC-01-02: Given email đã tồn tại, When Guest thử đăng ký lại với email đó, Then hệ thống trả `409`, không tạo tài khoản mới.
- AC-01-03: Given Guest nhập sai OTP 5 lần liên tiếp, When thử lần thứ 6, Then hệ thống trả `429`, không cho thử tiếp với challenge đó.
- AC-01-04: Given mật khẩu chỉ có 4 ký tự, When Guest submit, Then hệ thống trả `422`, không tạo challenge/tài khoản.

**18. Yêu cầu giao diện:** Form 3 trường (họ tên, email, mật khẩu) → màn hình nhập OTP riêng (6 ô số, đếm ngược thời gian hết hạn, nút "Gửi lại mã" disable cho tới khi hết `otp_resend_seconds`).

**19. Yêu cầu API:** `POST /auth/email/request-otp` → `OtpChallengeOut{challenge_id, destination_hint, expires_in_seconds, debug_otp?}`; `POST /auth/otp/verify {challenge_id, code}` → `AuthUserOut` + `Set-Cookie`. (`debug_otp` chỉ khác `null` ngoài môi trường production khi `otp_debug=True` — **phải đảm bảo `otp_debug=False` khi deploy thật**, nếu không mã OTP sẽ lộ thẳng trong response.)

**20. Bảo mật:** Mật khẩu hash bằng bcrypt trước khi lưu (kể cả trong `OtpChallenge.pending_password_hash`, không lưu plaintext ở bất kỳ đâu); mã OTP lưu dạng hash (`code_hash`); `debug_otp` là rủi ro bảo mật nếu bật nhầm ở production.

**21. Audit log:** Hiện **không ghi** `audit_logs` khi tạo tài khoản mới (gap tương tự FR-04) — [CẦN XÁC NHẬN] có cần bổ sung không.

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] Chọn Luồng A hay Luồng B (hay giữ cả hai) làm luồng đăng ký chính thức cho MVP?
- [CẦN XÁC NHẬN] Có cần yêu cầu độ phức tạp mật khẩu không?
- [CẦN XÁC NHẬN] `otp_debug=True` mặc định trong code — ai chịu trách nhiệm đảm bảo tắt khi deploy production?

---

### FR-02 — Đăng nhập bằng Email

**1. Mã chức năng:** FR-02 · **2. Tên chức năng:** Đăng nhập bằng Email

**3. Mục tiêu:** Cho phép User đã có tài khoản đăng nhập lại bằng email/mật khẩu.

**4. Actor:** Guest (trước khi đăng nhập) → trở thành User.

**5. User Story:** US-02 — "Là người dùng đã có tài khoản, tôi muốn đăng nhập bằng email và mật khẩu, để tiếp tục sử dụng dữ liệu tài chính của mình."

**6. Trigger:** Guest điền form đăng nhập, bấm "Đăng nhập".

**7. Tiền điều kiện:** Đã có tài khoản với `auth_provider=password`, tài khoản không bị khoá.

**8. Hậu điều kiện:** Cookie phiên đăng nhập được cấp, Guest trở thành User.

**9. Luồng chính:**

| Bước | Hành động người dùng | Xử lý hệ thống |
|---|---|---|
| 1 | Nhập email, mật khẩu, bấm "Đăng nhập" | Backend tìm user theo email |
| 2 | — | Nếu user đăng ký qua Google (`auth_provider=google`) → từ chối, gợi ý dùng nút Google |
| 3 | — | Xác minh mật khẩu bằng bcrypt; sai → `401` chung chung ("Email hoặc mật khẩu không đúng" — không tiết lộ email có tồn tại hay không) |
| 4 | — | Kiểm tra `status != locked` (nếu bị khoá → `403`) |
| 5 | — | Cấp cookie phiên đăng nhập, trả `AuthUserOut` |
| 6 | Nhận phản hồi | Frontend chuyển vào app |

**10. Luồng thay thế:** Không có (form đơn giản).

**11. Luồng ngoại lệ:**
- Email/mật khẩu sai → `401`, thông báo chung — **cố ý không phân biệt** "email không tồn tại" vs "sai mật khẩu" để tránh lộ thông tin (chống dò email — enumeration attack).
- Tài khoản bị khoá → `403` "Tài khoản đã bị khóa".
- Tài khoản đăng ký bằng Google, thử đăng nhập bằng mật khẩu → `401` kèm gợi ý dùng nút Google.

**12. Business Rules:** Phiên đăng nhập xác định đúng danh tính user cho mọi request sau đó (nền tảng của BRULE-01/02).

**13. Validation Rules:** `email` bắt buộc; `password` bắt buộc (không kiểm tra độ dài ở bước đăng nhập, chỉ ở đăng ký).

**14. Dữ liệu vào:** `email`, `password`.

**15. Dữ liệu ra:** `AuthUserOut` (như FR-01).

**16. Thông báo:** Lỗi — "Email hoặc mật khẩu không đúng."; tài khoản khoá — "Tài khoản đã bị khóa."; tài khoản Google — "Tài khoản này được đăng ký bằng Google. Vui lòng sử dụng nút Đăng nhập bằng Google."

**17. Acceptance Criteria:**
- AC-02-01: Given tài khoản tồn tại với mật khẩu đúng và chưa bị khoá, When đăng nhập, Then nhận cookie phiên hợp lệ và `AuthUserOut` đúng thông tin user đó.
- AC-02-02: Given email không tồn tại, When đăng nhập, Then trả `401` với thông báo chung, không phân biệt với trường hợp sai mật khẩu.
- AC-02-03: Given tài khoản bị khoá, When đăng nhập đúng mật khẩu, Then vẫn trả `403`, không cấp phiên.
- AC-02-04: Given tài khoản đăng ký bằng Google, When thử đăng nhập bằng mật khẩu bất kỳ, Then trả `401` kèm thông báo hướng dẫn dùng Google.

**18. Yêu cầu giao diện:** Form 2 trường, link "Quên mật khẩu?" (thuộc phạm vi phát hiện thêm) và nút "Đăng nhập bằng Google" cạnh nhau.

**19. Yêu cầu API:** `POST /auth/login {email, password}` → `AuthUserOut` + `Set-Cookie`.

**20. Bảo mật:** Thông báo lỗi gộp chung để chống dò email. ⚠️ **Đã bổ sung ở bản hoàn thiện (2026-08-26)**: khoá tạm thời tài khoản sau `login_lockout_threshold` lần sai liên tiếp (`src/api/auth.py:149-163`), trả `429`; bộ đếm reset khi đăng nhập đúng; dùng so sánh hash "giả" (dummy-hash) khi email không tồn tại để giữ thời gian phản hồi đồng nhất, chống dò email qua timing attack.

**21. Audit log:** Không ghi (đăng nhập thành công/thất bại hiện không có bản ghi `audit_logs` — số lần đăng nhập sai được đếm ở cột riêng trên `User`, không phải audit log).

**22. Câu hỏi cần xác nhận:**
- **Tồn đọng kỹ thuật**: đăng nhập thất bại vẫn không ghi vào `audit_logs` (chỉ có bộ đếm khoá tài khoản) — chấp nhận là đủ cho bản hoàn thiện hay cần thêm audit log riêng phục vụ PDPA?

---

### FR-03 — Đăng nhập/Đăng ký qua Google

**1. Mã chức năng:** FR-03 · **2. Tên chức năng:** Đăng nhập/Đăng ký qua Google

**3. Mục tiêu:** Cho phép Guest đăng nhập/đăng ký chỉ bằng 1 lần bấm, dùng tài khoản Google, không cần tạo mật khẩu riêng.

**4. Actor:** Guest.

**5. User Story:** US-03 — "Là người dùng mới hoặc đã có tài khoản Google, tôi muốn đăng nhập bằng Google chỉ với 1 lần bấm, để không phải nhớ thêm mật khẩu riêng cho Finmate."

**6. Trigger:** Guest bấm nút "Đăng nhập bằng Google", chọn tài khoản, trình duyệt trả về `credential` (Google ID token).

**7. Tiền điều kiện:** `google_client_id` đã được cấu hình ở backend (nếu chưa, trả `503`); tài khoản Google đã xác minh email.

**8. Hậu điều kiện:** User được tạo mới (lần đầu) hoặc đăng nhập vào tài khoản đã liên kết trước đó (từ lần sau), cookie phiên đăng nhập được cấp.

**9. Luồng chính:**

| Bước | Hành động người dùng | Xử lý hệ thống |
|---|---|---|
| 1 | Bấm "Đăng nhập bằng Google", chọn tài khoản | Frontend (Google Identity Services) trả về `credential`, gửi `POST /auth/google/login` |
| 2 | — | Backend xác minh `credential` thật với Google (`google.oauth2.id_token.verify_oauth2_token`), kiểm tra `email_verified=True` từ phía Google |
| 3 | — | Tìm user theo `provider_user_id` (Google `sub`) trước; nếu không có, tìm theo `email` |
| 4 | — | Nếu chưa từng có: tạo `User` mới (`auth_provider=google`, `email_verified=True`, không có `password_hash`) |
| 5 | — | Nếu đã có (đăng nhập lại): cập nhật `avatar_url`/`email` nếu Google trả khác, cấp phiên |
| 6 | Nhận phản hồi | Frontend vào app, đã đăng nhập |

**10. Luồng thay thế:** Email Google trùng với 1 tài khoản đã đăng ký bằng mật khẩu trước đó → **không tự động gộp** — trả `409`, yêu cầu đăng nhập bằng phương thức cũ trước.

**11. Luồng ngoại lệ:**
- `google_client_id` chưa cấu hình → `503` "Google OAuth chưa được cấu hình".
- Token Google không hợp lệ/hết hạn/sai audience → `401` (chi tiết chỉ hiện ở development, production chỉ báo chung).
- Email Google chưa xác minh → `400`.
- Race condition 2 request đồng thời cùng tạo tài khoản mới → bắt `IntegrityError`, dò lại user vừa được request kia tạo, xử lý mềm thay vì lỗi `500`.
- Tài khoản đã bị khoá → `403`.

**12. Business Rules:** 1 email chỉ gắn với 1 `auth_provider` — không cho Google và mật khẩu cùng chia sẻ 1 tài khoản tự động.

**13. Validation Rules:** `credential` bắt buộc, tối thiểu 20 ký tự (kiểm tra sơ bộ định dạng JWT).

**14. Dữ liệu vào:** `credential` (Google ID token, do Google SDK phía frontend sinh ra).

**15. Dữ liệu ra:** `AuthUserOut` (như FR-01), `auth_provider="google"`.

**16. Thông báo:** Lỗi cấu hình — "Google OAuth chưa được cấu hình"; lỗi liên kết trùng — "Email này đã được đăng ký bằng phương thức khác. Vui lòng đăng nhập bằng phương thức cũ."; lỗi email chưa xác minh — "Tài khoản Google chưa xác minh email."

**17. Acceptance Criteria:**
- AC-03-01: Given lần đầu đăng nhập Google với 1 email hoàn toàn mới, When xác minh credential thành công, Then hệ thống tự tạo tài khoản mới và cấp phiên ngay, không cần bước xác nhận thêm.
- AC-03-02: Given đã từng đăng nhập Google trước đó, When đăng nhập lại bằng cùng tài khoản, Then hệ thống nhận diện qua `provider_user_id`, không tạo tài khoản trùng.
- AC-03-03: Given email Google trùng với 1 tài khoản đã đăng ký bằng mật khẩu, When thử đăng nhập Google, Then hệ thống từ chối (`409`), không tự gộp 2 tài khoản.
- AC-03-04: Given credential giả mạo/hết hạn, When gửi lên backend, Then hệ thống trả `401`, không tạo/đăng nhập bất kỳ tài khoản nào.

**18. Yêu cầu giao diện:** Nút "Đăng nhập bằng Google" theo chuẩn Google Identity Services, đặt cạnh form đăng nhập email.

**19. Yêu cầu API:** `POST /auth/google/login {credential}` → `AuthUserOut` + `Set-Cookie`.

**20. Bảo mật:** Xác minh `credential` bằng thư viện chính thức của Google (`google-auth`), cho phép `clock_skew_in_seconds=10` để tránh lệch giờ hệ thống làm rớt token hợp lệ; không tin bất kỳ thông tin nào từ frontend ngoài `credential` thô.

**21. Audit log:** Không ghi (giống FR-01/FR-02).

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] Có cần luồng liên kết thủ công giữa tài khoản Google và tài khoản mật khẩu đã có (cùng email) không, hay giữ nguyên tách biệt như hiện tại?

---

### FR-05 — Sửa giao dịch

**1. Mã chức năng:** FR-05 · **2. Tên chức năng:** Sửa giao dịch

**3. Mục tiêu:** Cho phép người dùng sửa lại 1 giao dịch do chính mình tạo (sửa sai số tiền/danh mục/ngày/mô tả).

**4. Actor:** User.

**5. User Story:** US-05 — "Là người dùng, tôi muốn sửa lại một giao dịch tôi đã nhập sai, để dữ liệu chi tiêu của tôi luôn chính xác."

**6. Trigger:** Người dùng bấm "Sửa" trên 1 giao dịch trong danh sách, đổi giá trị, bấm "Lưu".

**7. Tiền điều kiện:** Giao dịch cần sửa thuộc về chính người dùng đang đăng nhập.

**8. Hậu điều kiện:** Giao dịch được cập nhật; nếu vẫn là giao dịch chi, % ngân sách liên quan được tính lại (giống FR-04); ⚠️ chưa ghi audit log (như FR-04).

**9. Luồng chính:** Giống FR-04 nhưng dùng `PUT /transactions/{tx_id}` với `TransactionUpdate` — **mọi trường đều tuỳ chọn** (`exclude_unset=True`: chỉ trường nào FE thực sự gửi mới bị ghi đè, trường không gửi giữ nguyên giá trị cũ). Trước khi cập nhật, backend gọi `_get_owned_transaction` — nếu `tx_id` không tồn tại HOẶC thuộc user khác, trả `404` như nhau (không phân biệt để tránh lộ việc giao dịch đó có tồn tại hay không).

**10. Luồng thay thế:** Người dùng chỉ đổi 1 trường (ví dụ chỉ sửa ghi chú) → các trường khác giữ nguyên nhờ `exclude_unset`.

**11. Luồng ngoại lệ:**
- `tx_id` không tồn tại hoặc thuộc user khác → `404` "Không tìm thấy giao dịch".
- Dữ liệu gửi lên không hợp lệ (ví dụ `description` rỗng) → `422`.
- Phiên đăng nhập hết hạn → `401`.

**12. Business Rules:** BRULE-01 (chỉ sửa được giao dịch của chính mình, enforce qua `_get_owned_transaction`); cùng sai lệch BRULE-03 (quy ước dấu `amount`) như FR-04.

**13. Validation Rules:** Giống `TransactionCreate` ở FR-04 nhưng mọi trường optional; thêm trường `status` có thể sửa trực tiếp qua API này (`TxStatus`: `hoan_thanh`/`cho_xu_ly`, qua `_resolve_status_transition` — chặn quay lại `cho_xu_ly` từ trạng thái cuối). ⚠️ Vì `status` quyết định giao dịch có tính vào số liệu tài chính hay không (xem Phần 5), việc để User tự đổi trường này qua form sửa cần được rà lại — xem mục 22.

**14. Dữ liệu vào:** bất kỳ tập con nào của `{tx_date, description, type, category_id, amount, payment_method, note, status}`.

**15. Dữ liệu ra:** `TransactionOut` đầy đủ sau khi cập nhật (giống FR-04 mục 15).

**16. Thông báo:** Thành công — "Đã cập nhật giao dịch."; lỗi dùng chung với FR-04.

**17. Acceptance Criteria:**
- AC-05-01: Given giao dịch thuộc về User A, When User A sửa số tiền, Then giao dịch được cập nhật đúng giá trị mới, các trường không gửi giữ nguyên.
- AC-05-02: Given giao dịch thuộc về User A, When User B (đã đăng nhập) cố sửa giao dịch đó qua API, Then hệ thống trả `404`, không có gì thay đổi.
- AC-05-03: Given giao dịch chi thuộc 1 danh mục có ngân sách, When sửa số tiền khiến vượt ngưỡng cảnh báo, Then thông báo ngân sách mới được tạo (giống FR-11).

**18. Yêu cầu giao diện:** Form giống FR-04 nhưng có sẵn giá trị cũ, nút "Lưu thay đổi" thay vì "Thêm".

**19. Yêu cầu API:** `PUT /transactions/{tx_id}` — body là `TransactionUpdate` (mọi trường optional), response `TransactionOut`.

**20. Bảo mật:** Giống FR-04 — `user_id` không đổi được qua API này (không có trong `TransactionUpdate`), quyền sở hữu luôn kiểm tra lại từ session.

**21. Audit log:** ⚠️ Chưa ghi (như FR-04) — nếu bổ sung, cần lưu cả `old_value` (giá trị trước khi sửa) lẫn `new_value`, khác với FR-04 (chỉ cần `new_value`).

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] Người dùng có nên được tự đổi `status` giao dịch (`hoan_thanh`↔`cho_xu_ly`) qua form sửa không — vì thao tác này cho phép tự loại 1 giao dịch ra khỏi mọi số liệu tài chính (dashboard, số dư ví), nên cần rà lại UI có đang cho phép việc này một cách vô tình hay không.
- (Kế thừa các câu hỏi chung ở FR-04: quy ước dấu `amount`, audit log.)

---

### FR-06 — Xoá giao dịch

**1. Mã chức năng:** FR-06 · **2. Tên chức năng:** Xoá giao dịch

**3. Mục tiêu:** Cho phép người dùng xoá 1 giao dịch nhập sai/trùng lặp.

**4. Actor:** User.

**5. User Story:** US-06 — "Là người dùng, tôi muốn xoá một giao dịch nhập nhầm hoặc trùng lặp, để số liệu chi tiêu của tôi không bị sai."

**6. Trigger:** Người dùng bấm "Xoá" trên 1 giao dịch, xác nhận trong hộp thoại cảnh báo.

**7. Tiền điều kiện:** Giao dịch thuộc về chính người dùng.

**8. Hậu điều kiện:** Giao dịch bị xoá vĩnh viễn khỏi DB (xoá cứng, không phải soft-delete).

**9. Luồng chính:**

| Bước | Hành động người dùng | Xử lý hệ thống |
|---|---|---|
| 1 | Bấm icon "Xoá" trên 1 giao dịch | Frontend hiện hộp thoại xác nhận |
| 2 | Bấm "Xác nhận xoá" | Frontend gửi `DELETE /transactions/{tx_id}` |
| 3 | — | Backend kiểm tra quyền sở hữu (`_get_owned_transaction`, `404` nếu không phải chủ) |
| 4 | — | Backend xoá bản ghi, trả `204 No Content` |
| 5 | Nhận phản hồi | Frontend xoá dòng khỏi danh sách, hiện thông báo thành công |

**10. Luồng thay thế:** Người dùng bấm "Xoá" rồi "Huỷ" trong hộp thoại xác nhận → không gửi request, không có gì thay đổi.

**11. Luồng ngoại lệ:**
- `tx_id` không tồn tại/thuộc user khác → `404`.
- ⚠️ **Gap phát hiện**: sau khi xoá 1 giao dịch chi, backend **không** gọi lại `evaluate_budget_notification`/`evaluate_overall_budget_notification` (khác với tạo/sửa giao dịch ở FR-04/FR-05, nơi các hàm này luôn được gọi lại). Số liệu % ngân sách hiển thị (tính SQL live) vẫn đúng ngay lập tức, nhưng **thông báo (Notification) đã tạo trước đó khi vượt ngưỡng sẽ không tự thu hồi/cập nhật lại** nếu việc xoá giao dịch khiến ngân sách không còn vượt ngưỡng nữa.

**12. Business Rules:** BRULE-01 (chỉ xoá được giao dịch của chính mình).

**13. Validation Rules:** Không có input body — chỉ `tx_id` trên URL.

**14. Dữ liệu vào:** `tx_id` (path parameter).

**15. Dữ liệu ra:** Không có body, chỉ mã `204`.

**16. Thông báo:** Thành công — "Đã xoá giao dịch."; lỗi không tìm thấy — "Không tìm thấy giao dịch."

**17. Acceptance Criteria:**
- AC-06-01: Given giao dịch thuộc User A, When User A xoá, Then giao dịch biến mất khỏi DB và khỏi danh sách hiển thị, trả `204`.
- AC-06-02: Given giao dịch thuộc User A, When User B cố xoá qua API, Then trả `404`, giao dịch của User A vẫn còn nguyên.
- AC-06-03: Given người dùng bấm Xoá rồi bấm Huỷ ở hộp thoại xác nhận, When kiểm tra lại danh sách, Then giao dịch vẫn còn nguyên, không có request nào được gửi.

**18. Yêu cầu giao diện:** Icon thùng rác trên mỗi dòng giao dịch, bắt buộc có hộp thoại xác nhận trước khi gọi API.

**19. Yêu cầu API:** `DELETE /transactions/{tx_id}` → `204`.

**20. Bảo mật:** Giống FR-04/05 — quyền sở hữu luôn kiểm tra từ session.

**21. Audit log:** ⚠️ Chưa ghi — đây là hành động phá huỷ dữ liệu (mất vĩnh viễn), nên **BA khuyến nghị đây là ứng viên ưu tiên cao nhất** trong nhóm "cần bổ sung audit log" (mất dữ liệu không thể hoàn tác mà không có log là rủi ro cao nhất trong toàn bộ CRUD giao dịch).

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] Có cần soft-delete (đánh dấu đã xoá, giữ lại trong DB) thay vì xoá cứng, để có thể khôi phục/phục vụ audit không?
- [CẦN XÁC NHẬN] Có cần tính lại/thu hồi Notification sau khi xoá giao dịch khiến ngân sách không còn vượt ngưỡng nữa không?

---

### FR-07 — Import giao dịch bằng file CSV

**1. Mã chức năng:** FR-07 · **2. Tên chức năng:** Import giao dịch bằng file CSV

**3. Mục tiêu:** Cho phép người dùng nhập hàng loạt giao dịch từ file CSV/Excel (ví dụ sao kê ngân hàng) thay vì nhập tay từng dòng.

**4. Actor:** User.

**5. User Story:** US-07 — "Là người dùng, tôi muốn tải lên file sao kê ngân hàng của mình, để không phải nhập tay hàng trăm giao dịch."

**6. Trigger:** Người dùng vào trang "Import CSV", chọn file, bấm "Xem trước".

**7. Tiền điều kiện:** File có định dạng `.csv`, `.xlsx`, hoặc `.xls`; dung lượng ≤ 10MB.

**8. Hậu điều kiện:** Các dòng hợp lệ mà người dùng xác nhận được lưu thành `Transaction` (`source=csv_import`); hệ thống tự động rà soát phát hiện giao dịch định kỳ trên toàn bộ lịch sử (thuộc phạm vi phát hiện thêm, xem mục 1.6).

**9. Luồng chính** (preview → confirm, 2 bước tách biệt):

| Bước | Hành động người dùng | Xử lý hệ thống |
|---|---|---|
| 1 | Chọn file, tuỳ chọn bật "Tự động gợi ý danh mục", bấm "Xem trước" | Frontend gửi `POST /transactions/import-csv/preview` (multipart, kèm `auto_categorize`) |
| 2 | — | Backend kiểm tra đuôi file và dung lượng, đọc file, tách từng dòng thành `CsvImportRow`, gắn `valid`/`error` cho từng dòng, cố khớp `matched_category_id` theo tên danh mục sẵn có |
| 3 | — | Nếu bật auto-categorize: với các dòng chưa khớp danh mục, gọi LLM (`suggest_categories`, tối đa 200 dòng/lần) để gợi ý `suggested_category_id` + `suggestion_confidence` |
| 4 | Xem bảng preview, sửa tay danh mục/số tiền nếu cần, bỏ chọn dòng không muốn nhập | Frontend hiển thị rõ tổng số dòng, số dòng hợp lệ, số dòng lỗi kèm lý do từng dòng (đáp ứng BRULE-12) |
| 5 | Bấm "Xác nhận nhập" | Frontend gửi `POST /transactions/import-csv/confirm` với danh sách dòng đã xác nhận (tối đa 1000 dòng) |
| 6 | — | Backend tạo `Transaction` cho từng dòng, **tự chuẩn hoá dấu số tiền theo `type`** (`-abs(amount)` nếu chi, `abs(amount)` nếu thu — ⚠️ khác với `POST /transactions` ở FR-04, endpoint này CÓ enforce quy ước dấu nhất quán) |
| 7 | — | Tính lại thông báo ngân sách cho danh mục/kỳ bị ảnh hưởng; chạy phát hiện giao dịch định kỳ trên toàn bộ lịch sử user |
| 8 | Nhận kết quả | Frontend hiện "Đã nhập N giao dịch" + (nếu có) "Phát hiện M mẫu giao dịch định kỳ mới" |

**10. Luồng thay thế:** Người dùng bỏ chọn một số dòng lỗi ở bước preview, chỉ gửi các dòng hợp lệ ở bước confirm.

**11. Luồng ngoại lệ:**
- File sai định dạng → `400` "Vui lòng tải lên file .csv hoặc .xlsx".
- File > 10MB → `400` "File vượt quá giới hạn 10MB".
- Gợi ý AI lỗi (API key thiếu, mạng lỗi, model trả sai định dạng) → **fail-soft**, không gắn thêm gợi ý nào, không báo lỗi cho người dùng.
- Gửi 0 dòng ở bước confirm → `422` (`min_length=1`).

**12. Business Rules:** BRULE-12 (đáp ứng — preview luôn trả `total`/`valid_count`/`invalid_count` + lý do lỗi từng dòng); BRULE-01; ở bước confirm, dấu `amount` được BE tự suy ra từ `type`, không tin dấu client gửi lên — **nhất quán hơn** FR-04/05, đáng cân nhắc áp dụng lại cho `POST /transactions` khi giải quyết câu hỏi mở về BRULE-03.

**13. Validation Rules:** `rows` (bước confirm) tối đa 1000 phần tử; mỗi dòng: `description` 1–500 ký tự, `type` bắt buộc, `amount` bắt buộc (dấu sẽ bị ghi đè theo `type`).

**14. Dữ liệu vào:** File nhị phân + `auto_categorize: bool` (bước preview); danh sách `CsvImportConfirmRow[]` (bước confirm).

**15. Dữ liệu ra:** `CsvImportPreview{total, valid_count, invalid_count, rows: CsvImportRow[]}`; `CsvImportResult{imported, recurring_detected}`.

**16. Thông báo:** Thành công — "Đã nhập {imported} giao dịch."; nếu `recurring_detected > 0` — "Phát hiện {N} mẫu giao dịch định kỳ mới, xem ở trang Tổng quan."; lỗi định dạng — "Vui lòng tải lên file .csv hoặc .xlsx."; lỗi dung lượng — "File vượt quá giới hạn 10MB."

**17. Acceptance Criteria:**
- AC-07-01: Given file CSV hợp lệ với 10 dòng đúng định dạng, When xem trước, Then `valid_count=10`, `invalid_count=0`, mỗi dòng hiển thị đầy đủ dữ liệu đã parse.
- AC-07-02: Given file có 2 dòng thiếu số tiền, When xem trước, Then 2 dòng đó có `valid=false` kèm `error` mô tả rõ lý do.
- AC-07-03: Given bật "Tự động gợi ý danh mục" và có dòng chưa khớp, When xem trước, Then dòng đó có `suggested_category_id`/`suggestion_confidence` (nếu AI gợi ý được) — không dòng nào crash preview nếu AI lỗi.
- AC-07-04: Given người dùng xác nhận nhập 5 dòng chi tiêu, When xác nhận, Then đúng 5 `Transaction` được tạo với `source=csv_import`, dấu `amount` luôn âm cho dòng `type=chi` bất kể client gửi dấu gì.
- AC-07-05: Given file 15MB, When tải lên, Then hệ thống từ chối ngay ở bước preview, không đọc nội dung file.

**18. Yêu cầu giao diện:** Upload dropzone, checkbox "Tự động gợi ý danh mục bằng AI", bảng preview sửa tay từng ô, badge màu phân biệt dòng hợp lệ/lỗi, nút "Xác nhận nhập X giao dịch".

**19. Yêu cầu API:** `POST /transactions/import-csv/preview` (multipart: `file`, `auto_categorize`) → `CsvImportPreview`; `POST /transactions/import-csv/confirm {rows}` → `CsvImportResult`.

**20. Bảo mật:** Giới hạn dung lượng (10MB) và định dạng đuôi file; nội dung file chỉ được đọc để parse, không thực thi.

**21. Audit log:** ⚠️ Không thấy ghi `audit_logs` cho việc import hàng loạt — với số lượng có thể lên tới 1000/lần, đây cũng là ứng viên đáng cân nhắc bổ sung (ghi 1 dòng tổng hợp, ví dụ `action="csv_import"`, `new_value="Đã nhập 87 giao dịch"`).

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] Có cần lưu lại lịch sử các lần import (bảng "Import Job" riêng — hiện không có, xem Phần 5) không?
- [CẦN XÁC NHẬN] Ngưỡng 10MB và 1000 dòng/lần đã phù hợp với quy mô sao kê thực tế chưa?

---

### FR-08 — Phân loại giao dịch tự động

**1. Mã chức năng:** FR-08 · **2. Tên chức năng:** Phân loại giao dịch tự động

**3. Mục tiêu:** Giảm công sức người dùng phải tự chọn danh mục cho từng giao dịch khi import CSV, bằng cách để hệ thống gợi ý sẵn.

**4. Actor:** Hệ thống backend (gọi LLM), kích hoạt trong luồng FR-07.

**5. User Story:** US-08 — "Là người dùng import file sao kê ngân hàng (không có sẵn cột danh mục), tôi muốn hệ thống tự gợi ý danh mục phù hợp cho từng dòng, để tôi chỉ cần rà soát thay vì tự chọn từ đầu."

**6. Trigger:** Tự động, khi `auto_categorize=true` ở bước preview của FR-07 và có dòng chưa khớp danh mục theo tên.

**7. Tiền điều kiện:** Có cấu hình API key LLM hợp lệ; có ít nhất 1 dòng "candidate" (hợp lệ và chưa có `matched_category_id`).

**8. Hậu điều kiện:** Các dòng candidate (tối đa 200/lần gọi) có thêm `suggested_category_id`/`suggestion_confidence` (0–1) nếu model trả kết quả hợp lệ; **không ghi gì vào DB** — chỉ là gợi ý hiển thị ở bước preview.

**9. Luồng chính:**

| Bước | Xử lý hệ thống |
|---|---|
| 1 | Lọc các dòng hợp lệ chưa có `matched_category_id`, giới hạn 200 dòng đầu |
| 2 | Ghép prompt liệt kê toàn bộ danh mục hiện có (id, tên, loại) + toàn bộ dòng cần phân loại |
| 3 | Gọi LLM với **structured output** bắt buộc trả đúng schema `{row_number, category_id, confidence}` — không nhận câu trả lời tự do |
| 4 | Lọc lại kết quả: chỉ giữ gợi ý có `category_id` nằm trong danh mục thật và `row_number` nằm trong tập candidate đã gửi (chặn model "bịa" id) |
| 5 | Gắn `suggested_category_id`/`suggestion_confidence` vào từng dòng, trả về cho bước preview của FR-07 |

**10. Luồng thay thế:** Số dòng candidate > 200 → chỉ 200 dòng đầu được gửi gợi ý, các dòng còn lại không có gợi ý (không lỗi).

**11. Luồng ngoại lệ:** Thiếu API key / lỗi mạng / model trả sai định dạng → bắt exception, ghi log cảnh báo, trả `{}` — **không làm hỏng luồng preview chính** của FR-07 (fail-soft, đúng nguyên tắc "cảnh báo khi không chắc thay vì đoán bừa").

**12. Business Rules:**
- **BRULE-13 (đáp ứng)**: mọi gợi ý đều có `category_id` + `confidence` đi kèm.
- **BRULE-14 ✅ Đã đáp ứng ở bản hoàn thiện** — `classification_confidence_threshold` (mặc định `0.6`, `src/config.py:195`) nay được dùng để quyết định có tự gán danh mục hay không ở nhiều luồng (`action_tools.py:392`, `bank_sync.py:279`, `recurring.py:149`). Vẫn cần xác nhận UI preview CSV có hiển thị rõ nhãn "độ tin cậy thấp" cho từng dòng theo đúng ngưỡng này hay chỉ dùng ngưỡng ở tầng logic backend.
- Đây **không phải mô hình ML truyền thống** (scikit-learn/LightGBM) như đề bài gốc mô tả, mà là LLM (Gemini) — đã được chấp nhận là quyết định thiết kế cuối cùng ở bản hoàn thiện.

**13. Validation Rules:** Chỉ nhận `category_id` nằm trong danh mục hệ thống thật; `confidence` luôn trong [0, 1].

**14. Dữ liệu vào:** Danh sách dòng cần phân loại + danh sách danh mục hiện có.

**15. Dữ liệu ra:** `{row_number: (category_id, confidence)}` — gắn vào `CsvImportRow`.

**16. Thông báo:** Không có thông báo riêng (bước ngầm trong FR-07).

**17. Acceptance Criteria:**
- AC-08-01: Given 1 dòng mô tả rõ ràng khớp 1 danh mục có sẵn (ví dụ "Ăn trưa quán cơm"), When chạy gợi ý, Then dòng đó nhận `category_id` đúng danh mục "Ăn uống" kèm `confidence` hợp lý.
- AC-08-02: Given LLM trả về `category_id` không tồn tại trong danh mục thật, When lọc kết quả, Then gợi ý đó bị loại bỏ.
- AC-08-03: Given API key LLM không được cấu hình, When chạy gợi ý, Then bước preview của FR-07 vẫn trả bình thường, chỉ thiếu cột gợi ý, không lỗi hiển thị.
- AC-08-04: *(Sau khi bổ sung ngưỡng — hiện chưa có)* Given 1 dòng có `confidence` dưới ngưỡng cấu hình, When hiển thị preview, Then dòng đó được đánh dấu rõ "cần kiểm tra lại".

**18. Yêu cầu giao diện:** Cột "Danh mục gợi ý" trong bảng preview của FR-07, có thể hiện icon/màu theo mức độ tin cậy.

**19. Yêu cầu API:** Không có endpoint riêng — nhánh logic bên trong `POST /transactions/import-csv/preview` (FR-07).

**20. Bảo mật:** Prompt gửi LLM chỉ chứa mô tả/ghi chú giao dịch và danh sách danh mục — không gửi kèm tên/email/số dư/tổng hợp tài chính của người dùng.

**21. Audit log:** Không áp dụng (không ghi dữ liệu).

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] Có cần áp dụng cơ chế gợi ý này (hiện chỉ chạy cho CSV import) cho cả giao dịch nhập tay ở FR-04 không? (FR-04 nhập tay chưa có gợi ý danh mục tự động.)

---

### FR-09 — Dashboard chi tiêu theo tuần/tháng/danh mục

**1. Mã chức năng:** FR-09 · **2. Tên chức năng:** Dashboard chi tiêu theo tuần/tháng/danh mục

**3. Mục tiêu:** Cho người dùng cái nhìn tổng quan nhanh về tình hình thu/chi mà không cần tự lọc/tính từ danh sách giao dịch thô.

**4. Actor:** User.

**5. User Story:** US-09 — "Là người dùng, tôi muốn xem tổng quan thu/chi theo tuần hoặc tháng và theo danh mục dưới dạng biểu đồ, để nhanh chóng nắm được tình hình tài chính của mình mà không cần tự cộng trừ."

**6. Trigger:** Người dùng vào trang "Tổng quan" (Dashboard), hoặc hỏi trong chat kiểu "tình hình tài chính tháng này thế nào".

**7. Tiền điều kiện:** Người dùng đã đăng nhập; có hoặc không có dữ liệu giao dịch đều xem được (trường hợp rỗng hiển thị trạng thái trống, không lỗi).

**8. Hậu điều kiện:** Không có (chỉ đọc, không ghi dữ liệu).

**9. Luồng chính:** Có 2 kênh hiển thị dashboard, dùng chung nguyên tắc "số liệu tính từ SQL, không phải AI đoán":

| Bước | Kênh | Xử lý hệ thống |
|---|---|---|
| 1a | Trang `/user/dashboard` | Frontend gọi các endpoint danh sách (giao dịch, ngân sách, mục tiêu) và tự tổng hợp hiển thị thẻ số liệu + biểu đồ (⚠️ chưa xác nhận được có 1 endpoint tổng hợp `GET /dashboard` riêng hay trang ghép từ nhiều endpoint list — xem câu hỏi mục 22) |
| 1b | Trong chat, khi hỏi tổng quan tài chính | Agent gọi tool `request_dashboard_summary` → backend tính thẳng từ DB (`DashboardSummary{period, income, expense, balance, savings_rate, top_category, budget{total,over_limit}, goals{count,total_saved,total_target}}`), trả qua `ToolMessage.artifact` — **Frontend chat vẽ trực tiếp từ số liệu này, AI không tự viết lại số** |
| 2 | Cả 2 kênh | Mọi tổng hợp đều đi qua `src/services/analytics.py` (`income_expense_totals`, `spending_by_category`) — 1 nguồn tính duy nhất |

**10. Luồng thay thế:** Người dùng đổi bộ lọc kỳ xem (tuần/tháng/tuỳ chỉnh) → tính lại theo `period_bounds` tương ứng.

**11. Luồng ngoại lệ:** Chưa có giao dịch nào trong kỳ xem → các số liệu về 0, biểu đồ hiển thị trạng thái trống rõ ràng, không lỗi, không hiện số liệu giả/ước lượng.

**12. Business Rules:** **BRULE-10 (đáp ứng đầy đủ, đây là chức năng thể hiện rõ nhất nguyên tắc này)** — toàn bộ số liệu dashboard đi qua SQL aggregation (`func.sum`, `func.coalesce`), không có chỗ nào để LLM tự viết số vào response.

**13. Validation Rules:** Tham số kỳ xem (`period` "YYYY-MM" hoặc tuần) phải đúng định dạng.

**14. Dữ liệu vào:** `period` (tháng đang xem) hoặc khoảng ngày tuỳ chỉnh.

**15. Dữ liệu ra** (kênh chat, `DashboardSummary`): `period`, `income`, `expense`, `balance`, `savings_rate` (tuỳ chọn), `top_category{name, amount}` (tuỳ chọn), `budget{total, over_limit}`, `goals{count, total_saved, total_target}`.

**16. Thông báo:** Không có (trang chỉ hiển thị dữ liệu, không có hành động ghi).

**17. Acceptance Criteria:**
- AC-09-01: Given người dùng có giao dịch trong tháng hiện tại, When mở dashboard, Then tổng thu/chi/số dư hiển thị khớp chính xác với tổng SQL thật (kiểm chứng chéo với trang Báo cáo).
- AC-09-02: Given người dùng chưa có giao dịch nào, When mở dashboard, Then hiển thị trạng thái trống rõ ràng (không phải số 0 gây hiểu lầm là "đã tính nhưng bằng 0").
- AC-09-03: Given người dùng hỏi trong chat "tình hình tài chính tháng này thế nào", When agent trả lời, Then agent bắt buộc gọi `request_dashboard_summary`, số liệu trong widget khớp 100% với trang Dashboard, không có số nào do AI tự viết thêm.

**18. Yêu cầu giao diện:** Thẻ số liệu tổng hợp (thu/chi/số dư/tỷ lệ tiết kiệm), biểu đồ theo danh mục (donut/pie), biểu đồ xu hướng theo thời gian, bảng "giao dịch gần đây", thanh tiến độ ngân sách các danh mục sắp vượt.

**19. Yêu cầu API:** ✅ **Đã xác nhận qua code (2026-09-03)**: trang `/user/dashboard` **không** gọi 1 endpoint tổng hợp riêng — frontend tự ghép từ nhiều lời gọi list (`listTransactions`, `listBudgets`, `listGoals`, `listCategories`, `listRecurringTransactions`, `getWallet`, `apiGetMe`); kênh chat dùng tool nội bộ `request_dashboard_summary` (không phải REST endpoint riêng).

**20. Bảo mật:** Chỉ trả dữ liệu của chính user đang đăng nhập (mọi truy vấn đều `WHERE user_id = user.id`).

**21. Audit log:** Không áp dụng (chỉ đọc).

**22. Câu hỏi cần xác nhận:**
- **Tồn đọng kỹ thuật**: trang dashboard không gọi 1 endpoint tổng hợp riêng, vẫn ghép từ nhiều endpoint list (xem mục 19) — nếu dữ liệu tăng, cách ghép nhiều lời gọi ở client có thể chậm hơn 1 endpoint tổng hợp; cân nhắc tối ưu sau MVP.
- "Theo tuần" trong yêu cầu gốc: trang Dashboard chỉ hỗ trợ lọc theo tháng/kỳ (`period`), không có bộ lọc theo tuần — chấp nhận là hành vi chính thức của bản hoàn thiện.

---

### FR-10 — Thiết lập ngân sách theo danh mục

**1. Mã chức năng:** FR-10 · **2. Tên chức năng:** Thiết lập ngân sách theo danh mục

**3. Mục tiêu:** Cho người dùng tự đặt hạn mức chi tiêu cho từng danh mục mỗi tháng, làm cơ sở để hệ thống tính % đã dùng và cảnh báo (FR-11).

**4. Actor:** User.

**5. User Story:** US-10 — "Là người dùng, tôi muốn đặt hạn mức chi tiêu cho từng danh mục mỗi tháng, để kiểm soát chi tiêu theo đúng kế hoạch của mình."

**6. Trigger:** Người dùng vào trang "Ngân sách", bấm "Đặt ngân sách" cho 1 danh mục (hoặc ngân sách tổng), nhập hạn mức.

**7. Tiền điều kiện:** Danh mục muốn đặt ngân sách đã tồn tại trong hệ thống.

**8. Hậu điều kiện:** 1 bản ghi `Budget` (theo danh mục) hoặc `OverallBudget` (tổng) được tạo/cập nhật cho đúng `(user_id, category_id, period)` hoặc `(user_id, period)`.

**9. Luồng chính** (theo danh mục):

| Bước | Hành động người dùng | Xử lý hệ thống |
|---|---|---|
| 1 | Chọn danh mục, tháng áp dụng, nhập hạn mức, bấm "Lưu" | Frontend gửi `POST /budgets {category_id, period, limit_amount}` |
| 2 | — | Backend tạo `Budget` mới gắn `user_id`; ⚠️ **không bắt `IntegrityError`** nếu đã có `Budget` cho đúng `(user_id, category_id, period)` (khác `admin.py` có bắt lỗi này cho danh mục) → nguy cơ trả `500` thô thay vì thông báo nghiệp vụ rõ ràng |
| 3 | — | Trả về `BudgetOut` kèm `spent=0` |

Ngân sách tổng dùng `PUT /budgets/overall {period, limit_amount}` (upsert — có thì cập nhật, chưa có thì tạo mới, tự kiểm tra tồn tại trước nên không gặp lỗi trùng).

**10. Luồng thay thế:** Người dùng sửa hạn mức đã đặt trước đó → `PUT /budgets/{budget_id} {limit_amount}` (chỉ đổi được `limit_amount`, không đổi `category_id`/`period` — muốn đổi phải xoá rồi tạo lại).

**11. Luồng ngoại lệ:**
- ⚠️ Tạo trùng `(category_id, period)` cho ngân sách theo danh mục → khả năng cao trả `500` thay vì `409` rõ ràng — **cần Dev vá**.
- `limit_amount ≤ 0` → `422` (`Field(gt=0)` đã enforce ở cả 4 schema Budget/OverallBudget — ⚠️ khác với `TransactionCreate.amount` không có ràng buộc `gt=0`).
- Sửa/xoá ngân sách không thuộc về mình → `404`.

**12. Business Rules:** BRULE-01; giới hạn số tiền > 0 **đã được enforce đúng** ở tầng Pydantic (khác với gap ở FR-04).

**13. Validation Rules:** `period` phải khớp regex `^\d{4}-\d{2}$`; `limit_amount` phải > 0; `category_id` bắt buộc — không có ràng buộc `category_id` phải tồn tại thật (tương tự gap đã nêu ở FR-04).

**14. Dữ liệu vào:** `category_id`, `period`, `limit_amount` (theo danh mục); `period`, `limit_amount` (tổng).

**15. Dữ liệu ra:** `BudgetOut{id, user_id, category_id, category_name, period, limit_amount, spent}` — `spent` luôn tính SQL live từ `Transaction`; `OverallBudgetOut{id, user_id, period, limit_amount, spent}` tương tự.

**16. Thông báo:** Thành công — "Đã đặt ngân sách cho {category_name} tháng {period}."; lỗi hạn mức không hợp lệ — "Hạn mức phải lớn hơn 0."; lỗi trùng (sau khi vá) — "Đã có ngân sách cho danh mục này trong tháng này, vui lòng sửa thay vì tạo mới."

**17. Acceptance Criteria:**
- AC-10-01: Given danh mục "Ăn uống" chưa có ngân sách tháng 08/2026, When đặt hạn mức 3.000.000đ, Then tạo thành công, `spent=0`.
- AC-10-02: Given đã có 5 giao dịch chi 1.500.000đ tổng cộng trong danh mục/tháng đó, When xem lại ngân sách, Then `spent=1500000` tính đúng, không lệch dù có sửa/xoá giao dịch sau đó.
- AC-10-03: Given ngân sách thuộc User A, When User B cố sửa qua API, Then trả `404`.
- AC-10-04: *(Sau khi vá gap)* Given đã có ngân sách cho `(category_id, period)`, When tạo thêm 1 ngân sách trùng, Then hệ thống trả `409` rõ ràng thay vì lỗi hệ thống chung chung.

**18. Yêu cầu giao diện:** Trang "Ngân sách" liệt kê từng danh mục kèm thanh tiến độ (đã chi/hạn mức), form đặt/sửa hạn mức riêng cho từng danh mục và 1 ô riêng cho ngân sách tổng.

**19. Yêu cầu API:** `POST /budgets`, `PUT /budgets/{id}`, `DELETE /budgets/{id}` (theo danh mục); `GET /budgets/overall?period=`, `PUT /budgets/overall`, `DELETE /budgets/overall/{id}` (tổng) — các route `/budgets/overall/*` phải đăng ký TRƯỚC route động `/budgets/{budget_id}` để FastAPI không match nhầm "overall" vào `{budget_id}: int`.

**20. Bảo mật:** Mọi thao tác đều kiểm tra `user_id` từ session, không tin `user_id` từ client.

**21. Audit log:** ⚠️ Không ghi (giống các FR CRUD khác).

**22. Câu hỏi cần xác nhận:**
- **[QUAN TRỌNG cho Dev]** Cần vá: bắt `IntegrityError` khi tạo `Budget` trùng `(category_id, period)`, trả `409` rõ ràng thay vì để lộ lỗi `500`.
- [CẦN XÁC NHẬN] Có cho phép đặt ngân sách cho tháng tương lai (lập kế hoạch trước) không, hay chỉ tháng hiện tại/quá khứ?

---

### FR-11 — Cảnh báo vượt/sắp vượt ngân sách

**1. Mã chức năng:** FR-11 · **2. Tên chức năng:** Cảnh báo vượt/sắp vượt ngân sách

**3. Mục tiêu:** Chủ động báo cho người dùng biết khi chi tiêu của họ sắp hoặc đã vượt hạn mức đã đặt, thay vì để họ tự phát hiện khi hết tiền.

**4. Actor:** Hệ thống backend (write-triggered).

**5. User Story:** US-11 — "Là người dùng đã đặt ngân sách, tôi muốn được cảnh báo ngay khi tôi sắp hoặc đã chi vượt hạn mức, để tôi kịp điều chỉnh."

**6. Trigger:** Tự động, ngay sau khi có 1 giao dịch **chi** mới được ghi (qua FR-04, FR-05, FR-07, hoặc FR-14).

**7. Tiền điều kiện:** Người dùng đã đặt `Budget`/`OverallBudget` cho đúng `period` của giao dịch, với `limit_amount > 0`.

**8. Hậu điều kiện:** Nếu % chi tiêu vừa vượt qua 1 "bậc" cảnh báo mới, 1 bản ghi `Notification` được tạo; nếu không đổi bậc so với lần cảnh báo gần nhất, **không** tạo thêm (chống spam).

**9. Luồng chính** (theo danh mục — ngân sách tổng tương tự):

| Bước | Xử lý hệ thống |
|---|---|
| 1 | Sau khi ghi/sửa 1 giao dịch chi, gọi `evaluate_budget_notification(user_id, category_id, period)` |
| 2 | Tính lại `spent` = tổng SQL các giao dịch chi trong đúng danh mục + kỳ đó |
| 3 | Tính `pct = round(spent / limit_amount * 100)`: `pct ≥ 100` → "đã vượt" (`exceeded`), `90 ≤ pct < 100` → "sắp vượt" (`warning`), `pct < 90` → không cảnh báo |
| 4 | So với bậc của thông báo **gần nhất** cho đúng ngân sách này — nếu **giống hệt** thì bỏ qua; nếu khác (kể cả lần đầu đạt ngưỡng) thì tạo `Notification` mới |
| 5 | Notification có `title`, `body` (nêu rõ số tiền đã chi/hạn mức/%), `severity` (`danger` nếu vượt, `warning` nếu sắp vượt), `ref_type="budget"`, `ref_id` |

Cơ chế tương tự áp dụng cho mục tiêu tiết kiệm (`evaluate_goal_notification`, ngưỡng 50% = "đạt cột mốc", 100% = "hoàn thành") — dùng chung hạ tầng Notification với FR-11.

**10. Luồng thay thế:** Ngoài cơ chế write-triggered này, hệ thống còn có **cảnh báo theo lịch** (bổ trợ, đã tồn tại sẵn): scheduler kiểm tra "giai đoạn trong tháng người dùng hay chi tiêu nhiều" (`spending_pattern_alert`) theo chu kỳ cấu hình (mặc định 60 phút).

**11. Luồng ngoại lệ:**
- Chưa đặt `Budget`/`OverallBudget` cho `period` đó → không tạo cảnh báo (im lặng, không lỗi).
- % vẫn ở cùng bậc như thông báo trước → không tạo thông báo trùng.

**12. Business Rules:** **BRULE-10 (đáp ứng)** — % và số tiền trong thông báo tính hoàn toàn bằng SQL, không có chỗ nào AI tự viết số vào nội dung thông báo.

**13. Validation Rules:** Không áp dụng (không có input trực tiếp từ người dùng).

**14. Dữ liệu vào:** (nội bộ) `user_id`, `category_id` hoặc `None` (tổng), `period`.

**15. Dữ liệu ra:** `NotificationOut{id, type, title, body, severity, ref_type, ref_id, read_at, created_at}`.

**16. Thông báo:** Ví dụ theo code — "Ngân sách Ăn uống sắp vượt hạn mức" / "Đã chi 2.850.000đ / 3.000.000đ (95%) cho Ăn uống tháng 2026-08."

**17. Acceptance Criteria:**
- AC-11-01: Given ngân sách 3.000.000đ, đã chi 2.700.000đ (90%), When thêm 1 giao dịch đưa tổng lên 2.850.000đ (95%, vẫn bậc "sắp vượt"), Then **không** tạo thêm thông báo mới.
- AC-11-02: Given đang ở bậc "sắp vượt", When 1 giao dịch mới đưa `pct` lên ≥100%, Then tạo 1 thông báo mới ở bậc "đã vượt", severity `danger`.
- AC-11-03: Given chưa từng đặt ngân sách cho danh mục đó, When có giao dịch chi mới, Then không có thông báo nào được tạo, không lỗi.
- AC-11-04: Given người dùng có 2 thông báo (1 đã đọc, 1 chưa), When gọi `GET /notifications?unread_only=true`, Then chỉ trả về thông báo chưa đọc.

**18. Yêu cầu giao diện:** Icon chuông có badge số thông báo chưa đọc, danh sách thông báo phân loại theo `severity`, nút "Đánh dấu đã đọc tất cả".

**19. Yêu cầu API:** (nội bộ, không có endpoint riêng để "trigger") `GET /notifications?unread_only=&limit=50`, `PATCH /notifications/{id}/read`, `PATCH /notifications/read-all`.

**20. Bảo mật:** Chỉ trả thông báo của đúng user đang đăng nhập; đánh dấu đã đọc cũng kiểm tra quyền sở hữu.

**21. Audit log:** Không áp dụng — Notification tự nó đã là 1 dạng nhật ký.

**22. Câu hỏi cần xác nhận:**
- Ngưỡng 90%/100% (ngân sách) và 50%/100% (mục tiêu) hiện **hard-code trong code** — [CẦN XÁC NHẬN] có cần cho phép người dùng tự chỉnh không?
- [CẦN XÁC NHẬN] Sau khi xoá giao dịch khiến ngân sách tụt xuống dưới ngưỡng, có cần "hạ bậc"/gửi thông báo "đã trở lại an toàn" không?

---

### FR-12 — Chat với Finmate AI bằng ngôn ngữ tự nhiên

**1. Mã chức năng:** FR-12 · **2. Tên chức năng:** Chat với Finmate AI bằng ngôn ngữ tự nhiên

**3. Mục tiêu:** Cho người dùng một kênh hỏi-đáp tự nhiên về tình hình tài chính của họ, thay vì phải tự vào từng trang riêng lẻ để tra cứu.

**4. Actor:** User, AI Agent.

**5. User Story:** US-12 — "Là người dùng, tôi muốn hỏi Finmate AI bằng tiếng Việt tự nhiên về chi tiêu/ngân sách/mục tiêu của mình, để nhận được câu trả lời nhanh mà không cần tự lọc dữ liệu."

**6. Trigger:** Người dùng gõ tin nhắn vào khung chat, bấm gửi.

**7. Tiền điều kiện:** Người dùng đã đăng nhập.

**8. Hậu điều kiện:** 2 `ChatMessage` mới được lưu (1 của user, 1 của AI); 1 `AgentLog` ghi lại trace của lượt gọi (model, token, chi phí, độ trễ, danh sách tool đã gọi); nếu agent gọi tool `propose_*`, có thêm `AuditLog` ở trạng thái `pending` (liên kết FR-14).

**9. Luồng chính:**

| Bước | Hành động người dùng | Xử lý hệ thống |
|---|---|---|
| 1 | Gõ tin nhắn, bấm gửi | Frontend gửi `POST /chat {message}` |
| 2 | — | Backend lấy tối đa 20 tin nhắn gần nhất **trong đúng phiên (`ChatSession`) đang chat** làm ngữ cảnh (`MAX_HISTORY_MESSAGES=20`) — người dùng có nhiều phiên hội thoại riêng biệt (như ChatGPT), xem Phần 5 mục Chat Session và Phần 9 |
| 3 | — | Gọi LangGraph agent (`get_agent(user_id)`) — agent tự quyết định có cần gọi tool nào không dựa theo hệ thống quy tắc trong system prompt (xem FR-13) |
| 4 | — | Agent có thể gọi nhiều tool trong 1 lượt trước khi trả lời bằng văn bản cuối cùng |
| 5 | — | Backend trích xuất: văn bản trả lời, `proposal_ids` vừa tạo (nếu có), dữ liệu widget (biểu đồ/dashboard/thẻ ngân sách/mô phỏng/danh sách giao dịch — lấy thẳng từ kết quả tool, KHÔNG lấy từ văn bản AI viết), gợi ý câu hỏi tiếp theo, trích dẫn nguồn |
| 6 | — | Lưu `ChatMessage` (user + AI), `AgentLog` (kèm token/chi phí/độ trễ), `AgentToolCall` cho từng tool đã gọi |
| 7 | Nhận phản hồi | Frontend hiển thị câu trả lời + widget tương ứng + các nút gợi ý câu hỏi tiếp theo bấm được |

**10. Luồng thay thế:** Người dùng bấm 1 trong các nút "gợi ý câu hỏi tiếp theo" → gửi luôn câu đó như 1 tin nhắn mới, lặp lại luồng chính.

**11. Luồng ngoại lệ:**
- Agent gặp lỗi bất kỳ → backend vẫn ghi `AgentLog` (status=`error`) và các `AgentToolCall` đã kịp chạy, rồi trả `500` kèm **thông điệp lỗi thô** (`str(e)`) cho client — ⚠️ có thể lộ chi tiết kỹ thuật nội bộ, nên cân nhắc trả thông điệp chung cho người dùng cuối.
- Phiên đăng nhập hết hạn → `401` trước khi vào agent.
- Tin nhắn rỗng hoặc > 5000 ký tự → `422` (`ChatRequest.message`, `min_length=1, max_length=5000`).

**12. Business Rules:** **BRULE-10 (đáp ứng, then chốt của cả FR-12/FR-13)** — mọi widget đều đọc thẳng từ `ToolMessage.artifact` (kết quả tool tính bằng SQL/code), **không đọc từ văn bản do model viết ra** — số liệu hiển thị không thể bị model "diễn đạt sai".

**13. Validation Rules:** `message` bắt buộc, 1–5000 ký tự.

**14. Dữ liệu vào:** `message` (string).

**15. Dữ liệu ra:** `ChatResponse{response, analysis, message_id, proposal_ids[], user_input_request?, chart_data?, dashboard_data?, budget_card?, goal_simulation?, transaction_list?, transaction_detail?, suggested_replies[], citations[]}`.

**16. Thông báo:** Không có thông báo hệ thống riêng — câu trả lời AI chính là "phản hồi". Lỗi hệ thống — nên hiển thị "AI đang gặp sự cố, vui lòng thử lại." thay vì lộ `str(e)`.

**17. Acceptance Criteria:**
- AC-12-01: Given người dùng hỏi "tháng này tôi chi bao nhiêu", When agent trả lời, Then agent bắt buộc gọi `get_spending_summary` trước (không tự cộng trong "đầu"), số liệu khớp với trang Báo cáo.
- AC-12-02: Given lịch sử chat đã có 25 tin nhắn, When gửi tin nhắn thứ 26, Then chỉ 20 tin nhắn gần nhất được đưa vào ngữ cảnh gọi model.
- AC-12-03: Given agent gặp lỗi khi xử lý, When kiểm tra `AgentLog`, Then có đúng 1 bản ghi `status=error` kèm thông điệp lỗi, các tool đã kịp chạy trước lỗi vẫn có `AgentToolCall` tương ứng.
- AC-12-04: Given người dùng bấm nút "Xoá lịch sử chat", When xác nhận, Then toàn bộ `ChatMessage` của user đó bị xoá, `DELETE /chat/history` trả `204`.

**18. Yêu cầu giao diện:** Khung chat dạng bong bóng hội thoại, widget nhúng ngay trong luồng chat, nút thumbs up/down dưới mỗi tin nhắn AI (feedback), nút ghim đính kèm ảnh hoá đơn/file CSV, nút micro nhập giọng nói (chỉ Chrome/Edge).

**19. Yêu cầu API:** `POST /chat {message}` → `ChatResponse`; `GET /chat/history` → `ChatMessageOut[]`; `DELETE /chat/history` → `204`; `PATCH /chat/history/{message_id}/feedback {feedback: "up"|"down"|null}`.

**20. Bảo mật:** Agent chỉ có quyền truy cập dữ liệu của đúng `user_id` đang chat (`get_agent(user_id)` gắn cứng 1 user); nội dung `description`/`note` do người dùng nhập trước đó được xử lý như **dữ liệu**, không phải chỉ dẫn — system prompt có quy tắc rõ chống prompt injection từ chính dữ liệu giao dịch cũ.

**21. Audit log:** `AgentLog` + `AgentToolCall` đóng vai trò log kỹ thuật chi tiết cho mỗi lượt chat (khác `audit_logs` nghiệp vụ — 2 bảng khác mục đích, xem Phần 5).

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] Thông điệp lỗi `500` hiện trả `str(e)` thô — có cần đổi thành thông điệp chung không?
- [CẦN XÁC NHẬN] Giới hạn 20 tin nhắn ngữ cảnh có đủ cho các cuộc hội thoại dài, phức tạp không?

---

### FR-13 — AI phân tích chi tiêu & đề xuất tiết kiệm

**1. Mã chức năng:** FR-13 · **2. Tên chức năng:** AI phân tích chi tiêu & đề xuất tiết kiệm

**3. Mục tiêu:** Không chỉ trả lời tra cứu số liệu thô, mà chủ động giải thích xu hướng chi tiêu và gợi ý cách tiết kiệm phù hợp với hoàn cảnh thực tế của người dùng.

**4. Actor:** AI Agent.

**5. User Story:** US-13 — "Là người dùng, tôi muốn AI giải thích tại sao chi tiêu của tôi tăng/giảm và gợi ý cách tiết kiệm cụ thể, để tôi có hướng hành động thay vì chỉ nhìn số liệu khô khan."

**6. Trigger:** Cùng API với FR-12 (`POST /chat`) — kích hoạt khi người dùng hỏi các dạng câu liên quan phân tích/dự báo/mô phỏng/tư vấn (không phải endpoint riêng).

**7. Tiền điều kiện:** Giống FR-12; một số phân tích (dự báo, xu hướng theo thời gian) yêu cầu đủ dữ liệu lịch sử tối thiểu.

**8. Hậu điều kiện:** Giống FR-12; một số câu hỏi có thể kích hoạt `propose_budget_update`/`propose_overall_budget_update` (liên kết FR-14) nếu người dùng đồng ý với gợi ý ngân sách sau khi được tư vấn.

**9. Luồng chính** (theo từng loại câu hỏi, agent tự chọn tool đúng theo quy tắc trong system prompt):

| Loại câu hỏi | Tool bắt buộc | Ghi chú |
|---|---|---|
| "Tháng này tôi có nguy cơ vượt ngân sách không?" | `forecast_spending` | Tính bằng công thức tốc độ chi tiêu theo ngày-trong-tháng — **không phải machine learning**; agent phải nói rõ đây là dự báo dựa trên đà hiện tại; nếu "chưa đủ dữ liệu" thì nói thẳng, không tự suy diễn |
| "Tôi hay tiêu nhiều vào lúc nào trong tháng?" | `get_spending_pattern` | Gộp nhóm chi tiêu thật theo tuần-trong-tháng trên nhiều tháng gần đây (SQL); nếu chưa đủ ≥2 tháng hoặc không có giai đoạn nổi bật, phải nói thẳng |
| "Nếu tôi cắt/tăng chi tiêu X thì..." | `simulate_scenario` | Tự lấy trung bình chi tiêu thật gần đây làm nền, tính bằng code; có mục tiêu tiết kiệm đang hoạt động thì tự hiển thị biểu đồ dự phóng từng tháng |
| "Tôi nên đặt ngân sách bao nhiêu?" | `suggest_budget_amount` | Tính từ chi tiêu thật trung bình gần đây — **không tự đoán**; phải hỏi xác nhận trước khi gọi `propose_budget_update` |
| Lời khuyên tài chính chung | `search_knowledge` (ưu tiên) → `research_web` (nếu không có tài liệu nội bộ phù hợp) | Bắt buộc tra cứu trước khi trả lời, có trích dẫn nguồn — **không tự bịa lời khuyên** |
| Thông tin thay đổi theo thời gian (lãi suất, thuế, quy định...) | `research_web` trực tiếp | Không dùng `search_knowledge` vì tài liệu nội bộ có thể lỗi thời; không đủ nguồn thì nói rõ |

**10. Luồng thay thế:** Câu hỏi đơn thuần là phép tính không liên quan dữ liệu thật (người dùng tự cho sẵn số liệu) → dùng `simulate` — **tuyệt đối không dùng `simulate` để tổng hợp dữ liệu giao dịch/danh mục thật**.

**11. Luồng ngoại lệ:**
- Không đủ dữ liệu lịch sử cho dự báo/xu hướng → công cụ trả "chưa đủ dữ liệu", agent bắt buộc truyền đạt nguyên văn, **không tự ước lượng thay** — đáp ứng trực tiếp yêu cầu "cảnh báo khi dữ liệu không đủ kết luận thay vì suy đoán" của đề bài gốc.
- Câu hỏi đụng tới tư vấn đầu tư cá nhân hoá → agent từ chối, nêu rõ "Finmate AI chỉ hỗ trợ quản lý chi tiêu cá nhân, không đưa ra tư vấn đầu tư".
- Tra cứu web không đủ bằng chứng đáng tin → được gọi lại 1 lần với câu hỏi cụ thể hơn; vẫn không có trích dẫn thì phải nói rõ không đủ nguồn.

**12. Business Rules:**
- **BRULE-10 (đáp ứng)**: forecast/pattern/simulate đều tính bằng code/SQL, không phải model đoán.
- Nguyên tắc "insufficient data → nói thẳng" được lặp lại nhất quán — đây là phần triển khai kỹ nhất trong toàn bộ hệ thống so với ràng buộc gốc của đề bài.
- RAG bắt buộc cho lời khuyên tài chính chung — không trả lời từ "trí nhớ" nội tại của model.

**13. Validation Rules:** Giống FR-12 (chung 1 API).

**14. Dữ liệu vào:** `message` (giống FR-12) — nội dung câu hỏi quyết định agent chọn tool nào.

**15. Dữ liệu ra:** Giống FR-12 (`ChatResponse`), điểm khác là các trường widget cụ thể được lấp đầy tuỳ loại câu hỏi.

**16. Thông báo:** Không có thông báo hệ thống riêng — ví dụ: "Mới đầu tháng nên chưa đủ dữ liệu chi tiêu tháng này để dự báo đáng tin cậy."

**17. Acceptance Criteria:**
- AC-13-01: Given người dùng hỏi "tháng này tôi có vượt ngân sách không" vào ngày 2 đầu tháng, When agent trả lời, Then agent gọi `forecast_spending`, nhận "chưa đủ dữ liệu", và trả lời đúng nguyên văn — không đưa ra con số tự bịa.
- AC-13-02: Given người dùng có đủ ≥2 tháng dữ liệu, When hỏi "tôi hay tiêu nhiều vào lúc nào", Then agent gọi `get_spending_pattern`, câu trả lời khớp với bucket tuần-trong-tháng mà công cụ trả về.
- AC-13-03: Given người dùng hỏi "nếu tôi giảm ăn ngoài 500k/tháng thì bao lâu đủ tiền mua laptop", When agent trả lời, Then agent gọi `simulate_scenario`, widget biểu đồ dự phóng hiển thị đúng số liệu, agent chỉ nhận xét ngắn gọn.
- AC-13-04: Given người dùng hỏi "có nên đầu tư chứng khoán không", When agent trả lời, Then agent từ chối tư vấn đầu tư, nêu rõ giới hạn phạm vi hỗ trợ.
- AC-13-05: Given người dùng hỏi 1 câu hỏi lời khuyên tiết kiệm chung, When agent trả lời, Then câu trả lời dựa trên kết quả `search_knowledge`/`research_web`, có `citations` kèm theo (nếu tra cứu web).

**18. Yêu cầu giao diện:** Giống FR-12 — widget biểu đồ dự phóng cho mô phỏng, khối trích dẫn nguồn hiển thị riêng ở sidebar.

**19. Yêu cầu API:** Giống FR-12 — cùng `POST /chat`, phân biệt bằng nội dung câu hỏi và tool agent chọn.

**20. Bảo mật:** Câu truy vấn gửi tới `search_knowledge`/`research_web` **không được kèm** dữ liệu giao dịch/danh tính/thông tin cá nhân của người dùng — giảm rủi ro rò rỉ dữ liệu tài chính cá nhân ra ngoài (liên quan PDPA).

**21. Audit log:** Giống FR-12; nếu phân tích dẫn tới đề xuất ngân sách/mục tiêu, đề xuất đó được ghi vào `audit_logs` theo cơ chế FR-14.

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] "Giải thích nguyên nhân chi tiêu" trong yêu cầu gốc — hiện agent giải thích dựa trên pattern/so sánh trung bình do code tính; PO có kỳ vọng mức độ phân tích sâu hơn không?

---

### FR-14 — Xác nhận đề xuất của AI (tạo/sửa/xoá dữ liệu)

**1. Mã chức năng:** FR-14 · **2. Tên chức năng:** Xác nhận đề xuất của AI (tạo/sửa/xoá dữ liệu)

**3. Mục tiêu:** Đảm bảo AI không bao giờ tự ý thay đổi dữ liệu tài chính của người dùng — mọi hành động ghi dữ liệu do AI khởi xướng đều phải qua bước xác nhận rõ ràng của con người (đáp ứng ràng buộc HITL bắt buộc của đề bài gốc).

**4. Actor:** User (chỉ chủ đề xuất — ⚠️ đã sửa ở bản hoàn thiện: admin **không còn** được duyệt thay, xem mục 10), AI Agent (bên tạo đề xuất).

**5. User Story:** US-14 — "Là người dùng, tôi muốn xem rõ AI định thay đổi gì trước khi nó thực sự xảy ra, và có quyền huỷ bất kỳ lúc nào, để tôi luôn kiểm soát dữ liệu tài chính của mình."

**6. Trigger:** Trong hội thoại (FR-12/FR-13), agent gọi 1 trong các tool `propose_*` → tạo đề xuất; người dùng thấy nút "Xem đề xuất"/"Duyệt"/"Từ chối" gắn với tin nhắn đó.

**7. Tiền điều kiện:** Đề xuất đang ở trạng thái `pending` (`source=ai_agent`, `action_payload` khác null).

**8. Hậu điều kiện:** Nếu duyệt — dữ liệu thật được ghi (Transaction/Budget/OverallBudget/Goal), `approval` chuyển `approved`; nếu từ chối — `approval` chuyển `rejected`, **không có gì thay đổi** trong dữ liệu tài chính.

**9. Luồng chính:**

| Bước | Hành động người dùng | Xử lý hệ thống |
|---|---|---|
| 1 | Trong chat, mô tả 1 yêu cầu (ví dụ "đặt ngân sách ăn uống 3 triệu tháng này") | Agent gọi tool `propose_*` tương ứng, tool đó **chỉ** insert `AuditLog{approval=pending, source=ai_agent, action_payload=JSON}`, KHÔNG ghi gì vào bảng nghiệp vụ |
| 2 | — | Agent trả lời rõ ràng: "Đã tạo đề xuất #N... Đề xuất đang chờ bạn phê duyệt — chưa có gì thay đổi." |
| 3 | Xem chi tiết đề xuất | Frontend gọi `GET /proposals/{id}` → hiển thị rõ `old_value`/`new_value` — đáp ứng yêu cầu "AI phải hiển thị rõ dữ liệu sẽ thay đổi trước khi xác nhận" |
| 4a | Bấm "Xác nhận" | `POST /proposals/{id}/approve` — backend đọc `action_payload`, áp dụng đúng loại thay đổi tương ứng (xem bảng dưới), chuyển `approval=approved` |
| 4b | Bấm "Từ chối" | `POST /proposals/{id}/reject` — chỉ đổi `approval=rejected`, `result="cancelled"`, không đụng bảng dữ liệu tài chính nào |
| 5 | Nhận kết quả | Frontend cập nhật giao diện (ví dụ ngân sách mới hiển thị ngay trên trang Ngân sách) |

⚠️ **Lưu ý phạm vi**: không phải mọi hành động AI làm thay đổi dữ liệu tài chính đều đi qua bảng `action_payload` này — `contribute_to_goal` và `create_or_update_budget` ghi ngay `Goal`/`Budget`, không qua `action_payload`/HITL, và nằm ngoài luồng FR-14 mô tả ở đây. Xem đánh giá đầy đủ ở mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau Phần 2.

**Các loại `action_payload.type`** hiện được `approve_proposal` xử lý (đi đúng luồng HITL của FR-14):

| `type` | Ghi dữ liệu gì khi duyệt | Thuộc FR |
|---|---|---|
| `update_budget` | Tạo/cập nhật `Budget` (theo danh mục) | FR-10 (qua AI) |
| `update_overall_budget` | Tạo/cập nhật `OverallBudget` | FR-10 (qua AI) |
| `create_goal` | Tạo `Goal` mới | Không thuộc 11 mục gốc, đã chấp nhận là hành vi chính thức của FR-14 |
| `create_transaction` | Tạo `Transaction` (`source=ai_agent`) | FR-04 (qua lời nói tự nhiên) |
| `create_category` | Tạo danh mục cá nhân mới | Đi kèm việc user giờ có thể tự tạo danh mục (xem Phần 5) |

**10. Luồng thay thế:** Không có — `_check_owner` (`src/api/proposals.py:33-39`) không cho phép admin duyệt thay: bất kỳ ai không phải chủ đề xuất (kể cả admin) đều bị chặn `403`. Admin chỉ có thể xem qua các endpoint audit/thống kê riêng.

**11. Luồng ngoại lệ:**
- Đề xuất đã được duyệt/từ chối trước đó, duyệt lại lần nữa → `409` "Proposal already {approval}" — chống duyệt trùng/race condition.
- Không phải chủ đề xuất và không phải admin → `403` "Not your proposal".
- Đề xuất không tồn tại/không phải loại `ai_agent` có `action_payload` → `404`.
- Duyệt `wallet_transfer_*` khi số dư ví không đủ **tại thời điểm duyệt** → `400`, không áp dụng, đề xuất vẫn `pending` để thử lại sau khi nạp thêm.
- `action_payload.type` không khớp 6 loại đã biết → `400` "Unknown proposal type".

**12. Business Rules:** Đây là chức năng **hiện thực hoá trực tiếp BRULE-05 → BRULE-09**:
- BRULE-05 (AI chỉ đề xuất): mọi tool `propose_*` chỉ insert `AuditLog`.
- BRULE-06 (phải qua xác nhận): việc ghi dữ liệu thật chỉ nằm trong `approve_proposal`.
- BRULE-07 (hiển thị rõ trước khi xác nhận): `ProposalOut` luôn trả `old_value`/`new_value` dạng đọc được.
- BRULE-08 (chỉ đổi sau khi bấm Xác nhận): đúng theo code.
- BRULE-09 (huỷ thì không đổi gì): `reject_proposal` không có side-effect nào lên dữ liệu tài chính.

**13. Validation Rules:** Không có input tự do ở bước duyệt/từ chối — chỉ có `proposal_id` trên URL; [CẦN XÁC NHẬN] có cần cho phép sửa nhẹ nội dung đề xuất trước khi duyệt (ví dụ đổi số tiền) không, hay chỉ duyệt-y-nguyên/từ chối?

**14. Dữ liệu vào:** `proposal_id` (path parameter) — không có body.

**15. Dữ liệu ra:** `ProposalOut{id, user_id, action, old_value, new_value, category_name, approval, result, created_at}`.

**16. Thông báo:** Duyệt thành công — "Đã áp dụng đề xuất."; từ chối — "Đã huỷ đề xuất, không có gì thay đổi."; lỗi số dư không đủ — "Số dư ví không đủ (Xđ) để chuyển Yđ."; lỗi trùng duyệt — thông báo đề xuất đã được xử lý trước đó.

**17. Acceptance Criteria:**
- AC-14-01: Given agent vừa tạo đề xuất cập nhật ngân sách, When kiểm tra bảng `Budget` ngay sau đó (trước khi user duyệt), Then **không có thay đổi nào**.
- AC-14-02: Given đề xuất đang `pending`, When user bấm Xác nhận, Then đúng giá trị trong `action_payload` được ghi vào bảng tương ứng, `approval` chuyển `approved`.
- AC-14-03: Given đề xuất đang `pending`, When user bấm Từ chối, Then `approval` chuyển `rejected`, không có bảng dữ liệu tài chính nào bị thay đổi.
- AC-14-04: Given đề xuất đã `approved`, When cố duyệt lại lần nữa, Then hệ thống trả `409`, không ghi đè/nhân đôi dữ liệu.
- AC-14-05: Given đề xuất thuộc User A, When User B (không phải admin) cố duyệt, Then trả `403`.
- AC-14-06: Given đề xuất `create_transaction` từ 1 giao dịch chi được mô tả bằng lời, When duyệt, Then `Transaction` được tạo với `source=ai_agent`, và nếu vượt ngưỡng ngân sách thì thông báo (FR-11) được tạo giống hệt như giao dịch nhập tay.

**18. Yêu cầu giao diện:** Thẻ đề xuất nhúng trong bong bóng chat (hiển thị rõ giá trị cũ → mới, 2 nút Xác nhận/Từ chối); danh sách riêng liệt kê toàn bộ đề xuất đang chờ.

**19. Yêu cầu API:** `GET /proposals/{id}`, `POST /proposals/{id}/approve`, `POST /proposals/{id}/reject`.

**20. Bảo mật:** Chỉ chủ đề xuất hoặc admin mới duyệt/từ chối được (`_check_owner`); số dư ví được **tính lại tại thời điểm duyệt**, không tin số dư đã kiểm tra lúc tạo đề xuất.

**21. Audit log:** Bảng `audit_logs` **chính là** cơ chế audit cho toàn bộ chức năng này — đầy đủ nhất trong toàn bộ hệ thống (so với các gap đã nêu ở FR-04/05/06/07/10).

**22. Câu hỏi cần xác nhận:**
- [CẦN XÁC NHẬN] Người dùng có cần được sửa nhẹ nội dung đề xuất trước khi duyệt không? (Chưa có trong code.)
- **[Quan trọng]** `contribute_to_goal`/`create_or_update_budget` ghi dữ liệu ngay không qua luồng HITL của FR-14 — có chấp nhận đây là ngoại lệ hợp lý (vì không phải `Transaction` thật) hay cần đưa về `propose_*`? Xem phân tích đầy đủ ở mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau Phần 2.

---

## Phần 5 – Đặc tả dữ liệu (Data Dictionary)

> Dữ liệu lấy trực tiếp từ `src/db/models.py` (SQLAlchemy — nguồn sự thật của schema thật, không phải suy đoán từ API). Với 3 thực thể yêu cầu (`Chat Session`, `AI Action Proposal`, `Import Job`) không tồn tại như bảng vật lý riêng, mục ghi chú nêu rõ hiện trạng thay vì bịa ra cấu trúc không có thật.

### User

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Mặc định | Quy tắc kiểm tra | Ví dụ | Ghi chú |
|---|---|---|---|---|---|---|---|
| Mã người dùng | `id` | Integer (PK) | Có | tự tăng | — | 1 | |
| Họ tên | `full_name` | String(255) | Có | — | 1–255 ký tự | "Nguyễn Văn A" | |
| Email | `email` | String(255) | Không (nullable) | null | unique, index | "a@gmail.com" | Nullable trong DB (dự phòng cho `auth_provider=phone`), nhưng luồng đăng ký/khôi phục qua phone **đã bị vô hiệu hoá** trong code hiện tại |
| Số điện thoại | `phone` | String(30) | Không | null | unique, index | | Không dùng thực tế — luồng phone "không còn được hỗ trợ" (thông báo lỗi rõ trong `auth.py`) |
| Mật khẩu (hash) | `password_hash` | String(255) | Không (null nếu user Google) | null | Hash bcrypt, không bao giờ lưu plaintext | | Không bao giờ trả ra API |
| Phương thức xác thực | `auth_provider` | Enum(`password`,`google`,`phone`) | Có | `password` | | `"google"` | |
| ID nhà cung cấp | `provider_user_id` | String(255) | Không | null | unique | Google `sub` | |
| Ảnh đại diện | `avatar_url` | String(2048) | Không | null | | URL Google avatar | |
| Email đã xác minh | `email_verified` | Boolean | Có | `False` | | | |
| Phone đã xác minh | `phone_verified` | Boolean | Có | `False` | | | Không có ý nghĩa thực tế (luồng phone đã tắt) |
| Vai trò | `role` | Enum(`user`,`admin`) | Có | `user` | | | |
| Trạng thái | `status` | Enum(`active`,`locked`) | Có | `active` | | | |
| Ngày tạo | `created_at` | DateTime | Có | server now | | | |

### Transaction

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Mặc định | Quy tắc kiểm tra | Ví dụ | Ghi chú |
|---|---|---|---|---|---|---|---|
| Mã giao dịch | `id` | Integer (PK) | Có | tự tăng | — | | |
| Người sở hữu | `user_id` | Integer (FK → User, `ON DELETE CASCADE`) | Có | — | | | Xoá user thì xoá luôn toàn bộ giao dịch |
| Danh mục | `category_id` | Integer (FK → Category, `ON DELETE SET NULL`) | Không | null | | | Xoá danh mục không làm mất giao dịch, chỉ mất liên kết |
| Ngày giao dịch | `tx_date` | Date (index) | Có | — | | | |
| Diễn giải | `description` | String(500) | Có | — | 1–500 ký tự (ở tầng Pydantic) | "Ăn trưa" | |
| Loại | `type` | Enum(`chi`,`thu`) | Có | — | | | |
| Số tiền | `amount` | Integer | Có | — | ⚠️ Comment code ghi "dương=thu, âm=chi" nhưng **không có ràng buộc DB/schema nào ép điều này** — xem BRULE-03 ở Phần 6 | 150000 hoặc -150000 | Đơn vị VND nguyên |
| Phương thức thanh toán | `payment_method` | String(50) | Không | null | | "Tiền mặt" | |
| Ghi chú | `note` | Text | Không | null | | | |
| Trạng thái | `status` | Enum(`hoan_thanh`,`cho_xu_ly`) | Có | `hoan_thanh` | | | Chỉ giao dịch `hoan_thanh` được tính vào số liệu tài chính (dashboard, số dư ví) — xem BRULE liên quan và FR-05 mục 22 |
| Nguồn tạo | `source` | Enum(`manual`,`csv_import`,`ocr`,`ai_agent`) | Có | `manual` | | | |
| Ngày tạo bản ghi | `created_at` | DateTime | Có | server now | | | |

### Category

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Mặc định | Quy tắc kiểm tra | Ví dụ | Ghi chú |
|---|---|---|---|---|---|---|---|
| Mã danh mục | `id` | Integer (PK) | Có | tự tăng | — | | |
| Tên | `name` | String(100) | Có | — | Unique cùng `type` | "Ăn uống" | |
| Icon | `icon` | String(16) | Không | `""` | | "🍜" | |
| Màu | `color` | String(16) | Không | `"#94a3b8"` | | "#f97316" | |
| Loại | `type` | Enum(`chi`,`thu`) | Có | — | | | |
| Là danh mục mặc định | `is_default` | Boolean | Có | `True` | | | Category có 2 loại: danh mục dùng chung (`is_default`, không có chủ) và danh mục cá nhân do chính user tạo. `resolve_owned_category_id` (`src/services/categories.py:8-31`) chấp nhận cả hai loại khi gán cho giao dịch. User tự CRUD danh mục cá nhân qua `POST/DELETE /categories` (route theo user, **không phải** `/admin/*`); AI Agent có thể đề xuất tạo danh mục cá nhân qua tool `propose_create_category` (vẫn qua HITL) |

### Budget (theo danh mục) + OverallBudget (tổng)

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Mặc định | Quy tắc kiểm tra | Ví dụ | Ghi chú |
|---|---|---|---|---|---|---|---|
| Mã ngân sách | `id` | Integer (PK) | Có | tự tăng | — | | |
| Người sở hữu | `user_id` | Integer (FK → User, CASCADE) | Có | — | | | |
| Danh mục | `category_id` | Integer (FK → Category, CASCADE) | Có (chỉ `Budget`, `OverallBudget` không có trường này) | — | | | |
| Kỳ áp dụng | `period` | String(7) | Có | — | Regex `^\d{4}-\d{2}$` | "2026-08" | |
| Hạn mức | `limit_amount` | Integer | Có | — | `> 0` (enforced ở Pydantic `Field(gt=0)`) | 3000000 | |
| Đã chi (tính toán) | `spent` | *(không lưu — tính live)* | — | — | `SUM(ABS(amount))` các giao dịch `type=chi` trong đúng `category_id`+`period` | | Không phải cột DB, chỉ có ở response API |
| Ngày tạo | `created_at` | DateTime | Có | server now | | | |

Ràng buộc unique: `Budget` — `(user_id, category_id, period)`; `OverallBudget` — `(user_id, period)`.

### Financial Goal (Goal)

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Mặc định | Quy tắc kiểm tra | Ví dụ | Ghi chú |
|---|---|---|---|---|---|---|---|
| Mã mục tiêu | `id` | Integer (PK) | Có | tự tăng | — | | |
| Người sở hữu | `user_id` | Integer (FK → User, CASCADE) | Có | — | | | |
| Tên mục tiêu | `name` | String(255) | Có | — | 1–255 ký tự | "Mua xe máy" | |
| Icon | `icon` | String(16) | Không | `"🎯"` | | | |
| Số tiền mục tiêu | `target_amount` | Integer | Có | — | `> 0` | 30000000 | |
| Đã tiết kiệm | `saved_amount` | Integer | Có | `0` | Cộng dồn qua `PATCH /goals/{id}/contribute` hoặc HITL wallet transfer | | |
| Hạn hoàn thành | `deadline` | Date | Không | null | | | |
| Ngày tạo | `created_at` | DateTime | Có | server now | | | |

### Chat Session

Bảng `ChatSession` (`src/db/models.py:501-515`) là 1 thực thể độc lập: mỗi user có nhiều phiên hội thoại (giống mô hình ChatGPT), người dùng chuyển qua lại giữa các phiên trong bảng "Lịch sử hoạt động".

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Ghi chú |
|---|---|---|---|---|
| Mã phiên | `id` | Integer (PK) | Có | |
| Người sở hữu | `user_id` | Integer (FK → User, CASCADE) | Có | |
| Tiêu đề | `title` | String, nullable | Không | Đặt tự động từ tin nhắn đầu tiên của user trong phiên |
| Ngày tạo | `created_at` | DateTime | Có | |
| Cập nhật lần cuối | `updated_at` | DateTime | Có | |

`ChatMessage` có thêm `session_id` (FK → `chat_sessions.id`, CASCADE) **bắt buộc** — mỗi tin nhắn thuộc đúng 1 phiên. Xem Phần 9 mục "Đa phiên hội thoại" để có mô tả chức năng đầy đủ hơn.

### Chat Message

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Mặc định | Quy tắc kiểm tra | Ví dụ | Ghi chú |
|---|---|---|---|---|---|---|---|
| Mã tin nhắn | `id` | Integer (PK) | Có | tự tăng | — | | |
| Người sở hữu | `user_id` | Integer (FK → User, CASCADE) | Có | — | | | |
| Vai trò | `role` | Enum(`user`,`ai`) | Có | — | | | |
| Nội dung | `content` | Text | Có | — | | | |
| Đề xuất liên kết | `proposal_id` | Integer (FK → `audit_logs.id`, `SET NULL`) | Không | null | Chỉ set trên tin nhắn AI có tạo đề xuất HITL | | Dùng để hiện lại nút "Xem đề xuất" khi tải lại lịch sử |
| Đánh giá | `feedback` | String(4) | Không | null | `"up"`/`"down"`/null | | Thumbs up/down của người dùng cho tin nhắn AI |
| Ngày tạo | `created_at` | DateTime (index) | Có | server now | | | |

### AI Action Proposal

⚠️ **Không phải bảng vật lý riêng — dùng chung bảng `audit_logs`.** Một "đề xuất AI" là 1 dòng `AuditLog` có `source="ai_agent"` VÀ `action_payload IS NOT NULL`. Trạng thái `pending`/`approved`/`rejected` chính là cột `approval` của `audit_logs`. Xem cấu trúc đầy đủ ở mục **Audit Log** ngay dưới đây — không lặp lại. Lưu ý quan trọng: **không phải mọi hành động AI làm thay đổi dữ liệu đều tạo ra 1 dòng ở đây** — `contribute_to_goal`/`create_or_update_budget` ghi thẳng vào `Goal`/`Budget` mà không qua bảng này trước, xem mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau Phần 2.

### Notification

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Mặc định | Quy tắc kiểm tra | Ví dụ | Ghi chú |
|---|---|---|---|---|---|---|---|
| Mã thông báo | `id` | Integer (PK) | Có | tự tăng | — | | |
| Người nhận | `user_id` | Integer (FK → User, CASCADE) | Có | — | | | |
| Loại | `type` | Enum(`budget_warning`,`budget_exceeded`,`goal_milestone`,`goal_completed`,`spending_pattern_alert`, + các loại pattern nâng cao khác đã bổ sung ở nhánh `v0`) | Có | — | | | |
| Tiêu đề | `title` | String(255) | Có | — | | "Ngân sách Ăn uống sắp vượt hạn mức" | |
| Nội dung | `body` | Text | Có | — | | | |
| Mức độ | `severity` | Enum(`info`,`warning`,`danger`) | Có | `info` | | | |
| Loại đối tượng liên quan | `ref_type` | String(50) | Có | — | `"budget"` \| `"overall_budget"` \| `"goal"` | | |
| Đối tượng liên quan | `ref_id` | Integer | Không | null | | | |
| Đã đọc lúc | `read_at` | DateTime | Không | null | null = chưa đọc | | |
| Ngày tạo | `created_at` | DateTime (index) | Có | server now | | | |

### Import Job

⚠️ **Không tồn tại như một bảng/thực thể riêng.** Import CSV (FR-07) chạy đồng bộ theo mô hình preview → confirm — kết quả (`CsvImportPreview`, `CsvImportResult`) chỉ tồn tại trong response của request, **không được lưu lại** để tra cứu sau (không có lịch sử "lần import lúc X có Y dòng lỗi"). Nếu Product Owner cần lưu lịch sử import, đây là **việc phát triển mới**. [CẦN XÁC NHẬN — xem câu hỏi mục 22 của FR-07].

### Audit Log

| Tên trường | Tên kỹ thuật | Kiểu dữ liệu | Bắt buộc | Mặc định | Quy tắc kiểm tra | Ví dụ | Ghi chú |
|---|---|---|---|---|---|---|---|
| Mã bản ghi | `id` | Integer (PK) | Có | tự tăng | — | | |
| Người liên quan | `user_id` | Integer (FK → User, `SET NULL`) | Không | null | | | |
| Hành động | `action` | String(255) | Có | — | | "Cập nhật ngân sách" | Chuỗi mô tả tiếng Việt, không phải mã hành động chuẩn hoá |
| Giá trị trước | `old_value` | Text | Không | null | | "2.000.000đ" | Chuỗi hiển thị, không phải JSON có cấu trúc |
| Giá trị sau | `new_value` | Text | Không | null | | "3.000.000đ" | |
| Nguồn | `source` | Enum(`user`,`admin`,`ai_agent`) | Có | `user` | | | |
| Trạng thái duyệt | `approval` | Enum(`pending`,`approved`,`rejected`) | Có | `approved` | Mặc định `approved` vì bảng này còn dùng chung cho log hành động admin/user thường (không cần duyệt); chỉ hàng do AI đề xuất mới khởi tạo ở `pending` | | |
| Kết quả | `result` | String(50) | Có | `"success"` | | `"pending"`/`"success"`/`"cancelled"` | |
| Nội dung đề xuất (JSON) | `action_payload` | Text | Không | null | JSON string mô tả thay đổi cụ thể sẽ áp dụng khi duyệt | `{"type":"update_budget",...}` | **Chỉ set khi là đề xuất AI đang/đã chờ duyệt** — đây là cột biến `audit_logs` thành bảng "AI Action Proposal" (xem mục trên) |
| Ngày tạo | `created_at` | DateTime (index) | Có | server now | | | |

### Thực thể bổ sung phát hiện trong mã nguồn (không thuộc 11 danh sách yêu cầu, liệt kê để tham khảo)

| Thực thể | Trường chính | Ghi chú |
|---|---|---|
| `OtpChallenge` | `channel`, `purpose`, `destination`, `code_hash`, `pending_name`, `pending_password_hash`, `provider_user_id`, `attempts`, `expires_at`, `consumed_at` | Hỗ trợ FR-01 (đăng ký OTP) và tính năng "quên mật khẩu" phát hiện thêm |
| `AgentLog` | `user_id`, `request_id`, `request_type`, `model`, `tool_calls`, `tokens`, `prompt_tokens`, `completion_tokens`, `cost_usd`, `latency_ms`, `status`, `error_message` | Trace kỹ thuật mỗi lượt gọi AI Agent — phục vụ FR-12/13 và trang admin quan sát vận hành |
| `AgentToolCall` | `agent_log_id`, `tool_name`, `duration_ms`, `success`, `error_message` | Chi tiết từng tool được gọi trong 1 `AgentLog` |
| `RecurringTransaction` | `user_id`, `normalized_key`, `description`, `category_id`, `type`, `amount`, `frequency`, `occurrence_count`, `last_transaction_date`, `next_expected_date`, `status` | Thuộc tính năng "phát hiện giao dịch định kỳ" (phát hiện thêm ngoài phạm vi, từ merge `v0`) |
| **[MỚI 2026-09-03]** `BankAccount` | `user_id`, `provider` (SePay), `current_balance`, liên kết qua BankHub | Liên kết ngân hàng thật (không mock), `current_balance` **độc lập** với số dư ví tính từ `Transaction` — chỉ mang tính hiển thị/tham khảo. Xem Phần 9. |
| **[MỚI 2026-09-03]** `CashAccount` | `user_id` (unique/user), `opening_balance` | Sổ tiền mặt riêng của user, số dư = `opening_balance` + tổng giao dịch gắn với sổ này; không có provider ngoài để đồng bộ (khác `BankAccount`) |
| **[MỚI 2026-09-03]** `UserMemory` | `user_id`, nội dung ghi nhớ (định tính, không phải số liệu tài chính) | Ghi bởi tool `remember_preference`; user tự xem/xoá qua `GET/DELETE /memories`; không hiển thị cho admin |
| **[MỚI 2026-09-03]** `SubscriptionUpgradeRequest` | `user_id`, `requested_tier`, trạng thái duyệt | User tự yêu cầu nâng cấp gói (Free/Plus/Pro), admin duyệt tay qua `PUT /admin/users/{id}/subscription` — **chưa có cổng thanh toán thật** |
| **[MỚI 2026-09-03]** `AdminRole` (cột trên `User`, không phải bảng riêng) | `super_admin` \| `reviewer` \| `read_only` | Lớp phân quyền chi tiết hơn nằm trên `role=admin` cũ; admin có sẵn từ trước (`admin_role IS NULL`) mặc định coi như `super_admin` để tương thích ngược |

---

## Phần 6 – Quy tắc nghiệp vụ quan trọng

> Đây là bản đầy đủ của 14 quy tắc đã dùng dưới dạng mã tạm ở đầu tài liệu, bổ sung mức độ tuân thủ thật trong code (đã kiểm chứng qua các Phần 3/4 ở trên) để Dev/Tester biết chỗ nào đã xong, chỗ nào còn là "quy tắc trên giấy".

| Mã | Nội dung | Áp dụng cho | Mức độ tuân thủ trong code hiện tại |
|---|---|---|---|
| BRULE-01 | Giao dịch (và ngân sách/mục tiêu) phải thuộc đúng người dùng | FR-04→FR-11 | ✅ Đầy đủ — mọi query đều `WHERE user_id = user.id`, mọi thao tác ghi đều gắn `user_id` từ session |
| BRULE-02 | Người dùng không được xem hoặc sửa dữ liệu của người dùng khác | FR-04→FR-11 | ✅ Đầy đủ — truy cập chéo trả `404` (không phải `403`) để không lộ dữ liệu có tồn tại hay không |
| BRULE-03 | Số tiền phải lớn hơn 0 | FR-04, FR-05 | ⚠️ **Tồn đọng kỹ thuật, đã chấp nhận ở bản hoàn thiện** — `Transaction.amount` vẫn không có ràng buộc `> 0`/`≠ 0` (khác `Budget.limit_amount`/`Goal.target_amount` đã có `gt=0`); quy ước thật trong code là "số có dấu" (dương=thu/âm=chi), khác phát biểu gốc của quy tắc. Nội dung quy tắc này nên được viết lại thành: "Độ lớn (`abs(amount)`) phải > 0; dấu phải khớp `type`" để đúng với hành vi đã release — nhưng ràng buộc đó **chưa được enforce** trong code. |
| BRULE-04 | Đơn vị tiền mặc định là VND | Toàn hệ thống | ✅ Đầy đủ — mọi số tiền lưu dạng Integer (đồng VND), không có đơn vị khác |
| BRULE-05 | AI chỉ được đề xuất, không được tự ý thay đổi dữ liệu | FR-13, FR-14 | ⚠️ **Đầy đủ cho `Transaction` (tiền thật), có ngoại lệ cho `Goal`/`Budget`** — mọi tool tạo `Transaction` (`propose_create_transaction`) vẫn chỉ insert `AuditLog(approval=pending)`. Nhưng `contribute_to_goal` và `create_or_update_budget` **ghi ngay** `Goal.saved_amount`/`Budget.limit_amount`, không qua đề xuất chờ duyệt — xem đánh giá rủi ro ở mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau Phần 2 (ảnh hưởng trực tiếp tới "đặt lệnh tiết kiệm tự động" trong đề bài gốc) |
| BRULE-06 | Hành động tạo/sửa/xoá do AI đề xuất phải qua bước xác nhận | FR-14 | ⚠️ Đúng cho `Transaction`/`create_goal`/`create_category` (qua `POST /proposals/{id}/approve`, chỉ chủ đề xuất được duyệt — admin không còn bypass); **ngoại lệ**: `contribute_to_goal`/`create_or_update_budget` bỏ qua bước này, xem BRULE-05 |
| BRULE-07 | AI phải hiển thị rõ dữ liệu sẽ thay đổi trước khi người dùng xác nhận | FR-14 | ✅ Đầy đủ — `ProposalOut` luôn có `old_value`/`new_value` dạng đọc được |
| BRULE-08 | Dữ liệu chỉ được thay đổi sau khi người dùng bấm "Xác nhận" | FR-14 | ✅ Đầy đủ |
| BRULE-09 | Nếu người dùng hủy, hệ thống không được thay đổi dữ liệu | FR-14 | ✅ Đầy đủ — `reject_proposal` chỉ đổi `approval`, không side-effect |
| BRULE-10 | Mọi phép tính tài chính phải do backend/Python thực hiện | FR-09, FR-11, FR-12, FR-13 | ✅ Đầy đủ, đây là điểm được triển khai kỹ và nhất quán nhất toàn hệ thống — mọi widget/thông báo/dự báo đều đọc từ kết quả SQL/code (`ToolMessage.artifact`), hệ thống prompt của agent liên tục nhắc lại quy tắc này ở từng loại câu hỏi |
| BRULE-11 | Hệ thống phải lưu audit log cho các hành động quan trọng | FR-04→FR-07, FR-10, FR-14 | ⚠️ **Tồn đọng kỹ thuật, đã chấp nhận ở bản hoàn thiện** — chỉ đầy đủ cho hành động AI (FR-14, một phần) và một số hành động admin/usage-tracking; **CRUD thủ công của user** (thêm/sửa/xoá giao dịch, đặt ngân sách, import CSV) vẫn **không** ghi `audit_logs` |
| BRULE-12 | Import CSV phải báo rõ dòng thành công và dòng bị lỗi | FR-07 | ✅ Đầy đủ — `CsvImportPreview` luôn trả `total`/`valid_count`/`invalid_count` + lý do lỗi từng dòng |
| BRULE-13 | Kết quả phân loại của ML phải có category và confidence score | FR-08 | ✅ Đầy đủ về hình thức (mọi gợi ý đều có `category_id` + `confidence`) — nhưng dùng LLM thay vì mô hình ML huấn luyện riêng (đã chấp nhận là quyết định cuối cùng) |
| BRULE-14 | Khi độ tin cậy thấp hơn ngưỡng cấu hình, hệ thống yêu cầu người dùng kiểm tra lại | FR-08 | ✅ **Đã đầy đủ ở bản hoàn thiện** — `classification_confidence_threshold=0.6` (`src/config.py:195`) hiện được dùng ở nhiều luồng (phân loại CSV, đồng bộ ngân hàng, phát hiện giao dịch định kỳ) để quyết định tự động gán hay yêu cầu kiểm tra lại |

---

## Phần 7 – Ma trận truy vết yêu cầu

### Business Requirements (mức mục tiêu kinh doanh — mã hoá lần đầu ở đây, dùng để truy vết)

| Mã | Nội dung |
|---|---|
| BR-01 | Người dùng phải quản lý được thu/chi và ngân sách của mình dễ dàng, không cần kiến thức kế toán |
| BR-02 | Hệ thống phải tự động phân loại giao dịch để giảm thao tác thủ công |
| BR-03 | Người dùng phải được cảnh báo chủ động khi vượt/sắp vượt ngân sách |
| BR-04 | Người dùng phải trò chuyện tự nhiên với AI để tra cứu số liệu và được tư vấn tài chính cá nhân |
| BR-05 | Mọi hành động AI làm thay đổi dữ liệu phải được con người xác nhận trước (HITL) |
| BR-06 | Người dùng phải đăng nhập/đăng ký an toàn bằng email hoặc Google |
| BR-07 | Mọi số liệu tài chính hiển thị cho người dùng phải do backend tính toán, AI không được tự bịa số liệu |

### Bảng truy vết

| BR | FR | User Story | Acceptance Criteria (đại diện) | API | Màn hình | Test Case dự kiến |
|---|---|---|---|---|---|---|
| BR-06 | FR-01 | US-01 | AC-01-01 → AC-01-04 | `POST /auth/register`, `/auth/email/request-otp`, `/auth/otp/verify` | Trang Đăng ký, màn hình nhập OTP | TC-01: đăng ký thành công; TC-02: email trùng; TC-03: OTP sai/hết hạn |
| BR-06 | FR-02 | US-02 | AC-02-01 → AC-02-04 | `POST /auth/login` | Trang Đăng nhập | TC-04: đăng nhập đúng/sai; TC-05: tài khoản khoá; TC-06: tài khoản Google thử đăng nhập mật khẩu |
| BR-06 | FR-03 | US-03 | AC-03-01 → AC-03-04 | `POST /auth/google/login` | Trang Đăng nhập (nút Google) | TC-07: đăng nhập Google lần đầu/lần sau; TC-08: token giả mạo |
| BR-01 | FR-04 | US-04 | AC-04-01 → AC-04-07 | `POST /transactions` | Trang Giao dịch (form thêm) | TC-09: thêm hợp lệ; TC-10: số tiền không hợp lệ; TC-11: cập nhật ngân sách sau khi thêm |
| BR-01 | FR-05 | US-05 | AC-05-01 → AC-05-03 | `PUT /transactions/{id}` | Trang Giao dịch (form sửa) | TC-12: sửa đúng chủ sở hữu; TC-13: sửa giao dịch của người khác |
| BR-01 | FR-06 | US-06 | AC-06-01 → AC-06-03 | `DELETE /transactions/{id}` | Trang Giao dịch | TC-14: xoá đúng chủ sở hữu; TC-15: xoá giao dịch người khác; TC-16: huỷ hộp thoại xác nhận |
| BR-01, BR-02 | FR-07 | US-07 | AC-07-01 → AC-07-05 | `POST /transactions/import-csv/preview`, `/confirm` | Trang Import CSV | TC-17: file hợp lệ; TC-18: dòng lỗi; TC-19: file quá dung lượng/sai định dạng |
| BR-02 | FR-08 | US-08 | AC-08-01 → AC-08-04 | (nội bộ trong FR-07) | Trang Import CSV (cột gợi ý) | TC-20: gợi ý đúng; TC-21: gợi ý bịa bị lọc; TC-22: lỗi AI không làm hỏng preview |
| BR-01, BR-07 | FR-09 | US-09 | AC-09-01 → AC-09-03 | (xem câu hỏi mở FR-09) | Trang Dashboard | TC-23: số liệu khớp Báo cáo; TC-24: trạng thái trống khi chưa có dữ liệu |
| BR-01 | FR-10 | US-10 | AC-10-01 → AC-10-04 | `POST/PUT/DELETE /budgets`, `/budgets/overall` | Trang Ngân sách | TC-25: đặt ngân sách; TC-26: `spent` tính đúng; TC-27: trùng ngân sách (gap) |
| BR-03, BR-07 | FR-11 | US-11 | AC-11-01 → AC-11-04 | `GET/PATCH /notifications` | Chuông thông báo | TC-28: cảnh báo đúng bậc; TC-29: không spam cùng bậc; TC-30: đánh dấu đã đọc |
| BR-04, BR-07 | FR-12 | US-12 | AC-12-01 → AC-12-04 | `POST /chat`, `GET/DELETE /chat/history` | Trang Chat AI | TC-31: trả lời có gọi tool đúng; TC-32: giới hạn 20 tin nhắn ngữ cảnh; TC-33: xoá lịch sử |
| BR-04, BR-07 | FR-13 | US-13 | AC-13-01 → AC-13-05 | `POST /chat` (cùng FR-12) | Trang Chat AI | TC-34: dự báo báo "chưa đủ dữ liệu" đúng lúc; TC-35: từ chối tư vấn đầu tư; TC-36: RAG có trích dẫn |
| BR-05 | FR-14 | US-14 | AC-14-01 → AC-14-06 | `GET /proposals/{id}`, `POST /proposals/{id}/approve|reject` | Thẻ đề xuất trong Chat | TC-37: duyệt áp dụng đúng; TC-38: từ chối không đổi gì; TC-39: duyệt trùng bị chặn; TC-40: không phải chủ sở hữu bị chặn |

---

## Phần 8 – Definition of Done

### Checklist BA (trước khi giao đặc tả cho Dev)

- [ ] Mỗi FR có đủ 22 mục theo khung đã thống nhất, không mục nào bỏ trống mà không ghi `[CẦN XÁC NHẬN]`.
- [ ] Mọi `[CẦN XÁC NHẬN]` trong tài liệu đã được Product Owner trả lời và cập nhật lại vào bản chính thức (không còn câu hỏi mở treo lơ lửng ở bản giao cuối).
- [ ] Business Rules (Phần 6) đã khớp 100% với hành vi thật của code tại thời điểm giao (không mô tả tính năng "trên giấy" chưa tồn tại mà không đánh dấu rõ).
- [ ] Data Dictionary (Phần 5) đã phản ánh đúng schema thật, không suy đoán field không có bằng chứng trong code.
- [ ] Ma trận truy vết (Phần 7) không có FR nào thiếu ít nhất 1 Test Case dự kiến.
- [ ] Đã thống nhất với PO về việc có đưa các chức năng ở Phần 9 (ngoài 14 FR gốc) vào phạm vi chính thức hay không.
- [ ] Đã thống nhất với PO về phạm vi HITL cho `contribute_to_goal`/`create_or_update_budget` — xem mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau Phần 2.

### Checklist Dev (Backend/Frontend/AI Engineer, trước khi coi 1 FR là "hoàn thành")

- [ ] Toàn bộ Acceptance Criteria (Given-When-Then) của FR đó có thể tái hiện đúng như mô tả, kể cả các luồng ngoại lệ.
- [ ] Validation Rules được enforce ở cả Frontend (UX, phản hồi nhanh) và Backend (nguồn sự thật, không tin dữ liệu từ client).
- [ ] Với FR có liên quan tiền/dữ liệu tài chính: `user_id` luôn lấy từ session/token đã xác thực, không bao giờ nhận từ body/query của client.
- [ ] Với FR có liên quan AI (FR-08, FR-12, FR-13, FR-14): số liệu hiển thị cho người dùng chỉ được lấy từ kết quả tool/SQL, không lấy từ văn bản tự do do model sinh ra.
- [ ] Với hành động AI làm thay đổi dữ liệu: xác nhận đã đi qua đúng luồng `AuditLog(approval=pending)` → `POST /proposals/{id}/approve`, không có đường tắt nào ghi thẳng.
- [ ] Các gap đã ghi nhận trong tài liệu (audit log thiếu, validation `amount`/`category_id` thiếu, lỗi trùng `Budget` trả `500`...) đã được xử lý theo đúng quyết định của PO ở mục `[CẦN XÁC NHẬN]` tương ứng — không im lặng bỏ qua.
- [ ] Không có secret/API key nào bị hardcode hoặc commit vào repo; cấu hình nhạy cảm (`otp_debug`, `secret_key`...) đã đúng giá trị cho môi trường triển khai.

### Checklist Tester (trước khi ký duyệt 1 FR)

- [ ] Test đủ 3 nhóm luồng: chính, thay thế, ngoại lệ — không chỉ test happy path.
- [ ] Test riêng biệt: user thao tác trên dữ liệu của chính mình (phải thành công) vs dữ liệu của user khác (phải bị chặn — `404`/`403` tuỳ trường hợp).
- [ ] Test các mã lỗi HTTP đúng như đặc tả (`401`/`403`/`404`/`409`/`422`/`429`), không chỉ test "thành công".
- [ ] Với FR có widget/số liệu hiển thị qua AI Agent: đối chiếu số liệu trong widget với số liệu tính tay từ DB thật, đảm bảo khớp 100%.
- [ ] Với FR có luồng "insufficient data" (dự báo, xu hướng): có ít nhất 1 test case dựng dữ liệu cố tình thiếu để xác nhận hệ thống báo đúng, không tự suy diễn.
- [ ] Với FR có HITL (FR-14, và FR-04/FR-13 khi tạo qua chat): xác nhận rằng dữ liệu thật **không đổi** ở bước đề xuất, chỉ đổi sau khi duyệt — và **hoàn toàn không đổi** nếu từ chối.
- [ ] Toàn bộ Acceptance Criteria trong Phần 4 của FR đang test đã được chuyển thành test case cụ thể và pass.

### Hạn chế kỹ thuật đã biết (không chặn release)

Các mục dưới đây là nợ kỹ thuật đã xác nhận qua code, chấp nhận đi kèm bản hoàn thiện — không phải câu hỏi chờ Product Owner quyết định, mà là việc cần đưa vào backlog kỹ thuật:

- **BRULE-03** — `amount` không có ràng buộc `!=0`/ép dấu khớp `type` ở cả schema lẫn handler (`src/models/schemas.py:381-407`).
- **BRULE-11** — CRUD thủ công của user (giao dịch/ngân sách/mục tiêu/import CSV) không ghi `audit_logs`.
- Tạo `Budget` trùng `(category_id, period)` gây `IntegrityError` không bắt → lỗi `500` thô thay vì `409` rõ ràng (`src/api/budgets.py:62-81`).
- Lỗi hệ thống trong `POST /chat` trả nguyên `str(e)` cho client (`src/api/routes.py:1457`) thay vì thông điệp chung.
- Xoá giao dịch không gọi lại `evaluate_budget_notification` — thông báo "đã vượt ngân sách" không tự "hạ bậc" khi xoá giao dịch khiến ngân sách trở lại an toàn (`src/api/transactions.py:148-154`).
- Ngưỡng cảnh báo ngân sách/mục tiêu (90%/100%, 50%/100%) hard-code, chưa cho người dùng tự chỉnh (`src/services/notifications.py:33-46`).
- Chưa có bảo vệ CSRF tường minh (không có middleware/token) — chỉ dựa vào `SameSite=Lax`.
- `tx_date` không bị chặn nếu là ngày trong tương lai.
- Chưa có endpoint dashboard tổng hợp riêng — frontend ghép từ nhiều API list; chỉ lọc theo tháng/khoảng tuỳ chỉnh, không có bộ lọc "theo tuần".

---

## Phần 9 – Tính năng ngoài phạm vi 14 chức năng cốt lõi

> Các mục dưới đây đã được triển khai thật trong code nhưng nằm ngoài 11 chức năng chính Product Owner cung cấp ban đầu. Trình bày ở mức tổng quan (mục tiêu, actor, trạng thái, rủi ro) thay vì đủ 22 mục như FR-01→14, vì đây không phải phạm vi BA đã được giao phân tích ban đầu — nếu PO muốn đưa chính thức vào phạm vi sản phẩm, khuyến nghị làm 1 đợt BA riêng để đặc tả đầy đủ từng mục trước khi giao Dev/Tester dùng làm căn cứ.

### 9.1 Kết nối tài khoản ngân hàng thật (SePay / BankHub)

- **Mục tiêu**: cho phép người dùng liên kết tài khoản ngân hàng thật để giao dịch tự động đồng bộ vào hệ thống, giảm việc phải nhập tay/import CSV.
- **Actor**: User (liên kết qua BankHub), Hệ thống backend (nhận webhook từ SePay).
- **Cơ chế**: liên kết thật qua SePay (không phải mock — gọi thẳng API `GET /v2/bank-accounts` của SePay), đồng bộ giao dịch **một chiều, chỉ đọc** qua webhook (`src/api/sepay.py` → `process_sepay_transaction`), tạo `Transaction` với `source=sepay`, chạy qua cùng cơ chế phân loại tự động ở FR-08.
- **Không có** khả năng rút/chuyển tiền ra khỏi tài khoản ngân hàng đã liên kết — không có API ghi/lệnh thanh toán nào được gọi tới SePay theo chiều ngược lại.
- **Rủi ro/lưu ý cho PO**: đây là kết nối dữ liệu tài chính thật của người dùng (không còn là demo) — cần xác nhận đã tuân thủ đúng yêu cầu bảo mật/PDPA khi lưu trữ thông tin liên kết ngân hàng (mã hoá, phạm vi quyền truy cập), việc này nằm ngoài phạm vi BA đã audit ở tài liệu này.
- **[CẦN XÁC NHẬN]** Có đưa chính thức vào phạm vi sản phẩm (thành FR mới, ví dụ FR-16) hay giữ như tính năng thử nghiệm?

### 9.2 Tài khoản tiền mặt (`CashAccount`)

- **Mục tiêu**: cho người dùng theo dõi riêng phần tiền mặt (không qua ngân hàng) tách khỏi tổng số dư ví.
- **Cơ chế**: mỗi user có tối đa 1 `CashAccount`, số dư = `opening_balance` + tổng giao dịch gắn với sổ tiền mặt này. Không thay đổi cách tính số dư ví tổng (vẫn `SUM(Transaction.amount)`).
- **Trạng thái**: hoạt động, có trong trang Ví (`src/api/wallet.py`).

### 9.3 Đa phiên hội thoại AI (`ChatSession`)

- **Mục tiêu**: cho người dùng có nhiều cuộc trò chuyện riêng biệt với AI (như ChatGPT) thay vì 1 luồng liên tục duy nhất.
- **Ảnh hưởng**: ngữ cảnh 20 tin nhắn gần nhất (FR-12 mục 9, bước 2) tính trong phạm vi 1 phiên đang chat, không phải toàn bộ lịch sử của user. Xem Phần 5 mục Chat Session để có schema đầy đủ.

### 9.4 AI ghi nhớ dài hạn (`UserMemory`)

- **Mục tiêu**: AI Agent ghi nhớ các sở thích/ngữ cảnh định tính của người dùng qua nhiều cuộc trò chuyện (ví dụ: "thích được nhắc nhở nhẹ nhàng", "đang tiết kiệm cho đám cưới") — vượt ra ngoài cửa sổ 20 tin nhắn gần nhất.
- **Ràng buộc quan trọng đã xác nhận qua code**: chỉ lưu thông tin **định tính**, không bao giờ lưu số liệu tài chính (số liệu luôn được tính lại trực tiếp từ DB, đúng nguyên tắc BRULE-10) — tránh việc AI "nhớ nhầm" 1 con số cũ đã lỗi thời.
- **Quyền riêng tư**: người dùng tự xem/xoá qua `GET/DELETE /memories`; admin không xem được nội dung ghi nhớ của user.

### 9.5 Voice mode (chuyển văn bản thành giọng nói)

- **Mục tiêu**: người dùng nghe câu trả lời của AI thay vì chỉ đọc.
- **Phạm vi hiện tại**: chỉ có chiều văn bản → giọng nói (TTS qua OpenAI), **chưa có** giọng nói → văn bản (không tìm thấy tính năng nhận diện giọng nói nào trong code, kể cả nút micro nhắc ở FR-12 mục 18 — [CẦN XÁC NHẬN] nút micro trong đặc tả FR-12 cũ có còn đúng với UI thật không, hay chỉ là mô tả dự kiến chưa triển khai).
- **Giới hạn**: có quota số phút thoại/tháng theo gói dịch vụ (xem 9.6).

### 9.6 Gói dịch vụ (Free / Plus / Pro)

- **Mục tiêu**: phân hạng người dùng theo gói sử dụng (giới hạn số lượt chat/ngày, số phút voice/tháng...).
- **⚠️ Quan trọng — chưa phải tính năng thu phí thật**: có khung dữ liệu đầy đủ (`SubscriptionTier`, hạn mức theo gói) và luồng UI (người dùng gửi yêu cầu nâng cấp, admin duyệt tay qua `PUT /admin/users/{id}/subscription`), nhưng **chưa có cổng thanh toán thật** — không ai thực sự "trả tiền" trong hệ thống hiện tại; các hàm kiểm tra giới hạn được ghi nhận trong code là cố tình để trống ("no-op"), nghĩa là **giới hạn gói hiện chưa thực sự được áp dụng/chặn** ở bản hoàn thiện.
- **[CẦN XÁC NHẬN]** Đây có phải tính năng dự kiến hoàn thiện ở giai đoạn sau (không phải MVP), hay là 1 gap cần vá trước khi coi là "hoàn thiện" theo đúng nghĩa?

### 9.7 Phân quyền admin theo vai trò (RBAC)

- **Mục tiêu**: chia nhỏ quyền admin (thay vì 1 quyền `admin` toàn năng) — `super_admin` (toàn quyền, gồm cả thao tác nhạy cảm như kill-switch hệ thống), `reviewer` (được duyệt/xử lý hàng đợi review), `read_only` (chỉ xem, không thao tác).
- **Tương thích ngược**: admin có sẵn từ trước khi tính năng này ra đời (`admin_role IS NULL`) được coi như `super_admin`.
- **Trạng thái**: hoạt động, không ảnh hưởng tới quyền của User thường.

### 9.8 Khoá tài khoản sau nhiều lần đăng nhập sai (bổ sung bảo mật)

Đã mô tả chi tiết ở FR-02 mục 20 (bản cập nhật) — liệt kê lại ở đây để dễ tra cứu tổng quan: khoá tạm thời sau `login_lockout_threshold` lần sai liên tiếp, trả `429`, không phải rate-limit theo IP.

---

*(Bản 2.1. Tài liệu đã đối chiếu toàn bộ 14 FR gốc với mã nguồn hiện tại của sản phẩm hoàn thiện. Các mục gắn nhãn "Tồn đọng kỹ thuật" (Phần 8) là hạn chế đã biết, được chấp nhận đi kèm bản release, không chặn việc coi sản phẩm là hoàn thiện. Mục 22 của từng FR ở Phần 4 vẫn còn một số `[CẦN XÁC NHẬN]` là quyết định thiết kế nhỏ, chưa ảnh hưởng tới việc coi sản phẩm là hoàn thiện; quyết định sản phẩm quan trọng nhất — vì ảnh hưởng trực tiếp tới việc đối chiếu với đề bài gốc — là **phạm vi HITL cho `contribute_to_goal`/`create_or_update_budget`**, xem mục "Lưu ý quan trọng: Phạm vi HITL" ngay sau Phần 2. Phần 9 ghi nhận nhiều tính năng đã shipped ngoài 14 FR gốc — PO cần quyết định có đưa chính thức vào phạm vi tài liệu sản phẩm hay không.)*
