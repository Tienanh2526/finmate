import { Bot } from "lucide-react";

export function Hero() {
  return (
    <div className="relative overflow-hidden bg-gradient-to-br from-[#079668] to-[#047453]">
      <div className="pointer-events-none absolute -left-10 -top-16 h-72 w-72 animate-orb-drift rounded-full bg-white opacity-40 blur-[60px]" />
      <div className="pointer-events-none absolute -right-10 bottom-[-40px] h-56 w-56 animate-orb-drift rounded-full bg-emerald-200 opacity-40 blur-[60px] [animation-delay:6s]" />
      <div className="pointer-events-none absolute right-56 top-28 h-40 w-40 animate-orb-drift rounded-full bg-white opacity-30 blur-[50px] [animation-delay:12s]" />

      <div className="relative mx-auto grid max-w-6xl grid-cols-1 items-center gap-14 px-6 py-24 lg:grid-cols-[1.05fr_0.95fr] lg:py-28">
        <div>
          <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/15 px-3.5 py-1.5">
            <Bot className="h-3.5 w-3.5 text-emerald-200" />
            <span className="text-[13px] font-medium text-emerald-100">
              Trợ lý tài chính cá nhân bằng AI
            </span>
          </div>

          <h1 className="font-landing-heading text-4xl font-extrabold leading-[1.15] tracking-tight text-white sm:text-5xl">
            Hiểu dòng tiền.
            <br />
            Làm chủ tài chính.
          </h1>

          <p className="mt-5 max-w-[480px] text-[17px] leading-relaxed text-emerald-50">
            Hết tháng không biết tiền đi đâu? Finmate tự động phân loại giao dịch,
            theo dõi ngân sách và chủ động nhắc bạn trước khi vượt chi — để bạn
            luôn biết tiền của mình đang ở đâu.
          </p>

          <div className="mt-8 flex flex-wrap gap-3.5">
            <a
              href="/register"
              className="inline-flex h-12 items-center justify-center rounded-xl bg-white px-6 text-[15px] font-semibold text-emerald-700 transition-colors hover:bg-emerald-50"
            >
              Dùng thử miễn phí
            </a>
            <a
              href="#how"
              className="inline-flex h-12 items-center justify-center rounded-xl border border-white/35 bg-transparent px-6 text-[15px] font-semibold text-slate-100 transition-colors hover:bg-white/10 hover:text-white"
            >
              Xem cách hoạt động
            </a>
          </div>

          <p className="mt-4 text-[13px] text-emerald-200">
            Miễn phí bắt đầu · Không cần thẻ tín dụng
          </p>
        </div>

        <div className="relative flex items-center justify-center lg:justify-end">
          <img
            src="/hero-dashboard-laptop.png"
            alt="Dashboard quản lý tài chính Finmate hiển thị trên máy tính"
            width={1536}
            height={1024}
            className="h-auto w-full max-w-[620px] drop-shadow-[0_24px_36px_rgba(3,45,31,0.28)]"
          />
        </div>
      </div>
    </div>
  );
}
