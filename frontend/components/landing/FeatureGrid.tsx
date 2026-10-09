import { MessageSquareText, FileSpreadsheet, ScanLine, Target, ShieldCheck, Landmark } from "lucide-react";
import type { LucideIcon } from "lucide-react";

interface Feature {
  icon: LucideIcon;
  title: string;
  description: string;
  demo?: boolean;
}

const features: Feature[] = [
  {
    icon: MessageSquareText,
    title: "AI Agent trò chuyện 24/7",
    description:
      "Hỏi bất cứ điều gì về chi tiêu, ngân sách, mục tiêu — Finmate trả lời bằng số liệu thật, có trích dẫn nguồn.",
  },
  {
    icon: FileSpreadsheet,
    title: "Import sao kê tự động",
    description:
      "Tải file CSV/Excel từ ngân hàng, AI tự nhận diện và phân loại từng giao dịch trong vài giây.",
  },
  {
    icon: ScanLine,
    title: "Quét hoá đơn bằng camera",
    description: "Chụp ảnh hoá đơn, AI tự trích xuất số tiền và danh mục — không cần nhập tay.",
  },
  {
    icon: Target,
    title: "Ngân sách & mục tiêu tiết kiệm",
    description:
      "Đặt hạn mức chi tiêu, Finmate chủ động cảnh báo khi bạn chạm mốc 90% và 100%.",
  },
  {
    icon: ShieldCheck,
    title: "Bạn luôn là người quyết định",
    description:
      "Mọi đề xuất của AI đều cần bạn duyệt trước khi được ghi vào hệ thống — không có gì tự động thay đổi số liệu của bạn.",
  },
  {
    icon: Landmark,
    title: "Kết nối ngân hàng an toàn",
    description:
      "Đồng bộ giao dịch trực tiếp từ tài khoản ngân hàng qua SePay, cập nhật theo thời gian thực.",
    demo: true,
  },
];

export function FeatureGrid() {
  return (
    <div id="features" className="mx-auto max-w-6xl px-6 py-24">
      <div className="mx-auto mb-14 max-w-xl text-center">
        <h2 className="font-landing-heading text-[34px] font-extrabold tracking-tight text-navy">
          Mọi thứ bạn cần để hiểu chi tiêu của mình
        </h2>
      </div>

      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {features.map((feature) => (
          <div
            key={feature.title}
            className="relative rounded-2xl border border-slate-100 bg-white p-6 shadow-[0_1px_2px_rgba(15,23,42,0.06),0_8px_24px_rgba(15,23,42,0.06)]"
          >
            {feature.demo && (
              <span className="absolute right-5 top-5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-[3px] text-[11px] font-bold uppercase tracking-wide text-amber-700">
                Demo
              </span>
            )}
            <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-[#effcf7]">
              <feature.icon className="h-[22px] w-[22px] text-emerald-700" strokeWidth={1.8} />
            </div>
            <h3 className="text-[17px] font-bold text-navy">{feature.title}</h3>
            <p className="mt-2 text-sm leading-relaxed text-muted">{feature.description}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
