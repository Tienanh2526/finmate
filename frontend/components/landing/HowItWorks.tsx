const steps = [
  {
    number: 1,
    title: "Liên kết hoặc nhập giao dịch",
    description: "Kết nối tài khoản ngân hàng qua SePay hoặc tải lên sao kê CSV/Excel.",
    accent: false,
  },
  {
    number: 2,
    title: "AI phân loại & phân tích",
    description:
      "Finmate tự gắn danh mục, phát hiện chi tiêu định kỳ và tính toán số liệu bằng công thức thật.",
    accent: false,
  },
  {
    number: 3,
    title: "Bạn xem & duyệt đề xuất",
    description:
      "Nhận đề xuất ngân sách, cảnh báo hoặc phân loại — bạn luôn là người quyết định cuối cùng.",
    accent: true,
  },
];

export function HowItWorks() {
  return (
    <div id="how" className="border-y border-slate-100 bg-white">
      <div className="mx-auto max-w-6xl px-6 py-24">
        <div className="mx-auto mb-14 max-w-xl text-center">
          <h2 className="font-landing-heading text-[34px] font-extrabold tracking-tight text-navy">
            Cách hoạt động
          </h2>
          <p className="mt-3 text-[15px] text-muted">
            Ba bước đơn giản, bạn luôn nắm quyền kiểm soát cuối cùng.
          </p>
        </div>

        <div className="relative grid grid-cols-1 gap-10 sm:grid-cols-3">
          <div
            className="absolute left-[16.6%] right-[16.6%] top-6 hidden h-0.5 sm:block"
            style={{
              backgroundImage: "repeating-linear-gradient(90deg, #e2e8f0 0 8px, transparent 8px 16px)",
            }}
          />

          {steps.map((step) => (
            <div key={step.number} className="relative z-10 text-center">
              <div
                className={`font-landing-heading mx-auto mb-[18px] flex h-12 w-12 items-center justify-center rounded-full text-lg font-bold text-white ${
                  step.accent ? "bg-emerald-600" : "bg-navy"
                }`}
              >
                {step.number}
              </div>
              <h3 className="text-base font-bold text-navy">{step.title}</h3>
              <p className="mx-auto mt-2 max-w-[280px] text-sm leading-relaxed text-muted">
                {step.description}
              </p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
