const faqs = [
  {
    question: "Dữ liệu ngân hàng của tôi có an toàn không?",
    answer:
      "Có. Toàn bộ thông tin đăng nhập và giao dịch được mã hoá, xác thực bằng JWT, và Finmate không lưu trữ mật khẩu ngân hàng của bạn.",
  },
  {
    question: "AI có thể tự ý chuyển tiền hoặc sửa giao dịch của tôi không?",
    answer:
      "Không. AI chỉ đưa ra đề xuất — mọi thay đổi đều cần bạn xem và duyệt trước khi được ghi vào hệ thống.",
  },
  {
    question: "Finmate có miễn phí không?",
    answer:
      "Có gói miễn phí với đầy đủ tính năng cơ bản. Gói nâng cao (nếu có) sẽ có giá [GIÁ GÓI NÂNG CAO].",
  },
  {
    question: "Tôi có bắt buộc phải liên kết tài khoản ngân hàng không?",
    answer:
      "Không bắt buộc. Bạn có thể tải lên sao kê CSV/Excel hoặc nhập giao dịch thủ công nếu chưa muốn liên kết ngân hàng.",
  },
];

export function Faq() {
  return (
    <div id="faq" className="mx-auto max-w-6xl px-6 py-24">
      <div className="mx-auto mb-12 max-w-xl text-center">
        <h2 className="font-landing-heading text-[34px] font-extrabold tracking-tight text-navy">
          Câu hỏi thường gặp
        </h2>
      </div>

      <div className="mx-auto flex max-w-[720px] flex-col gap-3">
        {faqs.map((faq) => (
          <div key={faq.question} className="rounded-2xl border border-slate-100 bg-white px-6 py-[22px]">
            <h3 className="text-[15.5px] font-bold text-navy">{faq.question}</h3>
            <p className="mt-2.5 text-sm leading-relaxed text-muted">{faq.answer}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
