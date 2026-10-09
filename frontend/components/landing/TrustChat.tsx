import { Check } from "lucide-react";
import { Logo } from "./Logo";

const checklist = [
  '"Tháng này tôi tiêu nhiều nhất vào đâu?"',
  '"Vì sao chi tiêu của tôi tăng so với tháng trước?"',
  '"Tôi có thể tiết kiệm 2 triệu không?"',
  "Mọi con số đều có dữ liệu làm căn cứ",
  "Đề xuất thay đổi luôn chờ bạn phê duyệt",
];

export function TrustChat() {
  return (
    <div className="relative overflow-hidden bg-navy">
      <div className="pointer-events-none absolute -right-16 -top-20 h-72 w-72 rounded-full bg-emerald-500 opacity-[0.18] blur-[70px]" />

      <div className="relative mx-auto grid max-w-6xl grid-cols-1 items-center gap-16 px-6 py-24 lg:grid-cols-2">
        <div className="rounded-[22px] bg-white p-[22px] shadow-[0_1px_2px_rgba(15,23,42,0.06),0_8px_24px_rgba(15,23,42,0.08)] lg:order-1">
          <div className="flex items-center gap-2.5 border-b border-slate-100 pb-3.5">
            <Logo size={34} withWordmark={false} />
            <div>
              <div className="text-sm font-bold text-navy">Finmate AI</div>
              <div className="text-xs text-muted">Đang phân tích dữ liệu của bạn</div>
            </div>
          </div>

          <div className="mt-3.5 flex justify-end">
            <div className="max-w-[82%] rounded-2xl rounded-br-sm bg-[#effcf7] px-3.5 py-[11px]">
              <p className="text-[13.5px] leading-relaxed text-emerald-900">
                Tôi có thể tiết kiệm 2 triệu vào cuối tháng không?
              </p>
            </div>
          </div>

          <div className="mt-2.5 rounded-2xl rounded-bl-sm bg-surface px-3.5 py-3">
            <p className="text-[13.5px] leading-relaxed text-slate-700">
              Từ thu nhập, chi tiêu và ngân sách hiện tại, bạn dự kiến tiết kiệm được{" "}
              <strong className="text-navy">1.900.000 đ</strong>. Bạn cần giảm thêm khoảng 100.000 đ.
            </p>
          </div>

          <div className="mt-2.5 rounded-2xl bg-[#f8fafc] p-3.5">
            <div className="text-[13px] font-bold text-navy">✦ Một cách để đạt mục tiêu</div>
            <p className="mb-3 mt-1.5 text-[13px] leading-relaxed text-muted">
              Giới hạn chi tiêu Ăn uống còn lại ở mức 300.000 đ.
            </p>
            <button
              type="button"
              className="inline-flex h-[38px] items-center justify-center rounded-xl bg-emerald-600 px-4 text-[13px] font-semibold text-white hover:bg-emerald-700"
            >
              Xem lý do &amp; quyết định →
            </button>
          </div>
        </div>

        <div className="lg:order-2">
          <span className="mb-3.5 block text-[13px] font-bold uppercase tracking-wider text-emerald-300">
            Hỏi – Hiểu – Tự quyết định
          </span>
          <h2 className="font-landing-heading text-[32px] font-extrabold leading-[1.25] tracking-tight text-white">
            Không chỉ thấy con số.
            <br />
            Bạn hiểu được câu chuyện phía sau.
          </h2>
          <p className="mt-4 max-w-[440px] text-[15px] leading-[1.7] text-slate-400">
            Hỏi Finmate như đang trò chuyện với một người bạn hiểu rõ tài chính
            của bạn — mọi câu trả lời đều dựa trên đúng dữ liệu tài khoản của
            bạn, không phải suy đoán.
          </p>

          <div className="mt-[22px] flex flex-col gap-3">
            {checklist.map((item) => (
              <div key={item} className="flex items-start gap-2.5">
                <Check className="mt-0.5 h-[18px] w-[18px] shrink-0 text-emerald-500" strokeWidth={2.4} />
                <span className="text-[14.5px] text-slate-300">{item}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
