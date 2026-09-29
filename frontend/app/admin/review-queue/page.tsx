"use client";

import { useEffect, useState } from 'react';
import { CheckCircle2, EyeOff, Inbox, ShieldCheck, X } from 'lucide-react';
import { adminGetReviewQueue, adminResolveReviewItem, type ReviewQueue, type ReviewQueueItem } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';

const formatMoney = (amount: number) => `${Math.abs(amount).toLocaleString('vi-VN')} ₫`;

export default function ReviewQueuePage() {
  const { adminRole } = useAuth();
  const canResolve = (adminRole ?? 'super_admin') !== 'read_only';
  const [data, setData] = useState<ReviewQueue | null>(null);
  const [selected, setSelected] = useState<ReviewQueueItem | null>(null);
  const [categoryId, setCategoryId] = useState('');
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const queue = await adminGetReviewQueue();
      setData(queue);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể tải hàng đợi');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const openItem = (item: ReviewQueueItem) => {
    setSelected(item);
    setCategoryId(item.current_category_id ? String(item.current_category_id) : '');
    setNotes('');
    setError('');
  };

  const resolve = async () => {
    if (!selected || !categoryId || notes.trim().length < 3) return;
    setSaving(true);
    setError('');
    try {
      await adminResolveReviewItem(selected.id, Number(categoryId), notes.trim());
      setData(current => current ? { ...current, items: current.items.filter(item => item.id !== selected.id) } : current);
      setSelected(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể lưu quyết định');
    } finally {
      setSaving(false);
    }
  };

  const categories = data?.categories.filter(category => category.type === selected?.type) ?? [];

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Hàng đợi duyệt AI</h2>
          <p className="text-sm text-slate-500 mt-1">Xử lý các phân loại có confidence thấp theo nguyên tắc tối thiểu dữ liệu.</p>
        </div>
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
          <EyeOff className="h-4 w-4" /> PII đã được che ở API
        </div>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[1fr_360px]">
        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Inbox className="h-4 w-4 text-amber-500" /> Chờ xử lý</div>
            <span className="rounded-full bg-amber-50 px-2.5 py-1 font-mono text-xs text-amber-700">{data?.items.length ?? 0} mục</span>
          </div>
          {loading ? (
            <div className="py-20 text-center text-sm text-slate-400">Đang tải hàng đợi...</div>
          ) : !data?.items.length ? (
            <div className="flex flex-col items-center py-20 text-center"><CheckCircle2 className="mb-3 h-9 w-9 text-emerald-500" /><p className="font-medium text-slate-800">Queue đã sạch</p><p className="mt-1 text-sm text-slate-400">Không có phân loại confidence thấp đang chờ.</p></div>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.items.map(item => (
                <button key={item.id} onClick={() => openItem(item)} className={`grid w-full grid-cols-[1fr_auto] gap-4 px-5 py-4 text-left transition-colors hover:bg-slate-50 ${selected?.id === item.id ? 'bg-emerald-50/60' : ''}`}>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="truncate text-sm font-semibold text-slate-900">{item.description_masked || 'Không có mô tả'}</span>
                      <span className="rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-500">{item.source}</span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 font-mono text-xs text-slate-400">
                      <span>{item.user_ref}</span><span>{item.tx_date}</span><span>{item.type === 'chi' ? 'Chi' : 'Thu'}</span>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className={item.type === 'chi' ? 'text-sm font-semibold text-rose-600' : 'text-sm font-semibold text-emerald-600'}>{formatMoney(item.amount)}</p>
                    <p className="mt-1 text-xs text-amber-600">Confidence {item.classification_confidence === null ? '—' : `${Math.round(item.classification_confidence * 100)}%`}</p>
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>

        <aside className="h-fit rounded-2xl border border-slate-200 bg-slate-900 p-5 text-white xl:sticky xl:top-5">
          {!selected ? (
            <div className="py-14 text-center"><ShieldCheck className="mx-auto mb-3 h-8 w-8 text-slate-500" /><p className="text-sm text-slate-300">Chọn một mục để xem và quyết định.</p></div>
          ) : (
            <div className="space-y-5">
              <div className="flex items-start justify-between gap-3"><div><p className="font-mono text-xs text-emerald-400">REVIEW #{selected.id}</p><h3 className="mt-1 font-semibold">Xác nhận danh mục</h3></div><button onClick={() => setSelected(null)} className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white hover-lift-sm transition-fast"><X className="h-4 w-4" /></button></div>
              <div className="rounded-xl border border-white/10 bg-white/5 p-3"><p className="text-xs text-slate-400">Mô tả đã che PII</p><p className="mt-1 text-sm text-slate-100">{selected.description_masked}</p></div>
              <label className="block"><span className="text-xs font-medium text-slate-300">Danh mục chung</span><select value={categoryId} onChange={e => setCategoryId(e.target.value)} disabled={!canResolve} className="mt-1.5 w-full rounded-xl border border-white/10 bg-slate-800 px-3 py-2.5 text-sm text-white outline-none focus:border-emerald-500"><option value="">Chọn danh mục...</option>{categories.map(category => <option key={category.id} value={category.id}>{category.icon} {category.name}</option>)}</select></label>
              <label className="block"><span className="text-xs font-medium text-slate-300">Lý do quyết định</span><textarea value={notes} onChange={e => setNotes(e.target.value)} disabled={!canResolve} maxLength={500} rows={4} placeholder="Ví dụ: Merchant khớp rõ với danh mục Ăn uống" className="mt-1.5 w-full resize-none rounded-xl border border-white/10 bg-slate-800 px-3 py-2.5 text-sm text-white outline-none placeholder:text-slate-600 focus:border-emerald-500" /></label>
              {!canResolve && <p className="rounded-lg bg-amber-400/10 px-3 py-2 text-xs text-amber-300">Scope read-only chỉ được xem dữ liệu đã che.</p>}
              <button onClick={resolve} disabled={!canResolve || !categoryId || notes.trim().length < 3 || saving} className="w-full rounded-xl bg-emerald-500 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-40">{saving ? 'Đang ghi audit...' : 'Duyệt và ghi audit'}</button>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
