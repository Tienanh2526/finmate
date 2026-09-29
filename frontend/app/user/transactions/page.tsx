"use client";

import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useRouter } from 'next/navigation';
import { AlertTriangle, ArrowLeftRight, CreditCard, Link2, TrendingDown, TrendingUp, Unlink2 } from 'lucide-react';
import {
  type Category, type Transaction, type TxType,
  consumeStagedTransactionHighlight, createCategory, createTransaction, deleteTransaction, listCategories, listTransactions, updateTransaction,
} from '@/lib/api';

const fmt = (n: number) => (n < 0 ? '-' : '+') + Math.abs(n).toLocaleString('vi-VN') + 'đ';
const formatDate = (iso: string) => {
  const [y, m, d] = iso.split('-');
  return `${d}/${m}/${y}`;
};
const parseAmount = (s: string) => Number(s.replace(/\./g, '').replace(/,/g, ''));
const monthLabel = (ym: string) => {
  const [y, m] = ym.split('-');
  return `Tháng ${Number(m)}/${y}`;
};
const todayIso = () => {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
};
const STATUS_LABEL: Record<string, string> = { hoan_thanh: 'hoàn thành', cho_xu_ly: 'chờ xử lý', that_bai: 'thất bại' };
const TRANSACTIONS_PER_PAGE = 7;
const TRANSACTIONS_POLL_MS = 30_000;
const DISMISSED_REFUND_SUGGESTIONS_KEY = 'finmate:dismissedRefundSuggestions';
const DISMISSED_DUPLICATE_CHARGE_SUGGESTIONS_KEY = 'finmate:dismissedDuplicateChargeSuggestions';
const DISMISSED_TRANSFER_SUGGESTIONS_KEY = 'finmate:dismissedTransferSuggestions';

const NEW_CATEGORY_DEFAULT_ICON = '🏷️';
const NEW_CATEGORY_COLOR_PRESETS = ['#10b981', '#3b82f6', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899'];

// A refund is expected to land AFTER its purchase, within a reasonable window — most
// store/bank refunds settle in days to a couple weeks, not months. Keeps the suggester
// from matching two unrelated transactions that merely share an amount by coincidence.
const REFUND_SUGGESTION_WINDOW_DAYS = 30;

// Best-guess match for an unlinked `thu` row: an unlinked-or-partially-refunded `chi`
// of the exact same amount, dated on or before it and within the window above — never
// auto-applied, only ever offered to the user as a one-click-confirm suggestion (see
// the banner in Transactions below). Exact-amount match only (no fuzzy tolerance) to
// keep false positives rare; picks the closest-dated candidate when several qualify.
function findRefundSuggestion(
  thu: Transaction, chiCandidates: Transaction[], refundedByOriginalId: Record<number, number>
): Transaction | null {
  let best: Transaction | null = null;
  let bestDiffDays = Infinity;
  for (const chi of chiCandidates) {
    if (Math.abs(chi.amount) !== thu.amount) continue;
    if ((refundedByOriginalId[chi.id] ?? 0) >= Math.abs(chi.amount)) continue; // already fully refunded
    const diffDays = (new Date(thu.tx_date).getTime() - new Date(chi.tx_date).getTime()) / 86_400_000;
    if (diffDays < 0 || diffDays > REFUND_SUGGESTION_WINDOW_DAYS) continue;
    if (diffDays < bestDiffDays) { best = chi; bestDiffDays = diffDays; }
  }
  return best;
}

// A merchant/bank double-charge shows up as two near-identical chi rows in quick
// succession — same amount, same account (or both untracked/manual — null on both
// sides), a day or so apart. Day-level only: tx_time isn't populated for manual/OCR/
// AI-created rows, so "within ~24h" is approximated as "same day or 1 day apart" rather
// than an exact-hour window. Each pair is only ever suggested once: `candidate` must be
// the later row (or, same-day, the higher id) so the earlier row isn't also flagged as
// a duplicate of the later one.
const DUPLICATE_CHARGE_WINDOW_DAYS = 1;

function findDuplicateChargeSuggestion(candidate: Transaction, chiCandidates: Transaction[]): Transaction | null {
  let best: Transaction | null = null;
  let bestDiffDays = Infinity;
  for (const other of chiCandidates) {
    if (other.id === candidate.id) continue;
    if (other.amount !== candidate.amount) continue;
    if (other.bank_account_id !== candidate.bank_account_id) continue;
    const isEarlier = other.tx_date < candidate.tx_date || (other.tx_date === candidate.tx_date && other.id < candidate.id);
    if (!isEarlier) continue;
    const diffDays = Math.abs((new Date(candidate.tx_date).getTime() - new Date(other.tx_date).getTime()) / 86_400_000);
    if (diffDays > DUPLICATE_CHARGE_WINDOW_DAYS) continue;
    if (diffDays < bestDiffDays) { best = other; bestDiffDays = diffDays; }
  }
  return best;
}

// A transfer between two of the user's own LINKED bank accounts shows up as a chi on
// one and a matching thu on the other — exact opposite amount, different (both known)
// bank_account_id, landing within a couple days of each other (interbank transfers
// aren't always same-day). Requires both accounts to be known (bank_account_id set on
// both sides) so a manual/cash entry (bank_account_id null) can't be mistaken for one
// leg of a transfer — that's a coincidence, not evidence.
const INTERNAL_TRANSFER_WINDOW_DAYS = 2;

function findInternalTransferSuggestion(thu: Transaction, chiCandidates: Transaction[]): Transaction | null {
  if (thu.bank_account_id === null || thu.linked_transaction_id) return null;
  let best: Transaction | null = null;
  let bestDiffDays = Infinity;
  for (const chi of chiCandidates) {
    if (chi.bank_account_id === null || chi.bank_account_id === thu.bank_account_id) continue;
    if (chi.amount !== -thu.amount) continue;
    const diffDays = Math.abs((new Date(thu.tx_date).getTime() - new Date(chi.tx_date).getTime()) / 86_400_000);
    if (diffDays > INTERNAL_TRANSFER_WINDOW_DAYS) continue;
    if (diffDays < bestDiffDays) { best = chi; bestDiffDays = diffDays; }
  }
  return best;
}

// Dropdown for picking a category that also lets the user create a new personal
// category inline (without leaving the transaction form) — a plain <select> can't
// render a distinct "+ Tạo danh mục mới" row, so this is a custom-built listbox.
function CategorySelect({
  categories, type, value, onChange, onCategoryCreated, error, portalTarget,
}: {
  categories: Category[]; type: TxType; value: string; onChange: (id: string) => void;
  onCategoryCreated: (c: Category) => void; error?: string; portalTarget: HTMLDivElement | null;
}) {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<'list' | 'create'>('list');
  const [newCat, setNewCat] = useState({ name: '', icon: NEW_CATEGORY_DEFAULT_ICON, color: NEW_CATEGORY_COLOR_PRESETS[0] });
  const [saving, setSaving] = useState(false);
  const [createError, setCreateError] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  // The create-panel is portaled out of this subtree (see below), so a click inside it
  // must also count as "inside" for the outside-click check — otherwise every click in
  // the portaled panel would immediately close the whole thing.
  const panelRef = useRef<HTMLDivElement>(null);

  const filtered = categories.filter(c => c.type === type);
  const selected = categories.find(c => String(c.id) === value);

  useEffect(() => {
    if (!open) return;
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (rootRef.current?.contains(target)) return;
      if (panelRef.current?.contains(target)) return;
      setOpen(false);
      setMode('list');
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [open]);

  const closeAndReset = () => {
    setOpen(false);
    setMode('list');
    setNewCat({ name: '', icon: NEW_CATEGORY_DEFAULT_ICON, color: NEW_CATEGORY_COLOR_PRESETS[0] });
    setCreateError('');
  };

  const handleCreate = async () => {
    if (!newCat.name.trim()) { setCreateError('Vui lòng nhập tên danh mục.'); return; }
    setSaving(true);
    setCreateError('');
    try {
      const created = await createCategory({ name: newCat.name.trim(), icon: newCat.icon, color: newCat.color, type });
      onCategoryCreated(created);
      onChange(String(created.id));
      closeAndReset();
    } catch {
      setCreateError('Không thể tạo danh mục. Có thể tên này đã tồn tại cho loại đã chọn.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div ref={rootRef} className="relative">
      <button type="button" onClick={() => setOpen(o => !o)}
        className={`w-full px-3 py-2.5 rounded-lg border bg-white text-sm flex items-center justify-between transition-fast ${
          open ? 'border-emerald-500 ring-2 ring-emerald-500/40' : error ? 'border-red-400' : 'border-slate-200'
        }`}>
        <span className={selected ? 'text-slate-900' : 'text-slate-400'}>
          {selected ? `${selected.icon} ${selected.name}` : 'Chọn danh mục'}
        </span>
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#64748b" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"
          className={`transition-transform flex-shrink-0 ${open ? 'rotate-180' : ''}`}>
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>

      {open && mode === 'list' && (
        <div className="absolute z-20 top-[calc(100%+4px)] left-0 w-64 bg-white border border-slate-200 rounded-xl shadow-lg p-1.5">
          <button type="button" onClick={() => setMode('create')}
            className="w-full text-left px-2.5 py-2 rounded-lg text-[13.5px] font-semibold text-emerald-600 hover:bg-emerald-50 transition-fast flex items-center gap-2">
            <span className="w-[18px] h-[18px] rounded-full bg-emerald-600 flex items-center justify-center flex-shrink-0">
              <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M12 5v14M5 12h14" /></svg>
            </span>
            Tạo danh mục mới
          </button>
          <div className="h-px bg-slate-100 my-1 mx-0.5" />
          <div className="max-h-56 overflow-y-auto">
            {filtered.length === 0 && (
              <p className="px-2.5 py-2 text-xs text-slate-400">Chưa có danh mục nào.</p>
            )}
            {filtered.map(c => (
              <button key={c.id} type="button" onClick={() => { onChange(String(c.id)); setOpen(false); }}
                className="w-full text-left px-2.5 py-2 rounded-lg text-[13.5px] text-slate-700 hover:bg-slate-50 transition-fast flex items-center gap-2">
                <span>{c.icon}</span>{c.name}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Portaled into the modal card (see TxModal's cardRef) instead of nested under
          this component's own small `relative` wrapper — so "position: absolute;
          bottom: 0" below resolves against the CARD's bottom edge, keeping the panel's
          bottom always flush with the modal's bottom regardless of where this field
          sits in the form, per the approved design. */}
      {open && mode === 'create' && portalTarget && createPortal(
        <div ref={panelRef}
          className="absolute z-20 bottom-0 left-[calc(100%+10px)] w-[272px] bg-emerald-50 border border-emerald-200 rounded-xl shadow-lg p-3 flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-emerald-800">Tạo danh mục mới</span>
            <button type="button" onClick={() => setMode('list')}
              className="text-[11px] font-semibold text-emerald-600 hover:text-emerald-700 flex items-center gap-1">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M19 12H5M11 18l-6-6 6-6" /></svg>
              Quay lại danh sách
            </button>
          </div>

          <div>
            <label className="block text-[10px] font-semibold uppercase tracking-wide text-emerald-700 mb-1">Tên danh mục</label>
            <input type="text" value={newCat.name} onChange={e => setNewCat(f => ({ ...f, name: e.target.value }))}
              placeholder="VD: Học phí, Từ thiện..." autoFocus
              className="w-full px-2.5 py-2 rounded-lg border border-emerald-500 bg-white text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-emerald-500/40" />
          </div>

          <div>
            <label className="block text-[10px] font-semibold uppercase tracking-wide text-emerald-700 mb-1.5">Chọn màu</label>
            <div className="flex gap-2">
              {NEW_CATEGORY_COLOR_PRESETS.map(color => (
                <button key={color} type="button" onClick={() => setNewCat(f => ({ ...f, color }))}
                  style={{ background: color }}
                  className={`w-6 h-6 rounded-full transition-fast ${newCat.color === color ? 'ring-2 ring-offset-2 ring-emerald-500' : ''}`} />
              ))}
            </div>
          </div>

          {createError && <p className="text-red-500 text-xs">{createError}</p>}

          <div className="flex gap-2">
            <button type="button" onClick={closeAndReset}
              className="flex-1 py-2 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-600 hover:bg-slate-50 transition-fast">
              Hủy
            </button>
            <button type="button" onClick={handleCreate} disabled={saving}
              className="flex-1 py-2 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60">
              {saving ? 'Đang tạo...' : 'Tạo danh mục'}
            </button>
          </div>
        </div>,
        portalTarget,
      )}
    </div>
  );
}

interface TxModalProps {
  categories: Category[];
  transaction?: Transaction;
  onClose: () => void;
  onSaved: () => void;
  onCategoryCreated: (c: Category) => void;
}

function TxModal({ categories, transaction, onClose, onSaved, onCategoryCreated }: TxModalProps) {
  const isEdit = !!transaction;
  const [type, setType] = useState<TxType>(transaction?.type ?? 'chi');
  const [form, setForm] = useState({
    amount: transaction ? Math.abs(transaction.amount).toLocaleString('vi-VN') : '',
    desc: transaction?.description ?? '',
    date: transaction?.tx_date ?? todayIso(),
    categoryId: transaction?.category_id ? String(transaction.category_id) : '',
    method: transaction?.payment_method ?? '',
    note: transaction?.note ?? '',
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  // Callback ref (not useRef) so setting it re-renders this component — CategorySelect
  // needs the actual DOM node as a prop to portal its create-category panel into,
  // and a plain ref's `.current` wouldn't be there yet on the render that first
  // passes it down.
  const [cardEl, setCardEl] = useState<HTMLDivElement | null>(null);

  const methods = ['Tiền mặt', 'Thẻ ATM', 'Thẻ tín dụng', 'Chuyển khoản', 'Ví điện tử'];

  const validate = () => {
    const e: Record<string, string> = {};
    if (!form.amount || isNaN(parseAmount(form.amount))) e.amount = 'Số tiền không hợp lệ.';
    if (!form.desc.trim()) e.desc = 'Vui lòng nhập nội dung.';
    if (!form.categoryId) e.categoryId = 'Vui lòng chọn danh mục.';
    return e;
  };

  const handleSave = async () => {
    const e = validate();
    setErrors(e);
    if (Object.keys(e).length > 0) return;

    setSubmitting(true);
    try {
      const rawAmount = Math.abs(parseAmount(form.amount));
      const payload = {
        tx_date: form.date,
        description: form.desc,
        type,
        category_id: Number(form.categoryId),
        amount: type === 'chi' ? -rawAmount : rawAmount,
        payment_method: form.method || null,
        note: form.note || null,
        // Ties this transaction to the "Tiền mặt" pocket on Ví điện tử (see
        // src/services/wallet.py) so its balance breaks down cash vs. bank instead of
        // one blended number — resolved server-side, this form never sends an id.
        is_cash: form.method === 'Tiền mặt',
      };
      if (isEdit) {
        await updateTransaction(transaction.id, payload);
      } else {
        await createTransaction(payload);
      }
      setSaved(true);
      setTimeout(() => { onSaved(); onClose(); }, 1000);
    } catch {
      setErrors({ desc: isEdit ? 'Không thể cập nhật giao dịch. Vui lòng thử lại.' : 'Không thể lưu giao dịch. Vui lòng thử lại.' });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div ref={setCardEl} className="relative bg-white rounded-2xl w-full max-w-lg border border-slate-100 shadow-xl">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100">
          <h3 className="font-semibold text-lg text-slate-900">{isEdit ? 'Sửa giao dịch' : 'Thêm giao dịch'}</h3>
          <button onClick={onClose} className="w-8 h-8 rounded-xl bg-slate-100 flex items-center justify-center hover:bg-slate-200 transition-fast text-slate-500 text-lg">×</button>
        </div>

        {saved ? (
          <div className="p-8 text-center">
            <div className="w-14 h-14 rounded-full bg-emerald-50 flex items-center justify-center mx-auto mb-3">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none"><path d="M20 6L9 17l-5-5" stroke="#10b981" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
            </div>
            <p className="font-semibold text-slate-900">{isEdit ? 'Đã cập nhật giao dịch!' : 'Đã lưu giao dịch!'}</p>
          </div>
        ) : (
          <div className="p-6 space-y-4">
            {/* Type toggle */}
            <div className="flex rounded-xl overflow-hidden border border-slate-200">
              {(['chi', 'thu'] as const).map(t => (
                <button key={t} onClick={() => { setType(t); setForm(f => ({ ...f, categoryId: '' })); }}
                  className={`flex-1 py-2.5 text-sm font-semibold transition-fast flex items-center justify-center gap-1.5 ${type === t ? (t === 'chi' ? 'bg-red-500 text-white' : 'bg-emerald-500 text-white') : 'text-slate-500 hover:bg-slate-50'}`}>
                  {t === 'chi' ? <TrendingDown className="w-4 h-4" /> : <TrendingUp className="w-4 h-4" />}
                  {t === 'chi' ? 'Chi tiêu' : 'Thu nhập'}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="col-span-2">
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Số tiền <span className="text-red-500">*</span></label>
                <input type="text" value={form.amount} onChange={e => setForm(f => ({ ...f, amount: e.target.value }))}
                  placeholder="VD: 150.000"
                  className={`w-full px-3 py-2.5 rounded-lg border bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500 ${errors.amount ? 'border-red-400' : 'border-slate-200'}`} />
                {errors.amount && <p className="text-red-500 text-xs mt-1">{errors.amount}</p>}
              </div>
              <div className="col-span-2">
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Nội dung <span className="text-red-500">*</span></label>
                <input type="text" value={form.desc} onChange={e => setForm(f => ({ ...f, desc: e.target.value }))}
                  placeholder="VD: Bún bò Huế, lương tháng..."
                  className={`w-full px-3 py-2.5 rounded-lg border bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500 ${errors.desc ? 'border-red-400' : 'border-slate-200'}`} />
                {errors.desc && <p className="text-red-500 text-xs mt-1">{errors.desc}</p>}
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Ngày giao dịch</label>
                <input type="date" value={form.date} onChange={e => setForm(f => ({ ...f, date: e.target.value }))}
                  className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Danh mục <span className="text-red-500">*</span></label>
                <CategorySelect
                  categories={categories} type={type} value={form.categoryId}
                  onChange={categoryId => setForm(f => ({ ...f, categoryId }))}
                  onCategoryCreated={onCategoryCreated}
                  error={errors.categoryId}
                  portalTarget={cardEl}
                />
                {errors.categoryId && <p className="text-red-500 text-xs mt-1">{errors.categoryId}</p>}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Phương thức thanh toán</label>
                <select value={form.method} onChange={e => setForm(f => ({ ...f, method: e.target.value }))}
                  className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
                  <option value="">Chọn phương thức</option>
                  {methods.map(m => <option key={m}>{m}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-400 mb-1">Ghi chú</label>
                <input type="text" value={form.note} onChange={e => setForm(f => ({ ...f, note: e.target.value }))}
                  placeholder="Ghi chú thêm..."
                  className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
              </div>
            </div>
          </div>
        )}

        {!saved && (
          <div className="flex gap-3 px-6 pb-5">
            <button onClick={onClose} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Hủy</button>
            <button onClick={handleSave} disabled={submitting}
              className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold transition-fast hover:bg-emerald-700 disabled:opacity-60">
              {submitting ? 'Đang lưu...' : isEdit ? 'Cập nhật giao dịch' : 'Lưu giao dịch'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

interface LinkRefundModalProps {
  refundTx: Transaction;
  chiCandidates: Transaction[];
  categoriesById: Record<number, Category>;
  onClose: () => void;
  onSaved: (updated: Transaction) => void;
}

// Lets the user tell the app that a `thu` (income) row is actually a refund/reversal
// of an earlier `chi` (expense) row, instead of two independent transactions — see
// Transaction.linked_transaction_id. Without this link, budgets/reports/AI insights
// double-count a refunded purchase as both real spend AND unrelated new income.
function LinkRefundModal({ refundTx, chiCandidates, categoriesById, onClose, onSaved }: LinkRefundModalProps) {
  const [search, setSearch] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const filtered = chiCandidates.filter(tx =>
    !search || tx.description.toLowerCase().includes(search.toLowerCase())
  );

  const handlePick = async (original: Transaction) => {
    setSaving(true);
    setError('');
    try {
      const updated = await updateTransaction(refundTx.id, { linked_transaction_id: original.id });
      onSaved(updated);
      onClose();
    } catch {
      setError('Không thể liên kết giao dịch. Vui lòng thử lại.');
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl w-full max-w-md border border-slate-100 shadow-xl">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100">
          <div>
            <h3 className="font-semibold text-lg text-slate-900">Liên kết hoàn tiền</h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Chọn giao dịch Chi mà khoản thu &quot;{refundTx.description}&quot; ({fmt(refundTx.amount)}) hoàn tiền lại
            </p>
          </div>
          <button onClick={onClose} className="w-8 h-8 rounded-xl bg-slate-100 flex items-center justify-center hover:bg-slate-200 transition-fast text-slate-500 text-lg flex-shrink-0">×</button>
        </div>

        <div className="p-4 space-y-3">
          <input type="text" placeholder="Tìm giao dịch chi..." value={search} onChange={e => setSearch(e.target.value)} autoFocus
            className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />

          {error && <p className="text-red-500 text-xs">{error}</p>}

          <div className="max-h-72 overflow-y-auto space-y-1.5">
            {filtered.length === 0 && (
              <p className="text-center text-sm text-slate-400 py-6">Không tìm thấy giao dịch chi phù hợp.</p>
            )}
            {filtered.map(tx => (
              <button key={tx.id} type="button" disabled={saving} onClick={() => handlePick(tx)}
                className="w-full text-left px-3 py-2.5 rounded-xl border border-slate-100 hover:border-emerald-300 hover:bg-emerald-50 transition-fast disabled:opacity-60 flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-sm font-medium text-slate-900 truncate">{tx.description}</p>
                  <p className="text-xs text-slate-400 mt-0.5">
                    {formatDate(tx.tx_date)} · {tx.category_id ? categoriesById[tx.category_id]?.name ?? 'Khác' : 'Khác'}
                  </p>
                </div>
                <span className="text-sm font-semibold font-mono text-red-500 whitespace-nowrap">{fmt(tx.amount)}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function DeleteModal({ onClose, onConfirm }: { onClose: () => void; onConfirm: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl w-full max-w-sm border border-slate-100 shadow-xl p-6 text-center">
        <div className="w-12 h-12 rounded-full bg-red-50 flex items-center justify-center mx-auto mb-4">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6" stroke="#ef4444" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg>
        </div>
        <h3 className="font-semibold text-lg text-slate-900 mb-2">Xóa giao dịch?</h3>
        <p className="text-sm text-slate-500 mb-5">Hành động này không thể hoàn tác. Giao dịch sẽ bị xóa vĩnh viễn.</p>
        <div className="flex gap-3">
          <button onClick={onClose} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Hủy</button>
          <button onClick={onConfirm} className="flex-1 py-2.5 rounded-xl bg-red-500 text-white text-sm font-semibold hover:bg-red-600 transition-fast">Xóa</button>
        </div>
      </div>
    </div>
  );
}

export default function Transactions() {
  const router = useRouter();
  const [txList, setTxList] = useState<Transaction[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [catFilter, setCatFilter] = useState('');
  const [periodFilter, setPeriodFilter] = useState('');
  const [page, setPage] = useState(1);
  const [showAdd, setShowAdd] = useState(false);
  const [editingTx, setEditingTx] = useState<Transaction | null>(null);
  const [deleteId, setDeleteId] = useState<number | null>(null);
  const [highlightedIds, setHighlightedIds] = useState<Set<number>>(new Set());
  const [linkingTx, setLinkingTx] = useState<Transaction | null>(null);
  // Suggestions a user has said "Không phải" to. Backed by localStorage (loaded in the
  // effect below), not just component state — a plain useState resets on every remount.
  // Deliberately localStorage, not sessionStorage: sessionStorage is cleared whenever the
  // tab/browser closes, which is exactly the bug a user hit — "Không phải" only lasted
  // until they logged out and back in. Not synced to the account (per-browser only), but
  // that's an acceptable trade for a low-stakes dismissal. Starts empty here (not read
  // directly in the initializer) since localStorage doesn't exist during Next.js's
  // server-side render pass of this "use client" page.
  const [dismissedSuggestionIds, setDismissedSuggestionIds] = useState<Set<number>>(new Set());
  const [confirmingSuggestionId, setConfirmingSuggestionId] = useState<number | null>(null);
  // Same localStorage-backed "Không phải" persistence as refund suggestions above, kept
  // as separate keys/state so dismissing one kind of suggestion doesn't also hide the other.
  const [dismissedDuplicateChargeIds, setDismissedDuplicateChargeIds] = useState<Set<number>>(new Set());
  const [deletingDuplicateId, setDeletingDuplicateId] = useState<number | null>(null);
  const [dismissedTransferIds, setDismissedTransferIds] = useState<Set<number>>(new Set());
  const [confirmingTransferId, setConfirmingTransferId] = useState<number | null>(null);

  const categoriesById = Object.fromEntries(categories.map(c => [c.id, c]));
  const txById = Object.fromEntries(txList.map(tx => [tx.id, tx]));
  // original chi id -> total refunded so far, for the "Đã hoàn tiền" badge below.
  const refundedByOriginalId = txList.reduce<Record<number, number>>((acc, tx) => {
    if (tx.type === 'thu' && tx.linked_transaction_id) {
      acc[tx.linked_transaction_id] = (acc[tx.linked_transaction_id] ?? 0) + tx.amount;
    }
    return acc;
  }, {});
  const chiCandidates = txList.filter(tx => tx.type === 'chi');
  const refundSuggestions = txList
    .filter(tx => tx.type === 'thu' && !tx.linked_transaction_id && !dismissedSuggestionIds.has(tx.id))
    .map(thu => {
      const chi = findRefundSuggestion(thu, chiCandidates, refundedByOriginalId);
      return chi ? { thu, chi } : null;
    })
    .filter((s): s is { thu: Transaction; chi: Transaction } => s !== null);

  // Already-resolved chi rows (a transfer's own leg) shouldn't be re-suggested as a
  // duplicate charge or matched again as a transfer.
  const unresolvedChiCandidates = chiCandidates.filter(tx => !tx.is_internal_transfer);
  const duplicateChargeSuggestions = unresolvedChiCandidates
    .filter(tx => !dismissedDuplicateChargeIds.has(tx.id))
    .map(candidate => {
      const original = findDuplicateChargeSuggestion(candidate, unresolvedChiCandidates);
      return original ? { duplicate: candidate, original } : null;
    })
    .filter((s): s is { duplicate: Transaction; original: Transaction } => s !== null);

  const transferSuggestions = txList
    .filter(tx => tx.type === 'thu' && !tx.is_internal_transfer && !dismissedTransferIds.has(tx.id))
    .map(thu => {
      const chi = findInternalTransferSuggestion(thu, unresolvedChiCandidates);
      return chi ? { thu, chi } : null;
    })
    .filter((s): s is { thu: Transaction; chi: Transaction } => s !== null);

  const handleConfirmSuggestion = async (thuId: number, chiId: number) => {
    setConfirmingSuggestionId(thuId);
    try {
      await updateTransaction(thuId, { linked_transaction_id: chiId });
      await loadData(true);
    } catch {
      setError('Không thể liên kết giao dịch. Vui lòng thử lại.');
    } finally {
      setConfirmingSuggestionId(null);
    }
  };

  const handleDismissSuggestion = (thuId: number) => {
    setDismissedSuggestionIds(prev => {
      const next = new Set(prev).add(thuId);
      try {
        localStorage.setItem(DISMISSED_REFUND_SUGGESTIONS_KEY, JSON.stringify([...next]));
      } catch {
        // localStorage unavailable — dismissal still works for the rest of this page visit
      }
      return next;
    });
  };

  const handleDeleteDuplicateSuggestion = async (txId: number) => {
    setDeletingDuplicateId(txId);
    try {
      await deleteTransaction(txId);
      setTxList(t => t.filter(tx => tx.id !== txId));
    } catch {
      setError('Không thể xóa giao dịch. Vui lòng thử lại.');
    } finally {
      setDeletingDuplicateId(null);
    }
  };

  const handleDismissDuplicateSuggestion = (txId: number) => {
    setDismissedDuplicateChargeIds(prev => {
      const next = new Set(prev).add(txId);
      try {
        localStorage.setItem(DISMISSED_DUPLICATE_CHARGE_SUGGESTIONS_KEY, JSON.stringify([...next]));
      } catch {
        // localStorage unavailable — dismissal still works for the rest of this page visit
      }
      return next;
    });
  };

  const handleConfirmTransfer = async (thuId: number, chiId: number) => {
    setConfirmingTransferId(thuId);
    try {
      // Both legs must be marked — a transfer isn't real income or expense on either side.
      await Promise.all([
        updateTransaction(thuId, { is_internal_transfer: true }),
        updateTransaction(chiId, { is_internal_transfer: true }),
      ]);
      await loadData(true);
    } catch {
      setError('Không thể đánh dấu chuyển khoản nội bộ. Vui lòng thử lại.');
    } finally {
      setConfirmingTransferId(null);
    }
  };

  const handleDismissTransfer = (thuId: number) => {
    setDismissedTransferIds(prev => {
      const next = new Set(prev).add(thuId);
      try {
        localStorage.setItem(DISMISSED_TRANSFER_SUGGESTIONS_KEY, JSON.stringify([...next]));
      } catch {
        // localStorage unavailable — dismissal still works for the rest of this page visit
      }
      return next;
    });
  };

  const loadData = async (silent = false) => {
    if (!silent) setLoading(true);
    setError('');
    try {
      const [tx, cats] = await Promise.all([
        listTransactions({ per_page: 500 }),
        listCategories(),
      ]);
      setTxList(tx);
      setCategories(cats);
      const pendingIds = consumeStagedTransactionHighlight();
      if (pendingIds.length > 0) {
        // Jump to whichever page has the first staged id — good enough since callers
        // stage ids that were just created together (same tx_date), so they land on
        // the same page in the default newest-first sort almost always.
        const index = tx.findIndex(item => pendingIds.includes(item.id));
        if (index >= 0) {
          setPage(Math.floor(index / TRANSACTIONS_PER_PAGE) + 1);
          setHighlightedIds(new Set(pendingIds));
          window.setTimeout(() => setHighlightedIds(new Set()), 5000);
        }
      }
    } catch {
      if (!silent) setError('Không thể tải giao dịch. Vui lòng kiểm tra kết nối tới máy chủ.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    // Polling (not WebSocket) so a transaction synced by the SePay webhook shows up
    // without a manual refresh — same pattern as UserSidebarLayout's notification poll.
    // silent=true skips the full-page loading state so the table doesn't flicker every tick.
    const interval = setInterval(() => loadData(true), TRANSACTIONS_POLL_MS);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    // Pre-fill filters from links like a dashboard insight's "Xem giao dịch" button
    // (?category=Ăn+uống&type=chi), so landing here actually shows the relevant rows
    // instead of the full unfiltered list. Read directly off the URL (not useSearchParams)
    // since this only ever needs to run once, client-side, on first mount.
    const params = new URLSearchParams(window.location.search);
    const categoryParam = params.get('category');
    const typeParam = params.get('type');
    const periodParam = params.get('period');
    if (categoryParam) setCatFilter(categoryParam);
    if (typeParam === 'chi' || typeParam === 'thu') setTypeFilter(typeParam);
    if (periodParam) setPeriodFilter(periodParam);
  }, []);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(DISMISSED_REFUND_SUGGESTIONS_KEY);
      if (raw) setDismissedSuggestionIds(new Set(JSON.parse(raw)));
    } catch {
      // localStorage unavailable (private mode etc.) — suggestions just won't stay dismissed
    }
    try {
      const raw = localStorage.getItem(DISMISSED_DUPLICATE_CHARGE_SUGGESTIONS_KEY);
      if (raw) setDismissedDuplicateChargeIds(new Set(JSON.parse(raw)));
    } catch {
      // localStorage unavailable
    }
    try {
      const raw = localStorage.getItem(DISMISSED_TRANSFER_SUGGESTIONS_KEY);
      if (raw) setDismissedTransferIds(new Set(JSON.parse(raw)));
    } catch {
      // localStorage unavailable
    }
  }, []);

  const filtered = txList.filter(tx => {
    const catName = tx.category_id ? categoriesById[tx.category_id]?.name : 'Khác';
    return (!search || tx.description.toLowerCase().includes(search.toLowerCase())) &&
      (!typeFilter || tx.type === typeFilter) &&
      (!catFilter || catName === catFilter) &&
      (!periodFilter || tx.tx_date.startsWith(periodFilter));
  });

  const perPage = TRANSACTIONS_PER_PAGE;
  const totalPages = Math.ceil(filtered.length / perPage) || 1;
  const paged = filtered.slice((page - 1) * perPage, page * perPage);
  const categoryNames = Array.from(new Set(categories.map(c => c.name)));
  const availablePeriods = Array.from(new Set(txList.map(tx => tx.tx_date.slice(0, 7)))).sort((a, b) => b.localeCompare(a));

  const handleDelete = async () => {
    if (deleteId === null) return;
    try {
      await deleteTransaction(deleteId);
      setTxList(t => t.filter(tx => tx.id !== deleteId));
    } catch {
      setError('Không thể xóa giao dịch. Vui lòng thử lại.');
    } finally {
      setDeleteId(null);
    }
  };

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Giao dịch</h2>
          <p className="text-sm text-slate-400 mt-0.5">{filtered.length} giao dịch</p>
        </div>
        <div className="flex gap-2.5">
          <button onClick={() => setShowAdd(true)}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            Thêm giao dịch
          </button>
          <button onClick={() => router.push('/user/import-csv')} className="flex items-center gap-2 px-4 py-2 rounded-xl text-slate-600 text-sm font-semibold bg-white border border-slate-200 hover:border-slate-300 hover:text-slate-900 hover:bg-slate-50 transition-fast">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="7,10 12,15 17,10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            Import sao kê
          </button>
        </div>
      </div>

      {error && (
        <div className="px-4 py-3 rounded-xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      {refundSuggestions.length > 0 && (
        <div className="bg-sky-50 border border-sky-200 rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center gap-2">
            <Link2 className="w-4 h-4 text-sky-600 flex-shrink-0" />
            <p className="text-sm font-semibold text-sky-900">
              {refundSuggestions.length} gợi ý liên kết hoàn tiền — không tự động áp dụng, bạn xác nhận từng khoản
            </p>
          </div>
          <div className="space-y-2">
            {refundSuggestions.map(({ thu, chi }) => (
              <div key={thu.id} className="flex items-center justify-between gap-3 bg-white rounded-xl border border-sky-100 px-3.5 py-2.5 flex-wrap">
                <p className="text-sm text-slate-700 min-w-0">
                  Khoản thu <span className="font-semibold text-slate-900">&quot;{thu.description}&quot;</span> ({fmt(thu.amount)}, {formatDate(thu.tx_date)}) có phải hoàn tiền cho{' '}
                  <span className="font-semibold text-slate-900">&quot;{chi.description}&quot;</span> ({fmt(chi.amount)}, {formatDate(chi.tx_date)}) không?
                </p>
                <div className="flex gap-2 flex-shrink-0">
                  <button onClick={() => handleDismissSuggestion(thu.id)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-500 hover:bg-slate-50 transition-fast">
                    Không phải
                  </button>
                  <button onClick={() => handleConfirmSuggestion(thu.id, chi.id)} disabled={confirmingSuggestionId === thu.id}
                    className="px-3 py-1.5 rounded-lg bg-sky-600 text-white text-xs font-semibold hover:bg-sky-700 transition-fast disabled:opacity-60">
                    {confirmingSuggestionId === thu.id ? 'Đang liên kết...' : 'Đúng, liên kết'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {duplicateChargeSuggestions.length > 0 && (
        <div className="bg-red-50 border border-red-200 rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-red-600 flex-shrink-0" />
            <p className="text-sm font-semibold text-red-900">
              {duplicateChargeSuggestions.length} cặp giao dịch có thể bị trừ tiền 2 lần — không tự động xoá, bạn xác nhận từng khoản
            </p>
          </div>
          <div className="space-y-2">
            {duplicateChargeSuggestions.map(({ duplicate, original }) => (
              <div key={duplicate.id} className="flex items-center justify-between gap-3 bg-white rounded-xl border border-red-100 px-3.5 py-2.5 flex-wrap">
                <p className="text-sm text-slate-700 min-w-0">
                  <span className="font-semibold text-slate-900">&quot;{duplicate.description}&quot;</span> ({fmt(duplicate.amount)}, {formatDate(duplicate.tx_date)}) trùng số tiền với{' '}
                  <span className="font-semibold text-slate-900">&quot;{original.description}&quot;</span> ({formatDate(original.tx_date)}) — có bị trừ tiền 2 lần không?
                </p>
                <div className="flex gap-2 flex-shrink-0">
                  <button onClick={() => handleDismissDuplicateSuggestion(duplicate.id)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-500 hover:bg-slate-50 transition-fast">
                    Không phải trùng
                  </button>
                  <button onClick={() => handleDeleteDuplicateSuggestion(duplicate.id)} disabled={deletingDuplicateId === duplicate.id}
                    className="px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs font-semibold hover:bg-red-700 transition-fast disabled:opacity-60">
                    {deletingDuplicateId === duplicate.id ? 'Đang xoá...' : 'Xoá khoản trùng'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {transferSuggestions.length > 0 && (
        <div className="bg-violet-50 border border-violet-200 rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center gap-2">
            <ArrowLeftRight className="w-4 h-4 text-violet-600 flex-shrink-0" />
            <p className="text-sm font-semibold text-violet-900">
              {transferSuggestions.length} gợi ý chuyển khoản nội bộ — không tự động áp dụng, bạn xác nhận từng khoản
            </p>
          </div>
          <div className="space-y-2">
            {transferSuggestions.map(({ thu, chi }) => (
              <div key={thu.id} className="flex items-center justify-between gap-3 bg-white rounded-xl border border-violet-100 px-3.5 py-2.5 flex-wrap">
                <p className="text-sm text-slate-700 min-w-0">
                  Khoản thu <span className="font-semibold text-slate-900">&quot;{thu.description}&quot;</span> ({fmt(thu.amount)}, {formatDate(thu.tx_date)}) có phải chuyển khoản từ{' '}
                  <span className="font-semibold text-slate-900">&quot;{chi.description}&quot;</span> ({formatDate(chi.tx_date)}) sang tài khoản khác của bạn không?
                </p>
                <div className="flex gap-2 flex-shrink-0">
                  <button onClick={() => handleDismissTransfer(thu.id)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-500 hover:bg-slate-50 transition-fast">
                    Không phải
                  </button>
                  <button onClick={() => handleConfirmTransfer(thu.id, chi.id)} disabled={confirmingTransferId === thu.id}
                    className="px-3 py-1.5 rounded-lg bg-violet-600 text-white text-xs font-semibold hover:bg-violet-700 transition-fast disabled:opacity-60">
                    {confirmingTransferId === thu.id ? 'Đang đánh dấu...' : 'Đúng, chuyển khoản nội bộ'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="flex gap-3 flex-wrap">
        <input type="text" placeholder="Tìm kiếm giao dịch..." value={search} onChange={e => { setSearch(e.target.value); setPage(1); }}
          className="flex-1 min-w-48 px-4 py-2 rounded-lg border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
        <select value={periodFilter} onChange={e => { setPeriodFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm text-slate-600 focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
          <option value="">Tất cả tháng</option>
          {availablePeriods.map(p => <option key={p} value={p}>{monthLabel(p)}</option>)}
        </select>
        <select value={typeFilter} onChange={e => { setTypeFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm text-slate-600 focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
          <option value="">Tất cả loại</option>
          <option value="thu">Thu nhập</option>
          <option value="chi">Chi tiêu</option>
        </select>
        <select value={catFilter} onChange={e => { setCatFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm text-slate-600 focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
          <option value="">Tất cả danh mục</option>
          {categoryNames.map(c => <option key={c}>{c}</option>)}
        </select>
      </div>

      {/* Table */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
        {loading ? (
          <div className="py-20 text-center text-slate-400 text-sm">Đang tải giao dịch...</div>
        ) : paged.length === 0 ? (
          <div className="py-20 text-center">
            <div className="w-16 h-16 rounded-full bg-slate-100 flex items-center justify-center mx-auto mb-4"><CreditCard className="w-7 h-7 text-slate-400" /></div>
            <p className="text-slate-900 font-medium">Không có giao dịch nào</p>
            <p className="text-slate-400 text-sm mt-1">Thử thay đổi bộ lọc hoặc thêm giao dịch mới</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50">
                  {['Ngày', 'Nội dung', 'Loại', 'Danh mục', 'Số tiền', 'Trạng thái', 'Thao tác'].map(h => (
                    <th key={h} className={`text-left py-3 px-2 sm:px-4 text-xs font-mono uppercase tracking-wide font-semibold text-slate-500 ${
                      h === 'Loại' || h === 'Trạng thái' ? 'hidden md:table-cell' : h === 'Danh mục' ? 'hidden sm:table-cell' : ''
                    }`}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {paged.map(tx => (
                  <tr key={tx.id} className={`border-b border-slate-100 transition-all ${highlightedIds.has(tx.id) ? 'bg-emerald-50 ring-1 ring-inset ring-emerald-300' : 'hover:bg-slate-50'}`}>
                    <td className="py-3.5 px-2 sm:px-4 text-xs text-slate-400 whitespace-nowrap">{formatDate(tx.tx_date)}</td>
                    <td className="py-3.5 px-2 sm:px-4 font-medium text-slate-900">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span>{tx.description}</span>
                        <span className={`sm:hidden text-xs px-2 py-0.5 rounded-full font-medium ${tx.type === 'thu' ? 'bg-emerald-50 text-emerald-600' : 'bg-red-50 text-red-500'}`}>
                          {tx.type === 'thu' ? 'Thu' : 'Chi'}
                        </span>
                        {tx.source === 'sepay' && (
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-blue-50 text-blue-600 whitespace-nowrap">SePay</span>
                        )}
                        {tx.classification_status === 'needs_review' && (
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-50 text-amber-600 whitespace-nowrap" title="Danh mục do AI đề xuất có độ tin cậy thấp — kiểm tra lại và sửa nếu cần">
                            Cần xem lại
                          </span>
                        )}
                        {tx.type === 'thu' && tx.linked_transaction_id && (
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-sky-50 text-sky-600 whitespace-nowrap" title="Khoản thu này đã được trừ ngược lại vào chi tiêu gốc, không tính là thu nhập mới">
                            Hoàn tiền cho: {txById[tx.linked_transaction_id]?.description ?? `GD#${tx.linked_transaction_id}`}
                          </span>
                        )}
                        {tx.type === 'chi' && refundedByOriginalId[tx.id] > 0 && (
                          <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full whitespace-nowrap ${
                            refundedByOriginalId[tx.id] >= Math.abs(tx.amount) ? 'bg-emerald-50 text-emerald-600' : 'bg-amber-50 text-amber-600'
                          }`} title="Ngân sách/báo cáo đã trừ đi phần hoàn tiền này">
                            {refundedByOriginalId[tx.id] >= Math.abs(tx.amount) ? 'Đã hoàn tiền toàn bộ' : 'Đã hoàn tiền một phần'}
                          </span>
                        )}
                        {tx.is_internal_transfer && (
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-violet-50 text-violet-600 whitespace-nowrap" title="Chuyển khoản giữa các tài khoản của chính bạn — không tính vào thu/chi khi tính tổng">
                            Chuyển khoản nội bộ
                          </span>
                        )}
                      </div>
                      {tx.merchant && <div className="text-xs font-normal text-slate-400 mt-0.5">{tx.merchant}</div>}
                    </td>
                    <td className="hidden md:table-cell py-3.5 px-2 sm:px-4">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${tx.type === 'thu' ? 'bg-emerald-50 text-emerald-600' : 'bg-red-50 text-red-500'}`}>
                        {tx.type === 'thu' ? 'Thu nhập' : 'Chi tiêu'}
                      </span>
                    </td>
                    <td className="hidden sm:table-cell py-3.5 px-2 sm:px-4">
                      <span className="text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-500">
                        {tx.category_id ? categoriesById[tx.category_id]?.name ?? 'Khác' : 'Khác'}
                      </span>
                    </td>
                    <td className={`py-3.5 px-2 sm:px-4 font-semibold font-mono whitespace-nowrap ${tx.amount > 0 ? 'text-emerald-600' : 'text-red-500'}`}>
                      {fmt(tx.amount)}
                    </td>
                    <td className="hidden md:table-cell py-3.5 px-2 sm:px-4">
                      <span className={`text-xs px-2 py-0.5 rounded-full ${tx.status === 'hoan_thanh' ? 'bg-emerald-50 text-emerald-600' : tx.status === 'that_bai' ? 'bg-red-50 text-red-500' : 'bg-amber-50 text-amber-500'}`}>{STATUS_LABEL[tx.status]}</span>
                    </td>
                    <td className="py-3.5 px-2 sm:px-4">
                      <div className="flex items-center gap-1.5">
                        {tx.type === 'thu' && (
                          tx.linked_transaction_id ? (
                            <button onClick={() => updateTransaction(tx.id, { linked_transaction_id: null }).then(() => loadData())}
                              title="Bỏ liên kết hoàn tiền"
                              className="w-7 h-7 rounded-xl bg-sky-50 text-sky-600 hover:bg-sky-100 flex items-center justify-center transition-fast hover-lift-sm">
                              <Unlink2 className="w-3 h-3" />
                            </button>
                          ) : (
                            <button onClick={() => setLinkingTx(tx)} title="Liên kết là khoản hoàn tiền"
                              className="w-7 h-7 rounded-xl bg-slate-100 hover:bg-sky-100 hover:text-sky-600 flex items-center justify-center transition-fast text-slate-500 hover-lift-sm">
                              <Link2 className="w-3 h-3" />
                            </button>
                          )
                        )}
                        <button onClick={() => setEditingTx(tx)} className="w-7 h-7 rounded-xl bg-slate-100 hover:bg-emerald-100 hover:text-emerald-600 flex items-center justify-center transition-fast text-slate-500 hover-lift-sm">
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                        </button>
                        <button onClick={() => setDeleteId(tx.id)} className="w-7 h-7 rounded-xl bg-slate-100 hover:bg-red-100 hover:text-red-500 flex items-center justify-center transition-fast text-slate-500 hover-lift-sm">
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/></svg>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100">
            <p className="text-xs text-slate-400">Trang {page} / {totalPages}</p>
            <div className="flex gap-1.5">
              <button disabled={page <= 1} onClick={() => setPage(p => p - 1)}
                className="px-3 py-1.5 text-xs rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-fast">← Trước</button>
              <button disabled={page >= totalPages} onClick={() => setPage(p => p + 1)}
                className="px-3 py-1.5 text-xs rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-fast">Sau →</button>
            </div>
          </div>
        )}
      </div>

      {showAdd && (
        <TxModal categories={categories} onClose={() => setShowAdd(false)} onSaved={loadData}
          onCategoryCreated={c => setCategories(prev => [...prev, c])} />
      )}
      {editingTx && (
        <TxModal categories={categories} transaction={editingTx} onClose={() => setEditingTx(null)} onSaved={loadData}
          onCategoryCreated={c => setCategories(prev => [...prev, c])} />
      )}
      {deleteId !== null && <DeleteModal onClose={() => setDeleteId(null)} onConfirm={handleDelete} />}
      {linkingTx && (
        <LinkRefundModal
          refundTx={linkingTx}
          chiCandidates={txList.filter(tx => tx.type === 'chi')}
          categoriesById={categoriesById}
          onClose={() => setLinkingTx(null)}
          onSaved={() => loadData()}
        />
      )}
    </div>
  );
}
