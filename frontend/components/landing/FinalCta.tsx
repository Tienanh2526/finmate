export function FinalCta() {
  return (
    <div id="cta" className="relative overflow-hidden bg-gradient-to-br from-[#079668] to-[#047453]">
      <div className="pointer-events-none absolute -top-16 left-[10%] h-60 w-60 animate-orb-drift rounded-full bg-white opacity-30 blur-[60px] [animation-delay:2s]" />

      <div className="relative mx-auto max-w-6xl px-6 py-20 text-center">
        <h2 className="font-landing-heading text-[32px] font-extrabold tracking-tight text-white">
          Sẵn sàng hiểu rõ dòng tiền của bạn?
        </h2>
        <p className="mt-3 text-[15.5px] text-emerald-50">
          Bắt đầu miễn phí — không cần thẻ tín dụng.
        </p>
        <div className="mt-7">
          <a
            href="/register"
            className="inline-flex h-12 items-center justify-center rounded-xl bg-white px-8 text-[15px] font-semibold text-emerald-700 transition-colors hover:bg-emerald-50"
          >
            Dùng thử miễn phí
          </a>
        </div>
      </div>
    </div>
  );
}
