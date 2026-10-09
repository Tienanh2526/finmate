"use client";

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  type Budget, type Category, type Goal, type RecurringTransaction, type Transaction,
  apiGetMe, confirmRecurringTransaction, dismissRecurringTransaction, getWallet, listBudgets, listCategories,
  listGoals, listRecurringTransactions, listTransactions,
} from '@/lib/api';
import {
  type Insight, buildInsights, computeCashFlow, computeSafeToSpend, estimateNextPayday,
  groupByMonth, groupExpensesByCategory, monthShortLabel,
} from '@/lib/analytics';
import { askFinmateAi } from '@/lib/chatHandoff';

const fmt = (n: number) => (n < 0 ? '-' : '') + Math.abs(n).toLocaleString('vi-VN') + 'đ';
const monthLabel = (ym: string) => {
  const [y, m] = ym.split('-');
  return `Tháng ${Number(m)}/${y}`;
};
const formatShortDate = (iso: string) => {
  const [, m, d] = iso.split('-');
  return `${d}/${m}`;
};
const freqLabel = (f: RecurringTransaction['frequency']) => f === 'monthly' ? 'Hàng tháng' : f === 'quarterly' ? 'Hàng quý' : 'Hàng năm';
const currentPeriod = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
};
const todayStr = () => new Date().toISOString().slice(0, 10);

// ---- icons ----
const ic = { width: 15, height: 15, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
function WalletIcon() { return <svg {...ic}><rect x="3" y="6" width="18" height="13" rx="2.5" /><path d="M3 10h18" /><path d="M16 14.2h2.2" /></svg>; }
function TargetIcon() { return <svg {...ic}><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="3" /></svg>; }
function ChartIcon() { return <svg {...ic}><path d="M4 19V9M11 19V4M18 19v-6" /></svg>; }
function ImportIcon() { return <svg {...ic}><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4" /><polyline points="7,10 12,15 17,10" /><line x1="12" y1="15" x2="12" y2="3" /></svg>; }
function ChevronDownIcon() { return <svg {...ic} strokeWidth={2}><path d="m6 9 6 6 6-6" /></svg>; }
function ArrowUpIcon() { return <svg {...ic} strokeWidth={2.4}><path d="M12 19V5M5 12l7-7 7 7" /></svg>; }
function ChatIcon() { return <svg {...ic}><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z" /></svg>; }
function RepeatIcon() { return <svg {...ic}><path d="M17 2l4 4-4 4" /><path d="M3 11V9a4 4 0 014-4h14" /><path d="M7 22l-4-4 4-4" /><path d="M21 13v2a4 4 0 01-4 4H3" /></svg>; }
function CalendarIcon() { return <svg {...ic}><rect x="3" y="4" width="18" height="18" rx="2" /><path d="M16 2v4M8 2v4M3 10h18" /></svg>; }
function AlertBellIcon() {
  return (
    <svg {...ic}>
      <path d="M6 8a6 6 0 0 1 12 0c0 4.5 1.5 6 2 6.5H4c.5-.5 2-2 2-6.5z" />
      <path d="M10.3 19a1.8 1.8 0 0 0 3.4 0" />
      <circle cx="18" cy="6" r="3" fill="currentColor" stroke="none" />
    </svg>
  );
}
function ArrowRightIcon() { return <svg {...ic} strokeWidth={2.2}><path d="M5 12h14M13 6l6 6-6 6" /></svg>; }
function TrendUpIcon() { return <svg {...ic}><path d="M12 19V5M5 12l7-7 7 7" /></svg>; }
function PieIcon() { return <svg {...ic}><path d="M21 12A9 9 0 1 1 12 3" /><path d="M21 12 12 12 12 3a9 9 0 0 1 9 9Z" /></svg>; }
function ShieldIcon() { return <svg {...ic}><path d="M12 3 5 6v5c0 4.5 3 8 7 9 4-1 7-4.5 7-9V6l-7-3Z" /><path d="m9 12 2 2 4-4" /></svg>; }
function InfoIcon() { return <svg {...ic}><circle cx="12" cy="12" r="9" /><path d="M12 16v-4" /><circle cx="12" cy="8.2" r="0.6" fill="currentColor" /></svg>; }

function RecurringCard({
  items, monthlyTotal, onConfirm, onDismiss,
}: {
  items: RecurringTransaction[];
  monthlyTotal: number;
  onConfirm: (id: number) => void;
  onDismiss: (id: number) => void;
}) {
  const pending = items.filter(r => r.status === 'pending_confirmation');
  const confirmed = items
    .filter(r => r.status === 'confirmed')
    .sort((a, b) => a.next_expected_date.localeCompare(b.next_expected_date));

  return (
    <div className="bg-white border border-slate-100 shadow-sm rounded-[20px] p-[18px] hover-lift transition-fast">
      <div className="flex items-center justify-between mb-3">
        <span className="text-[13.5px] font-semibold text-slate-900 flex items-center gap-2 text-slate-400"><RepeatIcon /><span className="text-slate-900">Giao dịch định kỳ</span></span>
        <div className="flex items-center gap-2.5 flex-shrink-0">
          {monthlyTotal > 0 && <span className="text-[11.5px] text-slate-400">Cố định <b className="text-slate-900 font-semibold">{fmt(monthlyTotal)}</b>/tháng</span>}
          {pending.length > 0 && (
            <span className="text-[11px] font-bold px-2.5 py-[3px] rounded-full text-amber-600 bg-amber-50">{pending.length} chờ xác nhận</span>
          )}
        </div>
      </div>

      {pending.length > 0 && (
        <div className="space-y-2 mb-3">
          {pending.map(r => (
            <div key={r.id} className="flex items-center justify-between gap-3 p-2.5 rounded-xl bg-amber-50/60 border border-amber-100">
              <div className="min-w-0">
                <p className="text-[12.5px] font-semibold text-slate-900 truncate">{r.description}</p>
                <p className="text-[11px] text-slate-500">{freqLabel(r.frequency)} · {r.occurrence_count} lần phát hiện · {fmt(r.amount)}</p>
              </div>
              <div className="flex items-center gap-1.5 flex-shrink-0">
                <button onClick={() => onConfirm(r.id)} title="Xác nhận"
                  className="w-7 h-7 rounded-lg bg-rhythm-400 text-white flex items-center justify-center hover:bg-rhythm-900 transition-fast hover-lift-sm">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round"><path d="M20 6L9 17l-5-5" /></svg>
                </button>
                <button onClick={() => onDismiss(r.id)} title="Bỏ qua"
                  className="w-7 h-7 rounded-lg bg-slate-100 text-slate-400 flex items-center justify-center hover:bg-slate-200 transition-fast hover-lift-sm">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><path d="M18 6 6 18M6 6l12 12" /></svg>
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {confirmed.length > 0 && (
        <div className={`space-y-1.5 ${pending.length > 0 ? 'pt-3 border-t border-slate-100' : ''}`}>
          {confirmed.slice(0, 5).map(r => (
            <div key={r.id} className="flex items-center justify-between text-[12px] gap-2">
              <span className="text-slate-600 truncate">{r.description}</span>
              <span className="text-slate-400 flex-shrink-0">{fmt(r.amount)} · sắp tới {formatShortDate(r.next_expected_date)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Dashboard() {
  const router = useRouter();
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [recurring, setRecurring] = useState<RecurringTransaction[]>([]);
  const [paydayDayOfMonth, setPaydayDayOfMonth] = useState<number | null>(null);
  const [availableBalance, setAvailableBalance] = useState<number | null>(null);
  const [period, setPeriod] = useState(currentPeriod);
  const [showPeriodMenu, setShowPeriodMenu] = useState(false);
  const [showBreakdown, setShowBreakdown] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      setLoading(true);
      setError('');
      try {
        const [tx, cats, goalList, recurringList, me, wallet] = await Promise.all([
          listTransactions({ per_page: 500 }),
          listCategories(),
          listGoals(),
          listRecurringTransactions(),
          apiGetMe(),
          getWallet(),
        ]);
        setTransactions(tx);
        setCategories(cats);
        setGoals(goalList);
        setRecurring(recurringList.filter(r => r.status !== 'dismissed'));
        setPaydayDayOfMonth(me.payday_day_of_month);
        setAvailableBalance(wallet.available_balance);
        const newestTransactionPeriod = tx
          .map(item => item.tx_date.slice(0, 7))
          .sort((a, b) => b.localeCompare(a))[0];
        if (newestTransactionPeriod) setPeriod(newestTransactionPeriod);
      } catch {
        setError('Không thể tải dữ liệu tổng quan. Vui lòng kiểm tra kết nối tới máy chủ.');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    listBudgets(period).then(setBudgets).catch(() => setBudgets([]));
  }, [period]);

  const handleConfirmRecurring = async (id: number) => {
    try {
      const updated = await confirmRecurringTransaction(id);
      setRecurring(prev => prev.map(r => r.id === id ? updated : r));
    } catch {
      // best-effort — item stays pending in the UI if the request fails
    }
  };

  const handleDismissRecurring = async (id: number) => {
    try {
      await dismissRecurringTransaction(id);
      setRecurring(prev => prev.filter(r => r.id !== id));
    } catch {
      // best-effort — item stays visible if the request fails
    }
  };

  const monthBuckets = groupByMonth(transactions);
  const availablePeriods = monthBuckets.map(b => b.month).reverse();

  const currentMonthTx = transactions.filter(tx => tx.tx_date.startsWith(period));
  // Reuses groupByMonth's already-netted totals (linked refunds excluded from income,
  // their matching chi netted down) instead of re-summing raw amounts here.
  const currentBucket = monthBuckets.find(b => b.month === period);
  const totalIncome = currentBucket?.income ?? 0;
  const totalExpense = currentBucket?.expense ?? 0;

  const payday = estimateNextPayday(transactions, recurring, new Date(), paydayDayOfMonth);
  const cashFlow = computeCashFlow(transactions, recurring, goals, period);
  const safeToSpend = computeSafeToSpend(cashFlow, payday, availableBalance ?? undefined);
  const insights = buildInsights(transactions, categories, recurring, budgets, goals, period);

  const today = todayStr();
  const timelineBills = payday
    ? recurring
        .filter(r =>
          r.status === 'confirmed' && r.next_expected_date > today && r.next_expected_date <= payday.date &&
          !(r.type === 'thu' && r.next_expected_date === payday.date)
        )
        .sort((a, b) => a.next_expected_date.localeCompare(b.next_expected_date))
    : [];

  const topFlexibleCategories = groupExpensesByCategory(currentMonthTx, categories).slice(0, 3);
  const flowMax = Math.max(cashFlow.income, cashFlow.essential + cashFlow.goalTarget + cashFlow.flexible + Math.max(0, cashFlow.free), 1);

  const budgetHealth = budgets.map(b => ({ ...b, pct: b.limit_amount ? Math.round((b.spent / b.limit_amount) * 100) : 0 }));
  const onTrackCount = budgetHealth.filter(b => b.pct <= 100).length;
  const healthScore = budgetHealth.length ? Math.round((onTrackCount / budgetHealth.length) * 100) : null;
  const avgUsedPct = budgetHealth.length ? Math.round(budgetHealth.reduce((s, b) => s + b.pct, 0) / budgetHealth.length) : 0;
  const healthTier = healthScore === null ? null : healthScore >= 80 ? 'Tốt' : healthScore >= 60 ? 'Ổn' : 'Cần chú ý';

  const savingsBalance = totalIncome - totalExpense;
  const savingsRate = totalIncome ? Math.round((savingsBalance / totalIncome) * 100) : 0;
  const ringPct = Math.max(0, Math.min(100, savingsRate));

  const trendMonths = monthBuckets.slice(-6);
  const trendMax = Math.max(...trendMonths.map(b => Math.max(b.income, b.expense)), 1);

  const fullCategoryBreakdown = groupExpensesByCategory(currentMonthTx, categories);
  const topCategories = fullCategoryBreakdown.slice(0, 6);
  const otherCategoriesTotal = fullCategoryBreakdown.slice(6).reduce((s, c) => s + c.value, 0);
  // A real category can itself be named "Khác" — if it already made the top 6, fold the
  // overflow into it instead of appending a second segment with the same name (that
  // produced two donut slices both labeled "Khác" with a duplicate React key).
  const existingOtherIndex = topCategories.findIndex(c => c.name === 'Khác');
  const donutSegments = otherCategoriesTotal <= 0
    ? topCategories
    : existingOtherIndex !== -1
      ? topCategories.map((c, i) => (i === existingOtherIndex ? { ...c, value: c.value + otherCategoriesTotal } : c))
      : [...topCategories, { categoryId: null as number | null, name: 'Khác', value: otherCategoriesTotal, color: '#94a3b8' }];
  const DONUT_CIRC = 2 * Math.PI * 62;
  let donutCursor = 0;
  const donutArcs = donutSegments.map(seg => {
    const pct = totalExpense ? seg.value / totalExpense : 0;
    const dash = pct * DONUT_CIRC;
    const arc = { ...seg, pct, dash, offset: donutCursor };
    donutCursor += dash;
    return arc;
  });

  if (loading) {
    return <div className="p-6 text-center text-slate-400 text-sm">Đang tải dữ liệu tổng quan...</div>;
  }

  return (
    <div className="p-6 space-y-5 font-rhythm">
      {error && (
        <div className="px-4 py-3 rounded-xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      {/* HERO — "Nhịp tài chính hôm nay" */}
      <section className="relative rounded-[24px] overflow-hidden text-white p-7 sm:p-9" style={{ background: 'linear-gradient(135deg, #2E8B4F 0%, #1B5E20 100%)' }}>
        <div aria-hidden="true" className="pointer-events-none absolute -right-16 -top-20 h-64 w-64 rounded-full bg-rhythm-400/20 blur-3xl" />
        <div aria-hidden="true" className="pointer-events-none absolute -left-10 -bottom-24 h-56 w-56 rounded-full bg-rhythm-200/10 blur-3xl" />
        <div className="relative z-10">
          {safeToSpend ? (
            <>
              <p className="text-rhythm-200 text-[13px] font-medium flex items-center gap-1.5">
                <CalendarIcon /> Còn {safeToSpend.daysUntilPayday} ngày tới kỳ lương
                {payday?.source === 'estimated' && <span className="text-white/40">(ước tính từ lịch sử thu nhập)</span>}
                {payday?.source === 'declared' && <span className="text-white/40">(bạn đã đặt)</span>}
              </p>
              <p className="mt-2 text-3xl sm:text-[38px] font-extrabold tracking-tight text-balance">
                Có thể chi khoảng <span className="text-rhythm-200">{fmt(safeToSpend.perDay)}</span>/ngày
              </p>
              <p className="mt-2 text-white/70 text-[14px] leading-relaxed max-w-xl">
                Đã giữ chỗ {fmt(cashFlow.essential)} cho hóa đơn cố định
                {cashFlow.goalTarget > 0 && <> và {fmt(cashFlow.goalTarget)} cho mục tiêu tiết kiệm</>} — phần còn lại vẫn đủ nếu bạn giữ đúng nhịp này.
                {safeToSpend.limitedByGoalCommitment && (
                  <> Con số này đã trừ tiền đang cam kết cho các mục tiêu có hạn — xem chi tiết ở trang Ví.</>
                )}
              </p>
            </>
          ) : (
            <>
              <p className="text-rhythm-200 text-[13px] font-medium flex items-center gap-1.5"><CalendarIcon /> Nhịp tài chính hôm nay</p>
              <p className="mt-2 text-2xl sm:text-[28px] font-bold tracking-tight text-balance">Chưa đủ dữ liệu thu nhập để dự đoán kỳ lương</p>
              <p className="mt-2 text-white/70 text-[14px] leading-relaxed max-w-xl">
                Cho Finmate biết ngày nhận lương ở Cài đặt (hoặc nhắn trong chat, ví dụ &quot;lương tôi vào ngày 25 hàng tháng&quot;) để bắt đầu ngay — hoặc ghi nhận thêm ít nhất 2 khoản thu để Finmate tự ước tính.
              </p>
            </>
          )}
          <div className="mt-5 flex flex-wrap gap-2.5">
            {!payday && (
              <button onClick={() => router.push('/user/settings')}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-rhythm-400 text-rhythm-900 text-[12.5px] font-semibold hover:bg-rhythm-200 transition-colors">
                <CalendarIcon /> Đặt ngày nhận lương
              </button>
            )}
            <button onClick={() => router.push('/user/ai-chat')}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white/10 border border-white/20 backdrop-blur-md text-white/80 text-[12.5px] hover:bg-white/[0.16] hover:text-white transition-colors">
              <ChatIcon /> Hỏi Finmate AI vì sao
            </button>
            {safeToSpend && (
              <button onClick={() => setShowBreakdown(v => !v)}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-transparent border border-white/25 text-white/80 text-[12.5px] hover:bg-white/10 hover:text-white transition-colors">
                <InfoIcon /> {showBreakdown ? 'Ẩn cách tính' : 'Xem cách tính'}
              </button>
            )}
          </div>

          {safeToSpend && showBreakdown && (
            <div className="mt-4 max-w-[420px] rounded-2xl bg-white/[0.08] border border-white/15 p-5">
              <p className="text-[11.5px] font-semibold text-rhythm-200 uppercase tracking-wide mb-3">Cách Finmate tính ra con số này</p>
              <div className="flex items-center justify-between py-1.5 text-[13.5px]">
                <span className="text-white/70">Thu nhập {monthLabel(period).toLowerCase()}</span>
                <span className="font-semibold">{fmt(cashFlow.income)}</span>
              </div>
              <div className="flex items-center justify-between py-1.5 text-[13.5px] border-t border-white/10">
                <span className="text-white/70">− Hóa đơn cố định</span>
                <span className="font-semibold">{fmt(cashFlow.essential)}</span>
              </div>
              <div className="flex items-center justify-between py-1.5 text-[13.5px] border-t border-white/10">
                <span className="text-white/70">− Mục tiêu tiết kiệm</span>
                <span className="font-semibold">{fmt(cashFlow.goalTarget)}</span>
              </div>
              <div className="flex items-center justify-between py-1.5 text-[13.5px] border-t border-white/10">
                <span className="text-white/70">− Đã chi tiêu linh hoạt</span>
                <span className="font-semibold">{fmt(cashFlow.flexible)}</span>
              </div>
              <div className="flex items-center justify-between py-2 text-[13.5px] border-t border-white/25 mt-1">
                <span className="text-rhythm-200 font-semibold">= Còn tự do</span>
                <span className="font-bold text-rhythm-200">{fmt(cashFlow.free)}</span>
              </div>
              <div className="flex items-center justify-between py-1.5 text-[13.5px]">
                <span className="text-white/70">÷ {safeToSpend.daysUntilPayday} ngày còn lại tới lương</span>
                <span className="font-bold">≈ {fmt(safeToSpend.perDay)}/ngày</span>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* TIMELINE — hôm nay đến kỳ lương. Chỉ hiện khi có ít nhất 1 hóa đơn để vẽ giữa hai
      mốc — nếu không, đây chỉ là 2 chấm lặp lại đúng số liệu đã có trên hero, không thêm
      thông tin gì. */}
      {payday && timelineBills.length > 0 && (
        <section className="bg-white border border-slate-100 shadow-sm rounded-[20px] p-[18px] overflow-x-auto">
          <div className="flex items-center gap-1.5 mb-4">
            <span className="text-[13.5px] font-semibold text-slate-900">Từ hôm nay đến ngày nhận lương</span>
          </div>
          <div className="relative flex items-start min-w-[520px] px-2">
            <div aria-hidden="true" className="absolute left-6 right-6 top-[7px] h-[2px] bg-slate-100" />
            <div className="relative flex flex-col items-center flex-shrink-0" style={{ width: `${100 / (timelineBills.length + 2)}%` }}>
              <span className="w-3.5 h-3.5 rounded-full bg-slate-900 ring-4 ring-white z-10" />
              <span className="mt-2.5 text-[12px] font-semibold text-slate-900">Hôm nay</span>
              <span className="text-[11px] text-slate-400">{fmt(safeToSpend?.perDay ?? 0)}/ngày</span>
            </div>
            {timelineBills.map(r => (
              <div key={r.id} className="relative flex flex-col items-center flex-shrink-0" style={{ width: `${100 / (timelineBills.length + 2)}%` }}>
                <span className="w-3.5 h-3.5 rounded-full bg-amber-400 ring-4 ring-white z-10" />
                <span className="mt-2.5 text-[12px] font-medium text-slate-700 truncate max-w-full px-1">{r.description}</span>
                <span className="text-[11px] text-slate-400">{formatShortDate(r.next_expected_date)} · {fmt(-r.amount)}</span>
              </div>
            ))}
            <div className="relative flex flex-col items-center flex-shrink-0" style={{ width: `${100 / (timelineBills.length + 2)}%` }}>
              <span className="w-3.5 h-3.5 rounded-full bg-rhythm-400 ring-4 ring-white z-10" />
              <span className="mt-2.5 text-[12px] font-semibold text-rhythm-900">Ngày nhận lương</span>
              <span className="text-[11px] text-slate-400">{formatShortDate(payday.date)}</span>
            </div>
          </div>
        </section>
      )}

      {/* INSIGHTS — "Điều cần chú ý", đưa lên đầu vì đây là thông tin hành động được
      nhiều nhất trên trang: cảnh báo vượt ngân sách nên thấy ngay, không phải cuộn hết
      các biểu đồ khác mới thấy. */}
      {insights.length > 0 && (
        <section className="bg-white border border-slate-100 shadow-sm rounded-[20px] p-[18px] hover-lift transition-fast">
          <span className="text-[13.5px] font-semibold text-slate-900 flex items-center gap-2 mb-3.5"><AlertBellIcon /> Điều cần chú ý</span>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {insights.map((insight: Insight) => (
              <div key={insight.id} className="rounded-2xl border border-amber-100 bg-amber-50/50 p-3.5 hover-lift transition-fast">
                <p className="text-[12.5px] font-semibold text-slate-900">{insight.message}</p>
                <p className="text-[11.5px] text-slate-500 mt-1 leading-relaxed">{insight.evidence}</p>
                <div className="mt-2.5 flex items-center gap-2 flex-wrap">
                  <button
                    onClick={() => askFinmateAi(router, `${insight.message} (${insight.evidence}). Tôi nên làm gì?`)}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11.5px] font-semibold text-white bg-gradient-to-r from-emerald-500 to-emerald-600 shadow-sm shadow-emerald-500/30 hover:shadow-md hover:shadow-emerald-500/40 hover:from-emerald-500 hover:to-emerald-700 transition-all">
                    <ChatIcon /> Hỏi Finmate AI
                  </button>
                  <button onClick={() => router.push(insight.action.href)}
                    className="inline-flex items-center gap-1 text-[11.5px] font-semibold text-rhythm-900 hover:underline">
                    {insight.action.label} <ArrowRightIcon />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* TOOLBAR */}
      <div className="flex items-center gap-2.5 flex-wrap">
        <div className="relative">
          <button onClick={() => setShowPeriodMenu(v => !v)}
            className="flex items-center gap-2 h-[38px] px-3.5 rounded-[10px] border border-slate-200 bg-white text-slate-500 text-[12.5px] font-medium hover:text-slate-900 hover:border-slate-300 transition-colors">
            {monthLabel(period)}
            <ChevronDownIcon />
          </button>
          {showPeriodMenu && (
            <div className="absolute left-0 top-full mt-1.5 z-20 min-w-[160px] rounded-xl border border-slate-100 bg-white shadow-xl py-1.5">
              {(availablePeriods.length ? availablePeriods : [period]).map(p => (
                <button key={p} onClick={() => { setPeriod(p); setShowPeriodMenu(false); }}
                  className={`w-full text-left px-3.5 py-2 text-[12.5px] transition-colors ${p === period ? 'text-rhythm-900 font-semibold' : 'text-slate-500 hover:text-slate-900'}`}>
                  {monthLabel(p)}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="flex-1" />
        <button onClick={() => router.push('/user/transactions')}
          className="h-[38px] px-4 rounded-[10px] bg-white border border-slate-200 text-slate-700 text-[12.5px] font-semibold flex items-center gap-2 hover:border-slate-300 transition-colors">
          <ArrowUpIcon /> Thêm giao dịch
        </button>
        <button onClick={() => router.push('/user/import-csv')}
          className="h-[38px] px-4 rounded-[10px] bg-white border border-slate-200 text-slate-700 text-[12.5px] font-semibold flex items-center gap-2 hover:border-slate-300 transition-colors">
          <ImportIcon /> Import sao kê
        </button>
        <button onClick={() => router.push('/user/reports')}
          className="h-[38px] px-4 rounded-[10px] bg-rhythm-900 text-white text-[12.5px] font-semibold flex items-center gap-2 hover:bg-rhythm-900/85 transition-all">
          <ChartIcon /> Xem báo cáo
        </button>
      </div>

      {/* CASH FLOW DIAGRAM */}
      <section className="bg-white border border-slate-100 shadow-sm rounded-[20px] p-[18px] hover-lift transition-fast">
        <div className="flex items-center justify-between mb-4">
          <span className="text-[13.5px] font-semibold text-slate-900 flex items-center gap-2"><WalletIcon /> Dòng tiền {monthLabel(period).toLowerCase()}</span>
          <span className="text-[11.5px] text-slate-400">Thu nhập {fmt(cashFlow.income)}</span>
        </div>

        <div className="h-3 rounded-full overflow-hidden bg-slate-100 flex gap-[2px] mb-4" role="img" aria-label="Phân bổ dòng tiền">
          {cashFlow.essential > 0 && <span style={{ width: `${(cashFlow.essential / flowMax) * 100}%` }} className="bg-rhythm-900" title={`Thiết yếu — ${fmt(cashFlow.essential)}`} />}
          {cashFlow.goalTarget > 0 && <span style={{ width: `${(cashFlow.goalTarget / flowMax) * 100}%` }} className="bg-rhythm-400" title={`Mục tiêu — ${fmt(cashFlow.goalTarget)}`} />}
          {cashFlow.flexible > 0 && <span style={{ width: `${(cashFlow.flexible / flowMax) * 100}%` }} className="bg-amber-400" title={`Linh hoạt — ${fmt(cashFlow.flexible)}`} />}
          {cashFlow.free > 0 && <span style={{ width: `${(cashFlow.free / flowMax) * 100}%` }} className="bg-slate-300" title={`Còn tự do — ${fmt(cashFlow.free)}`} />}
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
          <div>
            <div className="flex items-center gap-1.5 text-[11.5px] text-slate-500 mb-1"><span className="w-2 h-2 rounded-full bg-rhythm-900" />Thiết yếu</div>
            <p className="text-[15px] font-bold text-slate-900">{fmt(cashFlow.essential)}</p>
            <p className="text-[10.5px] text-slate-400">Hóa đơn định kỳ đã xác nhận</p>
          </div>
          <div>
            <div className="flex items-center gap-1.5 text-[11.5px] text-slate-500 mb-1"><span className="w-2 h-2 rounded-full bg-rhythm-400" />Mục tiêu</div>
            <p className="text-[15px] font-bold text-slate-900">{fmt(cashFlow.goalTarget)}</p>
            <p className="text-[10.5px] text-slate-400">Nhịp cần để đạt hạn mục tiêu</p>
          </div>
          <div>
            <div className="flex items-center gap-1.5 text-[11.5px] text-slate-500 mb-1"><span className="w-2 h-2 rounded-full bg-amber-400" />Linh hoạt</div>
            <p className="text-[15px] font-bold text-slate-900">{fmt(cashFlow.flexible)}</p>
            <p className="text-[10.5px] text-slate-400">
              {topFlexibleCategories.length > 0 ? topFlexibleCategories.map(c => c.name).join(', ') : 'Chi tiêu ngoài hóa đơn cố định'}
            </p>
          </div>
          <div>
            <div className="flex items-center gap-1.5 text-[11.5px] text-slate-500 mb-1"><span className="w-2 h-2 rounded-full bg-slate-300" />Còn tự do</div>
            <p className={`text-[15px] font-bold ${cashFlow.free >= 0 ? 'text-slate-900' : 'text-red-600'}`}>{fmt(cashFlow.free)}</p>
            <p className="text-[10.5px] text-slate-400">Sau thiết yếu, mục tiêu và chi tiêu thực tế</p>
          </div>
        </div>
      </section>

      {/* SAVINGS RATE + BUDGET HEALTH — compact score cards, minimal copy */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-[18px]">
        <section className="bg-white border border-slate-100 shadow-sm rounded-[20px] p-[18px] flex flex-col items-center text-center min-w-0 hover-lift transition-fast">
          <div className="flex items-center gap-2.5 mb-1 w-full">
            <div className="w-[30px] h-[30px] rounded-[9px] bg-rhythm-50 text-rhythm-900 flex items-center justify-center flex-shrink-0"><TargetIcon /></div>
            <span className="text-[13.5px] font-semibold text-slate-900">Tỷ lệ tiết kiệm</span>
          </div>
          <p className="text-[11px] text-slate-400 mb-3 w-full text-left ml-[38px]">So với thu nhập tháng này</p>
          <div className="relative w-[128px] h-[128px] my-1 mb-3.5">
            <svg viewBox="0 0 148 148" className="w-full h-full -rotate-90">
              <defs>
                <linearGradient id="savingsRingGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#66BB6A" />
                  <stop offset="100%" stopColor="#f59e0b" />
                </linearGradient>
              </defs>
              <circle cx="74" cy="74" r="62" fill="none" stroke="#e2e8f0" strokeWidth="12" />
              <circle cx="74" cy="74" r="62" fill="none" stroke="url(#savingsRingGrad)" strokeWidth="12" strokeLinecap="round"
                strokeDasharray="389.6" strokeDashoffset={389.6 - (389.6 * ringPct) / 100} />
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <span className="text-[26px] font-extrabold tracking-tight text-slate-900">{savingsRate}%</span>
              <span className="text-[9.5px] text-slate-400 uppercase tracking-wide mt-0.5">Tiết kiệm</span>
            </div>
          </div>
          <div className="flex items-center justify-center gap-4 mb-3">
            <span className="flex items-center gap-1.5 text-[12px] text-slate-500"><span className="w-2 h-2 rounded-full bg-rhythm-400" />Đã tiết kiệm</span>
            <span className="flex items-center gap-1.5 text-[12px] text-slate-500"><span className="w-2 h-2 rounded-full bg-amber-500" />Đã chi tiêu</span>
          </div>
          <p className="text-[12.5px] font-semibold text-slate-900">
            {savingsRate >= 20 ? 'Tiết kiệm tốt' : savingsRate >= 0 ? 'Thu chi cân bằng' : 'Đang bội chi'}
          </p>
        </section>

        <section className="bg-white border border-slate-100 shadow-sm rounded-[20px] p-[18px] flex flex-col min-w-0 hover-lift transition-fast">
          <div className="flex items-center gap-2.5 mb-1">
            <div className="w-[30px] h-[30px] rounded-[9px] bg-rhythm-50 text-rhythm-900 flex items-center justify-center flex-shrink-0"><ShieldIcon /></div>
            <span className="text-[13.5px] font-semibold text-slate-900">Điểm sức khỏe ngân sách</span>
            <button onClick={() => router.push('/user/budget')} className="ml-auto text-[11.5px] font-semibold text-rhythm-900 hover:underline flex-shrink-0">Xem ngân sách</button>
          </div>
          <p className="text-[11px] text-slate-400 ml-[38px]">Mức độ bám sát các hạn mức đã đặt</p>
          <div className="flex items-baseline gap-2 mt-3">
            <span className="text-[30px] font-extrabold tracking-tight text-slate-900">{healthScore ?? '—'}</span>
            {healthTier && (
              <span className={`text-[11px] font-bold px-2.5 py-[3px] rounded-full ${healthTier === 'Tốt' ? 'text-rhythm-900 bg-rhythm-50' : healthTier === 'Ổn' ? 'text-amber-600 bg-amber-50' : 'text-red-600 bg-red-50'}`}>
                {healthTier}
              </span>
            )}
          </div>

          {budgetHealth.length === 0 ? (
            <p className="text-slate-400 text-[12.5px] my-6">Chưa có ngân sách nào cho {monthLabel(period).toLowerCase()}.</p>
          ) : (
            <div className="flex items-end gap-1.5 h-[54px] my-[18px]" role="img" aria-label="Mức sử dụng ngân sách theo danh mục">
              {budgetHealth.map(b => {
                const healthy = b.pct < 90;
                const barH = Math.max(8, 100 - Math.min(b.pct, 100));
                return (
                  <div key={b.id} className={`flex-1 rounded-t-[4px] rounded-b-[2px] ${healthy ? 'bg-rhythm-400' : 'bg-red-400'}`}
                    style={{ height: `${barH}%` }} title={`${b.category_name} — đã dùng ${b.pct}%`} />
                );
              })}
            </div>
          )}
          <div className="flex items-center gap-5 pt-3 border-t border-slate-100 text-[11.5px] text-slate-400">
            <span><b className="text-slate-900 font-semibold">{avgUsedPct}%</b> TB đã dùng</span>
            <span><b className="text-slate-900 font-semibold">{onTrackCount}/{budgetHealth.length}</b> trong hạn mức</span>
          </div>
        </section>
      </div>

      {/* CHARTS — trend + category breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-[18px]">
        <section className="bg-white border border-slate-100 shadow-sm rounded-[20px] p-[18px] flex flex-col min-w-0 hover-lift transition-fast">
          <div className="flex items-center gap-2.5 mb-4">
            <div className="w-[30px] h-[30px] rounded-[9px] bg-rhythm-50 text-rhythm-900 flex items-center justify-center flex-shrink-0"><TrendUpIcon /></div>
            <span className="text-[13.5px] font-semibold text-slate-900">Xu hướng thu chi</span>
            <span className="ml-auto text-[10.5px] font-semibold uppercase tracking-wide text-slate-400 bg-slate-50 border border-slate-200 px-2.5 py-1 rounded-full whitespace-nowrap">{trendMonths.length} tháng</span>
          </div>
          {trendMonths.length === 0 ? (
            <p className="text-slate-400 text-[12.5px] my-6">Chưa có dữ liệu giao dịch để vẽ xu hướng.</p>
          ) : (
            <>
              <div className="flex items-end gap-3 h-[120px] mb-3 px-0.5">
                {trendMonths.map(b => (
                  <div key={b.month} className="flex flex-col items-center gap-1.5 flex-1 h-full justify-end">
                    <div className="w-full flex items-end justify-center gap-[3px] h-full">
                      <div className="flex-1 max-w-[16px] rounded-t-[3px] bg-rhythm-400" style={{ height: `${Math.max(3, Math.round((b.income / trendMax) * 100))}%` }} title={`Thu ${monthLabel(b.month)} — ${fmt(b.income)}`} />
                      <div className="flex-1 max-w-[16px] rounded-t-[3px] bg-slate-800" style={{ height: `${Math.max(3, Math.round((b.expense / trendMax) * 100))}%` }} title={`Chi ${monthLabel(b.month)} — ${fmt(b.expense)}`} />
                    </div>
                    <span className="text-[10.5px] font-medium text-slate-400">{monthShortLabel(b.month)}</span>
                  </div>
                ))}
              </div>
              <div className="flex items-center gap-4 pt-3 border-t border-slate-100">
                <span className="flex items-center gap-1.5 text-[11.5px] text-slate-500"><span className="w-2 h-2 rounded-full bg-rhythm-400" />Thu nhập</span>
                <span className="flex items-center gap-1.5 text-[11.5px] text-slate-500"><span className="w-2 h-2 rounded-full bg-slate-800" />Chi tiêu</span>
              </div>
            </>
          )}
        </section>

        <section className="bg-white border border-slate-100 shadow-sm rounded-[20px] p-[18px] flex flex-col min-w-0 hover-lift transition-fast">
          <div className="flex items-center gap-2.5 mb-4">
            <div className="w-[30px] h-[30px] rounded-[9px] bg-blue-50 text-blue-600 flex items-center justify-center flex-shrink-0"><PieIcon /></div>
            <span className="text-[13.5px] font-semibold text-slate-900">Phân bổ theo danh mục</span>
            <span className="ml-auto text-[10.5px] font-semibold uppercase tracking-wide text-slate-400 bg-slate-50 border border-slate-200 px-2.5 py-1 rounded-full whitespace-nowrap">{monthLabel(period).split(' ')[1]}</span>
          </div>
          {donutArcs.length === 0 ? (
            <p className="text-slate-400 text-[12.5px] my-6">Chưa có chi tiêu để phân bổ trong {monthLabel(period).toLowerCase()}.</p>
          ) : (
            <div className="flex items-center gap-5">
              <div className="relative w-[128px] h-[128px] flex-shrink-0">
                <svg viewBox="0 0 148 148" className="w-full h-full -rotate-90">
                  <circle cx="74" cy="74" r="62" fill="none" stroke="#e2e8f0" strokeWidth="14" />
                  {donutArcs.map(arc => (
                    <circle key={arc.categoryId ?? arc.name} cx="74" cy="74" r="62" fill="none" stroke={arc.color} strokeWidth="14"
                      strokeDasharray={`${arc.dash} ${DONUT_CIRC - arc.dash}`} strokeDashoffset={-arc.offset}>
                      <title>{`${arc.name} — ${Math.round(arc.pct * 100)}%`}</title>
                    </circle>
                  ))}
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-[15px] font-extrabold tracking-tight text-slate-900">{fmt(totalExpense)}</span>
                  <span className="text-[9.5px] text-slate-400 uppercase tracking-wide mt-0.5">Tổng chi</span>
                </div>
              </div>
              <div className="flex flex-col gap-[7px] min-w-0 flex-1">
                {donutArcs.map(arc => (
                  <div key={arc.categoryId ?? arc.name} className="flex items-center gap-2 text-[12px] text-slate-500 min-w-0">
                    <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: arc.color }} />
                    <span className="truncate">{arc.name}</span>
                    <b className="ml-auto text-slate-900 font-semibold flex-shrink-0">{Math.round(arc.pct * 100)}%</b>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>

      {recurring.length > 0 && (
        <RecurringCard items={recurring} monthlyTotal={cashFlow.essential} onConfirm={handleConfirmRecurring} onDismiss={handleDismissRecurring} />
      )}

      <div className="flex flex-wrap items-center justify-center gap-x-5 gap-y-1 text-[11.5px] text-slate-400">
        {goals.length > 0 && <span>Đang theo dõi {goals.length} mục tiêu — <button onClick={() => router.push('/user/goals')} className="text-rhythm-900 hover:underline">xem chi tiết</button></span>}
        {totalExpense === 0 && totalIncome === 0 && <span>Chưa có giao dịch trong {monthLabel(period).toLowerCase()}.</span>}
      </div>
    </div>
  );
}
