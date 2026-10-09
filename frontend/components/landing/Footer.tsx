import { Logo } from "./Logo";

const columns = [
  {
    title: "Sản phẩm",
    links: [
      { label: "Tính năng", href: "#features" },
      { label: "Cách hoạt động", href: "#how" },
      { label: "An toàn", href: "#an-toan" },
    ],
  },
  {
    title: "Hỗ trợ",
    links: [
      { label: "Câu hỏi thường gặp", href: "#faq" },
      { label: "Liên hệ", href: "#" },
    ],
  },
  {
    title: "Pháp lý",
    links: [
      { label: "Chính sách riêng tư", href: "#" },
      { label: "Điều khoản sử dụng", href: "#" },
    ],
  },
];

export function Footer() {
  return (
    <div className="bg-navy">
      <div className="mx-auto px-6 pb-8 pt-16 max-w-6xl">
        <div className="grid grid-cols-1 gap-8 sm:grid-cols-[1.4fr_1fr_1fr_1fr]">
          <div>
            <Logo size={32} wordmarkClassName="text-base text-white" />
            <p className="mt-3.5 max-w-[260px] text-[13.5px] leading-relaxed text-slate-400">
              Trợ lý tài chính cá nhân thông minh, giúp bạn hiểu và làm chủ dòng tiền.
            </p>
          </div>

          {columns.map((column) => (
            <div key={column.title}>
              <div className="text-sm font-bold text-white">{column.title}</div>
              <div className="mt-3.5 flex flex-col gap-2.5">
                {column.links.map((link) => (
                  <a key={link.label} href={link.href} className="text-[13.5px] text-slate-400 hover:text-white">
                    {link.label}
                  </a>
                ))}
              </div>
            </div>
          ))}
        </div>

        <div className="mt-11 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.08] pt-6">
          <span className="text-[13px] text-slate-500">© 2026 Finmate – Team 212</span>
          <span className="text-[13px] text-slate-500">
            Finmate hỗ trợ quản lý chi tiêu và không thay thế tư vấn tài chính chuyên nghiệp.
          </span>
        </div>
      </div>
    </div>
  );
}
