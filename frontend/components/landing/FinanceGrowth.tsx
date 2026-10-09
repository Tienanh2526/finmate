import { ArrowRight, Check } from "lucide-react";

const highlights = [
  "Nhìn thấy xu hướng thu chi theo thời gian",
  "Theo dõi ngân sách và mục tiêu trong một nơi",
  "Nhận gợi ý từ AI, bạn luôn là người duyệt cuối",
];

export function FinanceGrowth() {
  return (
    <section className="relative overflow-hidden border-y border-emerald-100 bg-gradient-to-br from-[#effcf7] via-white to-[#f3fbf7]">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-28 top-10 h-72 w-72 rounded-full bg-emerald-200/35 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-20 bottom-0 h-64 w-64 rounded-full bg-amber-100/45 blur-3xl"
      />

      <div className="relative mx-auto grid max-w-6xl items-center gap-10 px-6 py-16 lg:grid-cols-[1.08fr_0.92fr] lg:gap-16 lg:py-20">
        <div className="relative mx-auto w-full max-w-[610px]">
          <div className="absolute inset-x-[8%] bottom-[5%] h-[28%] rounded-full bg-emerald-300/25 blur-3xl" />
          <img
            src="/landing-finance-growth.png"
            alt="Mascot Finmate minh hoạ các biểu đồ tăng trưởng tài chính"
            width={1572}
            height={1001}
            className="relative h-auto w-full drop-shadow-[0_24px_40px_rgba(4,116,83,0.16)]"
          />
        </div>

        <div className="max-w-[500px]">
          <span className="inline-flex rounded-full border border-emerald-200 bg-white/80 px-3 py-1.5 text-xs font-bold uppercase tracking-[0.14em] text-emerald-700 shadow-sm">
            Bức tranh tài chính của bạn
          </span>
          <h2 className="font-landing-heading mt-5 text-[32px] font-extrabold leading-tight tracking-tight text-navy sm:text-[38px]">
            Biến những con số rời rạc thành quyết định rõ ràng.
          </h2>
          <p className="mt-5 text-[15px] leading-7 text-muted">
            Finmate gom giao dịch, ngân sách và mục tiêu vào một góc nhìn dễ hiểu để bạn biết điều gì đang diễn ra và nên làm gì tiếp theo.
          </p>

          <ul className="mt-7 space-y-3.5">
            {highlights.map((highlight) => (
              <li key={highlight} className="flex items-start gap-3 text-sm font-medium leading-6 text-slate-700">
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
                  <Check className="h-3.5 w-3.5" strokeWidth={2.5} />
                </span>
                {highlight}
              </li>
            ))}
          </ul>

          <a
            href="/register"
            className="mt-8 inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-emerald-600 px-5 text-sm font-semibold text-white shadow-[0_10px_24px_rgba(5,150,105,0.22)] transition hover:bg-emerald-700"
          >
            Bắt đầu quản lý tài chính
            <ArrowRight className="h-4 w-4" />
          </a>
        </div>
      </div>
    </section>
  );
}
