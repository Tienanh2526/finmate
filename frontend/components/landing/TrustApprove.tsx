import { Check, ArrowRight, X } from "lucide-react";
import { Logo } from "./Logo";

const checklist = [
  "AI chỉ đọc dữ liệu của đúng tài khoản đang đăng nhập",
  "Không tự ý thêm, sửa hoặc xoá dữ liệu tài chính",
  "Dữ liệu chỉ thay đổi sau khi bạn bấm phê duyệt",
  "Từ chối đề xuất sẽ không làm thay đổi dữ liệu",
  "Không kết nối ngân hàng, chuyển tiền hay đầu tư thay bạn",
];

export function TrustApprove() {
  return (
    <div id="an-toan" className="border-t border-slate-100 bg-white">
      <div className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-16 px-6 py-24 lg:grid-cols-2">
        <div>
          <span className="mb-3.5 block text-[13px] font-bold uppercase tracking-wider text-emerald-700">
            An toàn &amp; minh bạch
          </span>
          <h2 className="font-landing-heading text-[36px] font-extrabold leading-[1.2] tracking-tight text-navy">
            AI đề xuất,
            <br />
            bạn phê duyệt.
          </h2>
          <p className="mt-[18px] max-w-[440px] text-[15.5px] leading-[1.7] text-muted">
            Finmate không âm thầm thay đổi dữ liệu. Mỗi hành động do AI đề xuất
            đều hiển thị nội dung, giá trị và lý do để bạn xem trước.
          </p>

          <div className="mt-6 flex flex-col gap-3">
            {checklist.map((item) => (
              <div key={item} className="flex items-start gap-2.5">
                <Check className="mt-0.5 h-[18px] w-[18px] shrink-0 text-emerald-600" strokeWidth={2.4} />
                <span className="text-[14.5px] text-slate-700">{item}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-[22px] border border-slate-100 bg-white p-[26px] shadow-[0_1px_2px_rgba(15,23,42,0.06),0_8px_24px_rgba(15,23,42,0.08)]">
          <div className="flex items-center gap-3 border-b border-slate-100 pb-4">
            <Logo size={38} withWordmark={false} />
            <div>
              <div className="text-[15px] font-bold text-navy">Xem trước thay đổi</div>
              <div className="text-[12.5px] text-muted">Finmate đang chờ quyết định của bạn</div>
            </div>
            <X className="ml-auto h-[18px] w-[18px] text-slate-300" />
          </div>

          <div className="mt-[18px]">
            <div className="text-[11px] font-bold uppercase tracking-wide text-muted">
              Hành động được đề xuất
            </div>
            <div className="mt-1.5 text-[17px] font-bold text-navy">Thay đổi ngân sách Ăn uống</div>
          </div>

          <div className="mt-4 grid grid-cols-[1fr_auto_1fr] items-center gap-2.5">
            <div className="rounded-xl border border-slate-100 px-3.5 py-3">
              <div className="text-[10.5px] font-bold uppercase tracking-wide text-muted">Hiện tại</div>
              <div className="mt-1 text-base font-bold text-navy">1.000.000 đ</div>
            </div>
            <ArrowRight className="h-4 w-4 text-slate-400" />
            <div className="rounded-xl border border-emerald-200 bg-[#effcf7] px-3.5 py-3">
              <div className="text-[10.5px] font-bold uppercase tracking-wide text-emerald-700">Đề xuất</div>
              <div className="mt-1 text-base font-bold text-emerald-700">300.000 đ</div>
            </div>
          </div>

          <div className="mt-3.5 rounded-2xl bg-surface p-4">
            <div className="text-[13px] font-bold text-navy">✦ Vì sao Finmate đề xuất?</div>
            <p className="mt-1.5 text-[13px] leading-relaxed text-muted">
              Giúp bạn bù phần còn thiếu và đạt mục tiêu tiết kiệm cuối tháng.
            </p>
          </div>

          <div className="mt-[18px] flex justify-end gap-2.5">
            <button
              type="button"
              className="inline-flex h-[42px] items-center justify-center rounded-xl border border-slate-200 bg-white px-[18px] text-sm font-semibold text-slate-700"
            >
              Từ chối
            </button>
            <button
              type="button"
              className="inline-flex h-[42px] items-center justify-center rounded-xl bg-emerald-600 px-[18px] text-sm font-semibold text-white hover:bg-emerald-700"
            >
              ✓ Phê duyệt thay đổi
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
