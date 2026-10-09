# BÁO CÁO TỔNG HỢP PHẢN HỒI NGƯỜI DÙNG & KẾ HOẠCH CẢI TIẾN
**Dự án:** Finmate AI — Trợ lý Quản lý Tài chính Cá nhân Thông minh  
**Đợt thử nghiệm:** Beta Cohort 1 (Cộng đồng AI20K - Cohort 3) &middot; Tháng 08/2026

---

## 1. Bảng Tổng Hợp Phản Hồi Thực Tế (Raw User Feedback Matrix)

| STT | Người dùng (Tester) | Phân loại | Tóm tắt Góp ý & Vấn đề phát hiện | Mức độ ưu tiên |
|:---:|:---|:---|:---|:---:|
| **1** | **Nguyễn Quang Huy**<br>`(G13-T015-01873)` | ⚙️ **Logic Kế toán & Đối soát** | • Cần xử lý các case: Hoàn tiền (Refund), giao dịch hủy/pending, trừ tiền 2 lần, chuyển tiền giữa các ví nội bộ.<br>• Nếu chỉ cộng trừ độc lập, insight chi tiêu sẽ bị sai lệch.<br>• Đề xuất cấu trúc: `transaction_id`, `status`, `linked_transaction_id` để đối soát trước khi AI đọc. | 🔴 **P0 (Rất cao)** |
| **2** | **Tuấn Anh**<br>`(G13-T020-01813)` | 🔄 **Luồng HITL & Dữ liệu** | • Luồng AI → HITL tự nhiên, OCR tốt.<br>• Cần fix lỗi đồng bộ state: user đã "OK" nhưng hệ thống vẫn báo "Chờ duyệt".<br>• Không nên để số dư âm (-3.77M) khi chưa có số dư đầu kỳ. UI cần rõ: *Pending / Approved / Recorded*. | 🔴 **P0 (Rất cao)** |
| **3** | **Phạm Thanh Hưng**<br>`(G25-T172-01468)` | ⚡ **Tốc độ & Trải nghiệm Chat** | • Tổng thể hệ thống hoạt động ổn định, ghi nhận nỗ lực phát triển.<br>• Tốc độ phản hồi của Chatbot còn chậm ở các câu hỏi phức tạp (cần tối ưu độ trễ/latency khi gọi nhiều tool). | 🟡 **P1 (Cao)** |
| **4** | **Nguyễn Văn Phong**<br>`(T004-01241)` | 📱 **UI/UX & Tính năng** | • Đề xuất hỗ trợ thêm MoMo/Ngân hàng bên cạnh SePay.<br>• Ẩn bớt thông số kỹ thuật (số token 17k) khỏi màn hình user.<br>• Sửa lỗi biểu đồ bị trùng 2 cột "tháng 8".<br>• Gợi ý tính năng: Phân tích tính cách qua chi tiêu & Giao diện Mobile/PWA. | 🟡 **P1 (Cao)** |
| **5** | **Khánh Bảo Châu**<br>`(G16-T136-01221)` | 🎨 **Trải nghiệm Trò chuyện** | • Cần có bộ dữ liệu mẫu (Mock/Demo Data) sẵn cho người dùng mới vào thử nghiệm ngay.<br>• Dòng disclaimer *"Không phải tư vấn đầu tư"* nên gom gọn vào 1 vị trí cố định dưới footer.<br>• Tăng tính thân thiện của Persona trợ lý (avatar, màu sắc, giọng điệu). | 🟡 **P1 (Cao)** |
| **6** | **Đậu Quốc Duy**<br>`(T121-01445)` | 🎙️ **Voice / TTS Interaction** | • Nội dung AI trả lời tốt, nhưng tính năng giọng nói (Voice/TTS) cần phát âm tự nhiên, thuần Việt hơn. | 🟢 **P2 (Trung bình)** |

---

## 2. Phân Tích Chuyên Sâu & Giải Pháp Kỹ Thuật (Deep-dive & Solutions)

### 2.1. Nhóm Nghiệp vụ & Đối soát Dữ liệu (Accounting & Data Integrity)
* **Vấn đề:** Các case tài chính phức tạp (Refund 500k sau khi mua 500k, Reversal, Chuyển tiền giữa 2 ví) nếu không đối soát sẽ khiến AI cảnh báo sai lệch (*False Positive Alert*).
* **Giải pháp:**
  - ✅ **Đã có trong code:** quan hệ `linked_transaction_id` netting refund khỏi báo cáo/AI insight (thêm 27/08, xem `src/db/models.py`).
  - ⏳ **Chưa làm:** phân loại `transaction_type` đầy đủ (`REVERSAL`, `INTERNAL_TRANSFER` reconciliation) — mới xử lý case refund, chưa xử lý huỷ/pending và chuyển tiền nội bộ.
  - ✅ **Đã có trong code:** màn hình nhập **Số dư đầu kỳ (Opening Balance)** cho ví tiền mặt (có từ 24/08, trước cả đợt khảo sát này).

### 2.2. Nhóm Tối ưu Hiệu năng & Trải nghiệm Chat (Chatbot Performance & Latency)
* **Vấn đề:** Khi câu hỏi yêu cầu gọi chuỗi công cụ phức tạp (Dashboard Summary + RAG + Chart Generator), độ trễ có thể chạm ngưỡng 15s–25s.
* **Đề xuất (❌ CHƯA triển khai — đây là hướng làm tiếp, không phải đã xong):**
  - **Server-Sent Events (SSE) Streaming** để trả từng từ ra màn hình ngay lập tức thay vì chờ toàn bộ phản hồi.
  - Gọi công cụ song song (**Parallel Tool Execution**) trên FastAPI backend để giảm độ trễ.

### 2.3. Nhóm Tương tác HITL & Giao diện (HITL State & Clean UI)
* **Trạng thái "đã duyệt/chờ" không đồng bộ:** ⏳ chưa xác nhận lại được case cụ thể — cần tester mô tả rõ bước tái hiện trước khi sửa.
* **Dọn dẹp giao diện:** ✅ đã ẩn các trường kỹ thuật (`Token count`, `Cost`) sang trang Admin. Vị trí disclaimer xuống footer — ⏳ chưa xác nhận lại UI hiện tại.
* **Dữ liệu Demo:** ✅ đã có 4 tài khoản demo mock sẵn dữ liệu (xem README Quick Start).

---

