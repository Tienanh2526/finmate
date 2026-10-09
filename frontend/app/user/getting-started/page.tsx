"use client";

import { useRouter } from 'next/navigation';
import { Camera, FileSpreadsheet, Mic, Receipt, ShieldCheck, Sparkles } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';

const steps = [
  {
    icon: Mic,
    title: 'Nói chuyện trực tiếp bằng giọng nói',
    body: 'Bấm mic và nói như đang trò chuyện — "tôi vừa chi 50k ăn sáng", "tháng này chi nhiều nhất vào đâu". Finmate nghe, tự gửi, và đọc câu trả lời lại cho bạn.',
  },
  {
    icon: Camera,
    title: 'Chụp ảnh hóa đơn, khỏi gõ tay',
    body: 'Chụp hoặc tải ảnh hóa đơn — Finmate tự đọc số tiền, ngày, mô tả bằng OCR và điền sẵn giao dịch, bạn chỉ cần xem lại và xác nhận.',
  },
  {
    icon: ShieldCheck,
    title: 'AI không tự ý ghi gì cả',
    body: 'Mọi giao dịch và mục tiêu AI đề xuất đều dừng lại chờ bạn bấm duyệt trong khung chat — không có gì được lưu vào tài khoản của bạn nếu bạn chưa đồng ý. (Ngân sách thì áp dụng ngay, vì đó chỉ là hạn mức theo dõi, không di chuyển tiền hay ghi giao dịch nào.)',
  },
];

export default function GettingStarted() {
  const router = useRouter();
  const { fullName } = useAuth();

  return (
    <div className="p-6 space-y-6 max-w-4xl mx-auto">
      <div className="text-center pt-4">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-50 text-emerald-700 text-xs font-semibold uppercase tracking-wide mb-3">
          <Sparkles className="w-3.5 h-3.5" />
          Chào mừng đến với Finmate
        </div>
        <h1 className="text-2xl font-semibold text-slate-900">
          Xin chào{fullName ? `, ${fullName}` : ''}! Bắt đầu như thế nào?
        </h1>
        <p className="text-sm text-slate-500 mt-2 max-w-lg mx-auto">
          Chỉ mất 1 phút để hiểu cách Finmate hoạt động — sau đó bạn có thể bắt đầu theo bất kỳ cách nào phù hợp với bạn.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {steps.map((step, i) => (
          <div key={step.title} className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 hover-lift transition-fast">
            <div className="flex items-center gap-2 mb-3">
              <div className="w-9 h-9 rounded-lg bg-emerald-50 flex items-center justify-center flex-shrink-0">
                <step.icon className="w-5 h-5 text-emerald-600" />
              </div>
              <span className="text-xs font-mono text-slate-300 font-semibold">0{i + 1}</span>
            </div>
            <h3 className="font-semibold text-slate-900 text-sm mb-1.5">{step.title}</h3>
            <p className="text-xs text-slate-500 leading-relaxed">{step.body}</p>
          </div>
        ))}
      </div>

      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-6 hover-lift transition-fast">
        <p className="text-sm font-semibold text-slate-900 mb-1">Bạn muốn bắt đầu bằng cách nào?</p>
        <p className="text-xs text-slate-400 mb-4">Cả hai cách đều dùng được ngay — chọn cách nào tiện với bạn hơn, không có cách nào bắt buộc.</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <button onClick={() => router.push('/user/import-csv')}
            className="text-left flex items-start gap-3 p-4 rounded-xl border border-slate-200 hover:border-emerald-300 hover:bg-emerald-50/40 transition-fast group hover-lift">
            <div className="w-10 h-10 rounded-lg bg-violet-50 flex items-center justify-center flex-shrink-0">
              <FileSpreadsheet className="w-5 h-5 text-violet-600" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900 group-hover:text-emerald-700">Import file sao kê</p>
              <p className="text-xs text-slate-500 mt-0.5">Có sẵn file sao kê ngân hàng? Import một lần để có ngay dữ liệu thật cho biểu đồ và AI phân tích.</p>
            </div>
          </button>
          <button onClick={() => router.push('/user/ai-chat')}
            className="text-left flex items-start gap-3 p-4 rounded-xl border border-slate-200 hover:border-emerald-300 hover:bg-emerald-50/40 transition-fast group hover-lift">
            <div className="w-10 h-10 rounded-lg bg-emerald-50 flex items-center justify-center flex-shrink-0">
              <Receipt className="w-5 h-5 text-emerald-600" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900 group-hover:text-emerald-700">Trò chuyện với Finmate AI</p>
              <p className="text-xs text-slate-500 mt-0.5">Chưa có file sẵn cũng không sao — cứ nhắn giao dịch đầu tiên hoặc hỏi Finmate bất cứ điều gì.</p>
            </div>
          </button>
        </div>
      </div>

      <div className="text-center pb-2">
        <button onClick={() => router.push('/user/dashboard')}
          className="text-xs font-semibold text-slate-400 hover:text-slate-600 transition-fast">
          Bỏ qua, vào thẳng Tổng quan →
        </button>
      </div>
    </div>
  );
}
