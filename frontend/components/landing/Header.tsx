import { Logo } from "./Logo";

const links = [
  { href: "#features", label: "Tính năng" },
  { href: "#how", label: "Cách hoạt động" },
  { href: "#pricing", label: "Bảng giá" },
  { href: "#an-toan", label: "An toàn" },
  { href: "#faq", label: "Câu hỏi thường gặp" },
];

export function Header() {
  return (
    <div className="sticky top-0 z-40 border-b border-slate-100 bg-white/90 backdrop-blur-sm">
      <div className="mx-auto flex h-[72px] max-w-6xl items-center justify-between px-6">
        <Logo size={40} wordmarkClassName="text-xl text-navy" />

        <nav className="hidden items-center gap-8 md:flex">
          {links.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="text-sm font-medium text-slate-600 transition-colors hover:text-emerald-700"
            >
              {link.label}
            </a>
          ))}
        </nav>

        <a
          href="/register"
          className="inline-flex h-[42px] items-center justify-center rounded-xl bg-emerald-600 px-5 text-sm font-semibold text-white transition-colors hover:bg-emerald-700"
        >
          Dùng thử miễn phí
        </a>
      </div>
    </div>
  );
}
