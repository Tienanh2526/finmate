"use client";

import { useEffect, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { type Budget, type Category, type OverallBudget, createBudget, deleteBudget, deleteOverallBudget, getOverallBudget, listBudgets, listCategories, updateBudget, upsertOverallBudget } from '@/lib/api';
import { useConfirm } from '@/components/ConfirmDialog';

const fmt = (n: number) => n.toLocaleString('vi-VN') + 'đ';
const parseAmount = (s: string) => Number(s.replace(/\./g, '').replace(/,/g, ''));
const currentPeriod = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
};
const periodLabel = (period: string) => {
  const [year, month] = period.split('-');
  return `tháng ${Number(month)}/${year}`;
};

function statusColor(pct: number) {
  if (pct >= 100) return { bar: 'bg-red-500', badge: 'bg-red-50 text-red-500', label: 'Vượt ngân sách' };
  if (pct >= 90) return { bar: 'bg-amber-500', badge: 'bg-amber-50 text-amber-500', label: 'Gần vượt' };
  if (pct >= 70) return { bar: 'bg-amber-500', badge: 'bg-amber-50 text-amber-500', label: 'Chú ý' };
  return { bar: 'bg-emerald-500', badge: 'bg-emerald-50 text-emerald-600', label: 'Tốt' };
}

// Once spent passes the limit, "Còn lại" (remaining) is the wrong word for what's
// left of a limit.abs() used to hide the sign and keep showing "Còn lại" with a
// positive-looking number even over budget -- misleading, flagged in review 08-23.
function remainingInfo(limit: number, spent: number) {
  const diff = limit - spent;
  if (diff < 0) return { label: 'Đã vượt', amount: fmt(-diff), overBudget: true };
  return { label: 'Còn lại', amount: fmt(diff), overBudget: false };
}

function CreateBudgetModal({
  categories, period, budget, onClose, onSaved,
}: { categories: Category[]; period: string; budget?: Budget; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({ categoryId: budget ? String(budget.category_id) : '', budget: budget ? budget.limit_amount.toLocaleString('vi-VN') : '' });
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const chiCategories = categories.filter(c => c.type === 'chi');

  const handleSave = async () => {
    const amount = parseAmount(form.budget);
    if (!form.categoryId || !amount) { setError('Vui lòng chọn danh mục và nhập ngân sách hợp lệ.'); return; }

    setSubmitting(true);
    try {
      if (budget) await updateBudget(budget.id, amount);
      else await createBudget({ category_id: Number(form.categoryId), period, limit_amount: amount });
      onSaved();
      onClose();
    } catch {
      setError('Không thể tạo ngân sách. Có thể danh mục này đã có ngân sách trong tháng.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl w-full max-w-sm border border-slate-100 shadow-xl p-6">
        <h3 className="font-semibold text-lg text-slate-900 mb-4">{budget ? 'Chỉnh sửa ngân sách' : 'Tạo ngân sách mới'}</h3>
        <div className="space-y-3">
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Danh mục</label>
            <select disabled={Boolean(budget)} value={form.categoryId} onChange={e => setForm(f => ({ ...f, categoryId: e.target.value }))}
              className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
              <option value="">Chọn danh mục</option>
              {chiCategories.map(c => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Ngân sách (VND)</label>
            <input type="text" value={form.budget} onChange={e => setForm(f => ({ ...f, budget: e.target.value }))}
              placeholder="VD: 2.000.000"
              className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
          </div>
          {error && <p className="text-red-500 text-xs">{error}</p>}
        </div>
        <div className="flex gap-3 mt-5">
          <button onClick={onClose} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Hủy</button>
          <button onClick={handleSave} disabled={submitting}
            className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60">
            {submitting ? 'Đang lưu...' : budget ? 'Lưu thay đổi' : 'Tạo ngân sách'}
          </button>
        </div>
      </div>
    </div>
  );
}

function OverallBudgetModal({
  period, overall, onClose, onSaved,
}: { period: string; overall: OverallBudget | null; onClose: () => void; onSaved: () => void }) {
  const [amount, setAmount] = useState(overall ? overall.limit_amount.toLocaleString('vi-VN') : '');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSave = async () => {
    const parsed = parseAmount(amount);
    if (!parsed) { setError('Vui lòng nhập một mức ngân sách hợp lệ.'); return; }

    setSubmitting(true);
    try {
      await upsertOverallBudget(period, parsed);
      onSaved();
      onClose();
    } catch {
      setError('Không thể lưu ngân sách tổng. Vui lòng thử lại.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl w-full max-w-sm border border-slate-100 shadow-xl p-6">
        <h3 className="font-semibold text-lg text-slate-900 mb-1">Ngân sách tổng {periodLabel(period)}</h3>
        <p className="text-xs text-slate-400 mb-4">Giới hạn tổng chi tiêu cả tháng, không theo danh mục nào.</p>
        <div>
          <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Hạn mức tổng (VND)</label>
          <input type="text" value={amount} onChange={e => setAmount(e.target.value)}
            placeholder="VD: 10.000.000"
            className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
        </div>
        {error && <p className="text-red-500 text-xs mt-2">{error}</p>}
        <div className="flex gap-3 mt-5">
          <button onClick={onClose} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Hủy</button>
          <button onClick={handleSave} disabled={submitting}
            className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60">
            {submitting ? 'Đang lưu...' : 'Lưu'}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function Budget() {
  const [month, setMonth] = useState(currentPeriod);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [overallBudget, setOverallBudget] = useState<OverallBudget | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [editingBudget, setEditingBudget] = useState<Budget | null>(null);
  const [editingOverall, setEditingOverall] = useState(false);
  const { confirm, ConfirmDialog } = useConfirm();

  const categoryIcon = (categoryId: number) => categories.find(c => c.id === categoryId)?.icon ?? '📦';

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [budgetList, catList, overall] = await Promise.all([listBudgets(month), listCategories(), getOverallBudget(month)]);
      setBudgets(budgetList);
      setCategories(catList);
      setOverallBudget(overall);
    } catch {
      setError('Không thể tải ngân sách. Vui lòng kiểm tra kết nối tới máy chủ.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadData(); }, [month]);

  const handleDeleteOverall = async () => {
    if (!overallBudget || !(await confirm(`Xóa ngân sách tổng ${periodLabel(month)}?`))) return;
    try {
      await deleteOverallBudget(overallBudget.id);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể xóa ngân sách tổng.');
    }
  };

  const handleDelete = async (budget: Budget) => {
    if (!(await confirm(`Xóa ngân sách ${budget.category_name} ${periodLabel(budget.period)}?`))) return;
    try {
      await deleteBudget(budget.id);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể xóa ngân sách.');
    }
  };

  const totalBudget = budgets.reduce((s, b) => s + b.limit_amount, 0);
  const totalSpent = budgets.reduce((s, b) => s + b.spent, 0);
  const totalPct = totalBudget ? Math.round((totalSpent / totalBudget) * 100) : 0;
  const nearLimit = budgets.filter(b => b.limit_amount && Math.round((b.spent / b.limit_amount) * 100) >= 90);

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Quản lý ngân sách</h2>
          <p className="text-sm text-slate-400 mt-0.5">Theo dõi và kiểm soát chi tiêu theo danh mục</p>
        </div>
        <div className="flex gap-2.5 items-center">
          <input type="month" value={month} onChange={e => setMonth(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
          <button onClick={() => setShowCreate(true)}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            Tạo ngân sách
          </button>
        </div>
      </div>

      {error && (
        <div className="px-4 py-3 rounded-xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      {!loading && (
        overallBudget ? (
          (() => {
            const pct = overallBudget.limit_amount ? Math.round((overallBudget.spent / overallBudget.limit_amount) * 100) : 0;
            const st = statusColor(pct);
            const rem = remainingInfo(overallBudget.limit_amount, overallBudget.spent);
            return (
              <div className="bg-white rounded-2xl border border-emerald-100 shadow-sm p-5 hover-lift transition-fast">
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <p className="text-sm text-slate-500">Ngân sách tổng {periodLabel(month)}</p>
                    <p className="text-2xl font-semibold text-slate-900 mt-0.5">{fmt(overallBudget.spent)} <span className="text-lg text-slate-400 font-sans font-normal">/ {fmt(overallBudget.limit_amount)}</span></p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`text-sm font-bold font-mono px-3 py-1 rounded-full ${st.badge}`}>{pct}% đã dùng</span>
                    <button onClick={() => setEditingOverall(true)} title="Chỉnh sửa" className="rounded-lg bg-slate-100 px-2 py-1.5 text-xs text-slate-500 hover:bg-emerald-100 hover:text-emerald-700 hover-lift-sm transition-fast">✎</button>
                    <button onClick={handleDeleteOverall} title="Xóa" className="rounded-lg bg-slate-100 px-2 py-1.5 text-xs text-slate-500 hover:bg-red-100 hover:text-red-600 hover-lift-sm transition-fast">×</button>
                  </div>
                </div>
                <div className="w-full bg-slate-100 rounded-full h-3 overflow-hidden">
                  <div className={`h-3 rounded-full transition-fast ${st.bar}`} style={{ width: `${Math.min(pct, 100)}%` }} />
                </div>
                <div className="flex justify-between text-xs text-slate-400 mt-2">
                  <span>Đã chi: {fmt(overallBudget.spent)}</span>
                  <span className={rem.overBudget ? 'text-red-500 font-semibold' : ''}>{rem.label}: {rem.amount}</span>
                </div>
              </div>
            );
          })()
        ) : (
          <button onClick={() => setEditingOverall(true)}
            className="w-full flex items-center justify-between px-5 py-4 rounded-2xl border border-dashed border-slate-300 bg-white hover:border-emerald-300 hover:bg-emerald-50/40 transition-fast text-left hover-lift">
            <div>
              <p className="text-sm font-semibold text-slate-900">Chưa đặt ngân sách tổng cho {periodLabel(month)}</p>
              <p className="text-xs text-slate-400 mt-0.5">Đặt một giới hạn chi tiêu tổng cho cả tháng, không theo danh mục</p>
            </div>
            <span className="text-sm font-semibold text-emerald-600 flex-shrink-0">+ Đặt ngay</span>
          </button>
        )
      )}

      {loading ? (
        <div className="py-20 text-center text-slate-400 text-sm">Đang tải ngân sách...</div>
      ) : budgets.length === 0 ? (
        <div className="py-20 text-center bg-white rounded-2xl border border-slate-100 shadow-sm">
          <p className="text-slate-900 font-medium">Chưa có ngân sách nào cho {periodLabel(month)}</p>
          <p className="text-slate-400 text-sm mt-1">Bấm &quot;Tạo ngân sách&quot; để bắt đầu</p>
        </div>
      ) : (
        <>
          {/* Overview */}
          <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 hover-lift transition-fast">
            <div className="flex items-start justify-between mb-3">
              <div>
                <p className="text-sm text-slate-500">Tổng ngân sách {periodLabel(month)}</p>
                <p className="text-2xl font-semibold text-slate-900 mt-0.5">{fmt(totalSpent)} <span className="text-lg text-slate-400 font-sans font-normal">/ {fmt(totalBudget)}</span></p>
              </div>
              <span className={`text-sm font-bold font-mono px-3 py-1 rounded-full ${statusColor(totalPct).badge}`}>{totalPct}% đã dùng</span>
            </div>
            <div className="w-full bg-slate-100 rounded-full h-3 overflow-hidden">
              <div className={`h-3 rounded-full transition-fast ${statusColor(totalPct).bar}`} style={{ width: `${Math.min(totalPct, 100)}%` }} />
            </div>
            <div className="flex justify-between text-xs text-slate-400 mt-2">
              <span>Đã chi: {fmt(totalSpent)}</span>
              {(() => {
                const rem = remainingInfo(totalBudget, totalSpent);
                return <span className={rem.overBudget ? 'text-red-500 font-semibold' : ''}>{rem.label}: {rem.amount}</span>;
              })()}
            </div>
          </div>

          {/* Warning */}
          {nearLimit.length > 0 && (
            <div className="flex items-start gap-3 p-4 rounded-2xl bg-white border border-amber-300 shadow-sm">
              <AlertTriangle className="w-5 h-5 text-amber-500 flex-shrink-0" />
              <div>
                <p className="text-sm font-semibold text-slate-900">Cảnh báo ngân sách</p>
                <p className="text-xs text-slate-500 mt-0.5">
                  {nearLimit.map((b, i) => (
                    <span key={b.id}>
                      {i > 0 && '. '}
                      <strong className="text-slate-900">{b.category_name}</strong> đã dùng {Math.round((b.spent / b.limit_amount) * 100)}%
                    </span>
                  ))}.
                </p>
              </div>
            </div>
          )}

          {/* Budget cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {budgets.map(b => {
              const pct = b.limit_amount ? Math.round((b.spent / b.limit_amount) * 100) : 0;
              const st = statusColor(pct);
              const rem = remainingInfo(b.limit_amount, b.spent);
              return (
                <div key={b.id} className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 hover:border-emerald-200 transition-fast hover-lift">
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-2.5">
                      <span className="text-xl">{categoryIcon(b.category_id)}</span>
                      <span className="font-semibold text-slate-900 text-sm">{b.category_name}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${st.badge}`}>{st.label}</span>
                      <button onClick={() => setEditingBudget(b)} title="Chỉnh sửa" className="rounded-lg bg-slate-100 px-2 py-1 text-xs text-slate-500 hover:bg-emerald-100 hover:text-emerald-700 hover-lift-sm transition-fast">✎</button>
                      <button onClick={() => handleDelete(b)} title="Xóa" className="rounded-lg bg-slate-100 px-2 py-1 text-xs text-slate-500 hover:bg-red-100 hover:text-red-600 hover-lift-sm transition-fast">×</button>
                    </div>
                  </div>

                  <div className="w-full bg-slate-100 rounded-full h-2.5 overflow-hidden mb-2">
                    <div className={`h-2.5 rounded-full transition-fast ${st.bar}`} style={{ width: `${Math.min(pct, 100)}%` }} />
                  </div>

                  <div className="flex justify-between text-xs mt-2">
                    <div>
                      <p className="text-slate-400">Đã chi</p>
                      <p className="font-bold text-slate-900 mt-0.5 font-mono">{fmt(b.spent)}</p>
                    </div>
                    <div className="text-center">
                      <p className="text-slate-400">Tổng</p>
                      <p className="font-semibold text-slate-500 mt-0.5">{pct}%</p>
                    </div>
                    <div className="text-right">
                      <p className="text-slate-400">{rem.label}</p>
                      <p className={`font-bold mt-0.5 font-mono ${rem.overBudget ? 'text-red-500' : 'text-emerald-600'}`}>{rem.amount}</p>
                    </div>
                  </div>

                  {pct >= 100 && (
                    <div className="mt-3 p-2 rounded-lg bg-red-50 border border-red-200 flex items-center gap-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-red-500 flex-shrink-0" />
                      <p className="text-xs text-red-500">Đã vượt ngân sách danh mục này</p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}

      {showCreate && (
        <CreateBudgetModal categories={categories} period={month} onClose={() => setShowCreate(false)} onSaved={loadData} />
      )}
      {editingBudget && (
        <CreateBudgetModal categories={categories} period={month} budget={editingBudget} onClose={() => setEditingBudget(null)} onSaved={loadData} />
      )}
      {editingOverall && (
        <OverallBudgetModal period={month} overall={overallBudget} onClose={() => setEditingOverall(false)} onSaved={loadData} />
      )}
      {ConfirmDialog}
    </div>
  );
}
