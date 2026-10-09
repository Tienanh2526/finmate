"use client";

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Bot, MessageCircle, PieChart as PieChartIcon, PiggyBank, TrendingDown, Wallet, type LucideIcon } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts';
import { type Category, type Transaction, listCategories, listTransactions } from '@/lib/api';
import { groupByMonth, groupExpensesByCategory, isRealMoney, monthShortLabel, pctChange } from '@/lib/analytics';

const currentCalendarPeriod = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
};

const fmt = (n: number) => n.toLocaleString('vi-VN') + 'đ';

function csvEscape(value: string): string {
  return /[",\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

function buildReportCsv(params: {
  period: string;
  totalIncome: number;
  totalExpense: number;
  balance: number;
  savingsRate: number;
  catData: { name: string; value: number }[];
  topTx: Transaction[];
  categoriesById: Record<number, Category>;
}): string {
  const { period, totalIncome, totalExpense, balance, savingsRate, catData, topTx, categoriesById } = params;
  const lines: string[] = [
    `Báo cáo tài chính,${period}`,
    '',
    'Tổng quan',
    `Thu nhập,${totalIncome}`,
    `Chi tiêu,${totalExpense}`,
    `Tiết kiệm,${balance}`,
    `Tỉ lệ tiết kiệm (%),${savingsRate}`,
    '',
    'Chi tiêu theo danh mục',
    'Danh mục,Số tiền',
    ...catData.map(c => `${csvEscape(c.name)},${c.value}`),
    '',
    'Giao dịch chi lớn nhất',
    'Ngày,Mô tả,Danh mục,Số tiền',
    ...topTx.map(tx => {
      const catName = tx.category_id ? categoriesById[tx.category_id]?.name ?? '' : '';
      return `${tx.tx_date},${csvEscape(tx.description)},${csvEscape(catName)},${tx.amount}`;
    }),
  ];
  return lines.join('\n');
}

export default function Reports() {
  const router = useRouter();
  const [selectedPeriod, setSelectedPeriod] = useState(currentCalendarPeriod);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      setLoading(true);
      setError('');
      try {
        const [tx, cats] = await Promise.all([
          listTransactions({ per_page: 500 }),
          listCategories(),
        ]);
        setTransactions(tx);
        setCategories(cats);
        const newestTransactionPeriod = tx
          .map(item => item.tx_date.slice(0, 7))
          .sort((a, b) => b.localeCompare(a))[0];
        if (newestTransactionPeriod) setSelectedPeriod(newestTransactionPeriod);
      } catch {
        setError('Không thể tải báo cáo. Vui lòng kiểm tra kết nối tới máy chủ.');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const categoriesById = Object.fromEntries(categories.map(c => [c.id, c]));
  const monthBuckets = groupByMonth(transactions);
  const currentIdx = monthBuckets.findIndex(b => b.month === selectedPeriod);
  const prevBucket = currentIdx > 0 ? monthBuckets[currentIdx - 1] : null;
  const currentBucket = currentIdx >= 0 ? monthBuckets[currentIdx] : null;

  const currentMonthTx = transactions.filter(tx => tx.tx_date.startsWith(selectedPeriod));
  // Reuses groupByMonth's already-netted totals (linked refunds excluded from income,
  // their matching chi netted down) instead of re-summing raw amounts here.
  const totalIncome = currentBucket?.income ?? 0;
  const totalExpense = currentBucket?.expense ?? 0;
  const balance = totalIncome - totalExpense;
  const savingsRate = totalIncome ? Math.round((balance / totalIncome) * 100) : 0;

  const prevIncome = prevBucket?.income ?? 0;
  const prevExpense = prevBucket?.expense ?? 0;
  const prevBalance = prevIncome - prevExpense;
  const prevSavingsRate = prevIncome ? Math.round((prevBalance / prevIncome) * 100) : 0;
  const expenseChange = pctChange(totalExpense, prevExpense);

  const summaryCards: { label: string; value: number; prevValue: number; color: string; icon: LucideIcon; pct?: boolean }[] = [
    { label: `Thu nhập T${selectedPeriod.split('-')[1]}/${selectedPeriod.split('-')[0]}`, value: totalIncome, prevValue: prevIncome, color: '#10b981', icon: Wallet },
    { label: `Chi tiêu T${selectedPeriod.split('-')[1]}/${selectedPeriod.split('-')[0]}`, value: totalExpense, prevValue: prevExpense, color: '#ef4444', icon: TrendingDown },
    { label: `Tiết kiệm T${selectedPeriod.split('-')[1]}/${selectedPeriod.split('-')[0]}`, value: balance, prevValue: prevBalance, color: '#3b82f6', icon: PiggyBank },
    { label: 'Tỉ lệ tiết kiệm', value: savingsRate, prevValue: prevSavingsRate, color: '#8b5cf6', icon: PieChartIcon, pct: true },
  ];

  // Scoped to end at selectedPeriod, not always "now" — otherwise this chart never
  // reacted to the month picker at all, always showing the most recent real months.
  const bucketsUpToSelected = monthBuckets.filter(b => b.month <= selectedPeriod);
  const chartData = bucketsUpToSelected.slice(-6).map(b => ({ month: monthShortLabel(b.month), income: b.income, expense: b.expense }));

  const currentCatTotals = groupExpensesByCategory(transactions, categories, selectedPeriod);
  const prevCatTotals = prevBucket ? groupExpensesByCategory(transactions, categories, prevBucket.month) : [];
  const prevByName = Object.fromEntries(prevCatTotals.map(c => [c.name, c.value]));
  const catData = currentCatTotals.map(c => ({ ...c, prev: prevByName[c.name] ?? 0 }));

  const topTx = [...currentMonthTx]
    .filter(tx => tx.amount < 0 && isRealMoney(tx))
    .sort((a, b) => a.amount - b.amount)
    .slice(0, 5);

  const topIncrease = [...catData].sort((a, b) => (b.value - b.prev) - (a.value - a.prev))[0];

  const handleExportReport = () => {
    const csv = buildReportCsv({
      period: selectedPeriod, totalIncome, totalExpense, balance, savingsRate, catData, topTx, categoriesById,
    });
    const BOM = '﻿'; // so Excel opens the Vietnamese text as UTF-8, not mojibake
    const blob = new Blob([BOM + csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `bao_cao_${selectedPeriod}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleAskAi = () => {
    // Prefill the chat draft with the exact numbers this insight is about, instead of
    // sending the user to a blank chat where they have to retype everything the AI
    // just told them — reuses the same sessionStorage handoff ai-chat/page.tsx already
    // reads on mount for preserving an unsent draft across navigation.
    const driver = topIncrease && topIncrease.value - topIncrease.prev !== 0
      ? `, chủ yếu do ${topIncrease.name} ${topIncrease.value - topIncrease.prev > 0 ? 'tăng' : 'giảm'} ${fmt(Math.abs(topIncrease.value - topIncrease.prev))}`
      : '';
    const question = `Vì sao chi tiêu tháng này ${expenseChange >= 0 ? 'tăng' : 'giảm'} ${Math.abs(expenseChange)}% so với tháng trước${driver}? Tôi nên làm gì để tối ưu hơn?`;
    sessionStorage.setItem('finmate:chatDraft', question);
    router.push('/user/ai-chat');
  };

  if (loading) {
    return <div className="p-6 text-center text-slate-400 text-sm">Đang tải báo cáo...</div>;
  }

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Báo cáo tài chính</h2>
          <p className="text-sm text-slate-400 mt-0.5">Phân tích thu chi theo thời gian</p>
        </div>
        <div className="flex gap-2.5 items-center flex-wrap">
          <input type="month" value={selectedPeriod} onChange={e => setSelectedPeriod(e.target.value)}
            className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
          <button onClick={handleExportReport}
            className="flex items-center gap-2 px-4 py-2 rounded-xl text-slate-700 text-sm font-semibold bg-white border border-slate-200 hover:border-slate-300 transition-all">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#64748b" strokeWidth="2" strokeLinecap="round"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="7,10 12,15 17,10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            Xuất báo cáo
          </button>
        </div>
      </div>

      {error && (
        <div className="px-4 py-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">{error}</div>
      )}

      {/* Summary cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {summaryCards.map(c => {
          const chg = pctChange(c.value, c.prevValue);
          return (
            <div key={c.label} className="bg-white rounded-2xl border border-slate-100 p-4 shadow-sm hover-lift transition-fast">
              <div className="flex items-center justify-between mb-2">
                <c.icon className="w-5 h-5" style={{ color: c.color }} />
                <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${chg >= 0 ? 'bg-emerald-100 text-emerald-700' : 'bg-red-100 text-red-600'}`}>
                  {chg >= 0 ? '+' : ''}{chg}%
                </span>
              </div>
              <p className="text-xs text-slate-400">{c.label}</p>
              <p className="text-lg font-bold mt-0.5" style={{ color: c.color }}>
                {c.pct ? `${c.value}%` : fmt(c.value)}
              </p>
            </div>
          );
        })}
      </div>

      {/* AI Insight */}
      <div className="bg-gradient-to-r from-violet-50 to-purple-50 border border-violet-200 rounded-2xl p-5 hover-lift transition-fast">
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-xl bg-violet-100 flex items-center justify-center flex-shrink-0"><Bot className="w-5 h-5 text-violet-600" /></div>
          <div className="flex-1">
            <p className="text-sm font-bold text-violet-900 mb-1">Nhận xét từ Finmate AI</p>
            <p className="text-sm text-violet-800 leading-relaxed">
              Chi tiêu tháng này {expenseChange >= 0 ? 'tăng' : 'giảm'} <strong>{Math.abs(expenseChange)}%</strong> so với tháng trước
              {topIncrease && topIncrease.value - topIncrease.prev !== 0 ? (
                <> , chủ yếu do <strong>{topIncrease.name} {topIncrease.value - topIncrease.prev > 0 ? 'tăng' : 'giảm'} {fmt(Math.abs(topIncrease.value - topIncrease.prev))}</strong></>
              ) : null}.
              {' '}Nếu duy trì tốc độ chi tiêu hiện tại, bạn dự kiến tiết kiệm được <strong>{fmt(balance)}</strong> cuối tháng.
            </p>
            <button onClick={() => handleAskAi()} className="mt-3 text-xs font-semibold text-violet-700 border border-violet-300 bg-white rounded-lg px-3 py-1.5 hover:bg-violet-50 transition-colors flex items-center gap-1.5">
              <MessageCircle className="w-3.5 h-3.5" />Hỏi Finmate AI để biết thêm
            </button>
          </div>
        </div>
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white rounded-2xl border border-slate-100 p-5 shadow-sm hover-lift transition-fast">
          <h3 className="font-semibold text-slate-900 mb-4">Thu nhập vs Chi tiêu</h3>
          {chartData.length === 0 ? (
            <p className="text-sm text-slate-400 py-10 text-center">Chưa có dữ liệu giao dịch.</p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={chartData} barCategoryGap="30%">
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                <YAxis tickFormatter={v => `${v / 1e6}tr`} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                <Tooltip formatter={(v) => fmt(Number(v))} />
                <Bar dataKey="income" name="Thu nhập" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="expense" name="Chi tiêu" fill="#f87171" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-100 p-5 shadow-sm hover-lift transition-fast">
          <h3 className="font-semibold text-slate-900 mb-4">Chi tiêu theo danh mục</h3>
          {catData.length === 0 ? (
            <p className="text-sm text-slate-400 py-10 text-center">Chưa có chi tiêu tháng này.</p>
          ) : (
            <>
              <ResponsiveContainer width="100%" height={160}>
                <PieChart>
                  <Pie data={catData} cx="50%" cy="50%" outerRadius={65} dataKey="value" paddingAngle={0}>
                    {catData.map((c, i) => <Cell key={i} fill={c.color} stroke="none" />)}
                  </Pie>
                  <Tooltip formatter={(v) => fmt(Number(v))} />
                </PieChart>
              </ResponsiveContainer>
              <div className="grid grid-cols-2 gap-1 mt-2">
                {catData.map(c => (
                  <div key={c.name} className="flex items-center justify-between text-xs p-1.5 rounded-lg hover:bg-slate-50">
                    <span className="flex items-center gap-1.5 text-slate-600"><span className="w-2 h-2 rounded-full" style={{ background: c.color }} />{c.name}</span>
                    <span className="font-mono font-semibold text-slate-700">{(c.value / 1e6).toFixed(1)}tr</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Top transactions + Category comparison */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white rounded-2xl border border-slate-100 p-5 shadow-sm hover-lift transition-fast">
          <h3 className="font-semibold text-slate-900 mb-4">Giao dịch lớn nhất</h3>
          {topTx.length === 0 ? (
            <p className="text-sm text-slate-400">Chưa có giao dịch chi tiêu tháng này.</p>
          ) : (
            <div className="space-y-3">
              {topTx.map((t, i) => (
                <div key={t.id} className="flex items-center gap-3">
                  <span className="w-6 h-6 rounded-full bg-slate-100 text-slate-500 text-xs flex items-center justify-center font-bold flex-shrink-0">{i + 1}</span>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-slate-900 truncate">{t.description}</p>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-500">
                      {t.category_id ? categoriesById[t.category_id]?.name ?? 'Khác' : 'Khác'}
                    </span>
                  </div>
                  <span className="text-sm font-bold text-red-500 font-mono flex-shrink-0">{fmt(Math.abs(t.amount))}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-100 p-5 shadow-sm hover-lift transition-fast">
          <h3 className="font-semibold text-slate-900 mb-4">So sánh với tháng trước</h3>
          {catData.length === 0 ? (
            <p className="text-sm text-slate-400">Chưa có dữ liệu để so sánh.</p>
          ) : (
            <div className="space-y-3">
              {catData.map(c => {
                const delta = c.value - c.prev;
                const deltaPct = pctChange(c.value, c.prev);
                return (
                  <div key={c.name} className="flex items-center gap-3">
                    <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: c.color }} />
                    <span className="text-sm text-slate-700 flex-1">{c.name}</span>
                    <span className="text-xs font-mono text-slate-500">{fmt(c.prev)} → {fmt(c.value)}</span>
                    <span className={`text-xs font-bold px-2 py-0.5 rounded-full flex-shrink-0 ${delta > 0 ? 'bg-red-100 text-red-600' : 'bg-emerald-100 text-emerald-700'}`}>
                      {delta > 0 ? '+' : ''}{deltaPct}%
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
