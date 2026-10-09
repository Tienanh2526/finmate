"use client";

import { useEffect, useState } from 'react';
import { Activity, BellRing, CircleAlert, CircleCheck, History, Power, RefreshCw, ShieldAlert } from 'lucide-react';
import {
  type AlertHistoryEntry, type ChatEnabled, type CostCircuitBreaker, type OpsAlert, type OpsStatus,
  adminGetAlertHistory, adminGetChatEnabled, adminGetCostCircuitBreaker, adminGetOpsStatus,
  adminSetChatEnabled, adminSetCostCircuitBreaker, apiGetMe,
} from '@/lib/api';
import { useConfirm } from '@/components/ConfirmDialog';

const tone: Record<OpsAlert['status'], string> = {
  normal: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  warning: 'border-amber-200 bg-amber-50 text-amber-700',
  critical: 'border-red-200 bg-red-50 text-red-700',
  unknown: 'border-slate-200 bg-slate-50 text-slate-500',
};

const formatValue = (alert: OpsAlert) => {
  if (alert.unit === 'status') return alert.value === 1 ? 'Online' : 'Offline';
  if (alert.value === null) return 'Chưa đủ dữ liệu';
  if (alert.unit === 'USD') return `$${alert.value.toLocaleString('en-US')}`;
  return `${alert.value.toLocaleString('vi-VN')} ${alert.unit}`;
};

export default function OpsPage() {
  const [data, setData] = useState<OpsStatus | null>(null);
  const [chatEnabled, setChatEnabled] = useState<ChatEnabled | null>(null);
  const [history, setHistory] = useState<AlertHistoryEntry[]>([]);
  const [isSuperAdmin, setIsSuperAdmin] = useState(false);
  const [toggling, setToggling] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [breaker, setBreaker] = useState<CostCircuitBreaker | null>(null);
  const [breakerInput, setBreakerInput] = useState('');
  const [savingBreaker, setSavingBreaker] = useState(false);
  const { confirm, ConfirmDialog } = useConfirm();

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const [ops, chat, alertHistory, me, costBreaker] = await Promise.all([
        adminGetOpsStatus(), adminGetChatEnabled(), adminGetAlertHistory(), apiGetMe(), adminGetCostCircuitBreaker(),
      ]);
      setData(ops);
      setChatEnabled(chat);
      setHistory(alertHistory);
      setIsSuperAdmin((me.admin_role ?? 'super_admin') === 'super_admin');
      setBreaker(costBreaker);
      setBreakerInput(costBreaker.limit_usd !== null ? String(costBreaker.limit_usd) : '');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể tải trạng thái vận hành');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const handleToggleChat = async () => {
    if (!chatEnabled) return;
    const turningOff = chatEnabled.chat_enabled;
    if (turningOff) {
      const ok = await confirm(
        'Tắt AI chat sẽ chặn toàn bộ người dùng gửi tin nhắn tới Finmate AI ngay lập tức. Bạn có chắc chắn?'
      );
      if (!ok) return;
    }
    setToggling(true);
    try {
      setChatEnabled(await adminSetChatEnabled(!turningOff));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể đổi trạng thái AI chat');
    } finally {
      setToggling(false);
    }
  };

  const handleSaveBreaker = async () => {
    const trimmed = breakerInput.trim();
    const parsed = trimmed === '' ? null : Number(trimmed);
    if (parsed !== null && (Number.isNaN(parsed) || parsed < 0)) {
      setError('Ngưỡng phải là một số không âm, hoặc để trống để tắt circuit breaker.');
      return;
    }
    setSavingBreaker(true);
    setError('');
    try {
      setBreaker(await adminSetCostCircuitBreaker(parsed));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể lưu ngưỡng tự động tắt');
    } finally {
      setSavingBreaker(false);
    }
  };

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-start justify-between gap-4">
        <div><h2 className="text-xl font-semibold text-slate-900">Vận hành & cảnh báo</h2><p className="mt-1 text-sm text-slate-500">Cùng một bộ ngưỡng được dùng cho dashboard và email scheduler.</p></div>
        <button onClick={load} disabled={loading} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50"><RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Làm mới</button>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      <section className="relative overflow-hidden rounded-2xl bg-slate-900 p-6 text-white">
        <div className="absolute -right-12 -top-16 h-48 w-48 rounded-full bg-emerald-500/15 blur-2xl" />
        <div className="relative flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4"><div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-white/10"><Activity className="h-6 w-6 text-emerald-400" /></div><div><p className="text-sm text-slate-400">Trạng thái hiện tại</p><p className="text-2xl font-semibold">{data?.active_count ? `${data.active_count} cảnh báo cần chú ý` : 'Hệ thống ổn định'}</p></div></div>
          <div className={`flex items-center gap-2 rounded-xl px-3 py-2 text-xs ${data?.email_configured ? 'bg-emerald-400/10 text-emerald-300' : 'bg-amber-400/10 text-amber-300'}`}><BellRing className="h-4 w-4" />{data?.email_configured ? 'Email alert đã cấu hình' : 'Chưa cấu hình ADMIN_ALERT_EMAIL'}</div>
        </div>
      </section>

      {/* AI kill switch */}
      <section className={`rounded-2xl border p-5 hover-lift transition-fast ${chatEnabled?.chat_enabled === false ? 'border-red-200 bg-red-50' : 'border-slate-100 bg-white'}`}>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className={`flex h-10 w-10 items-center justify-center rounded-xl ${chatEnabled?.chat_enabled === false ? 'bg-red-100 text-red-600' : 'bg-emerald-50 text-emerald-600'}`}><Power className="h-5 w-5" /></div>
            <div>
              <h3 className="font-semibold text-slate-900">AI Chat</h3>
              <p className="text-xs text-slate-500">
                {chatEnabled?.chat_enabled === false
                  ? chatEnabled.disabled_reason === 'auto:cost_limit'
                    ? 'Đang TẮT — TỰ ĐỘNG bởi circuit breaker chi phí, không phải admin'
                    : 'Đang TẮT — người dùng không thể chat với AI'
                  : 'Đang hoạt động bình thường'}
                {chatEnabled?.updated_by_email && chatEnabled.disabled_reason !== 'auto:cost_limit' && <> · Cập nhật gần nhất bởi {chatEnabled.updated_by_email}</>}
              </p>
            </div>
          </div>
          {isSuperAdmin ? (
            <button
              onClick={handleToggleChat}
              disabled={toggling || !chatEnabled}
              className={`rounded-xl px-4 py-2 text-sm font-semibold transition-fast disabled:opacity-50 ${chatEnabled?.chat_enabled === false ? 'bg-emerald-600 text-white hover:bg-emerald-700' : 'bg-red-600 text-white hover:bg-red-700'}`}
            >
              {toggling ? 'Đang xử lý...' : chatEnabled?.chat_enabled === false ? 'Bật lại AI chat' : 'Tắt AI chat (kill switch)'}
            </button>
          ) : (
            <span className="text-xs text-slate-400">Chỉ super_admin mới đổi được</span>
          )}
        </div>
      </section>

      {/* Cost circuit breaker */}
      <section className="rounded-2xl border border-slate-100 bg-white p-5 hover-lift transition-fast">
        <div className="flex items-center gap-3 mb-1">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-50 text-amber-600"><ShieldAlert className="h-5 w-5" /></div>
          <div>
            <h3 className="font-semibold text-slate-900">Ngưỡng tự động tắt AI chat theo chi phí</h3>
            <p className="text-xs text-slate-500">
              Khác với &quot;AI cost hôm nay&quot; (chỉ cảnh báo qua email) — vượt ngưỡng này sẽ tự tắt AI chat cho toàn bộ người dùng, không cần chờ admin bấm tay.
            </p>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-end gap-4">
          <div>
            <p className="text-xs text-slate-400 mb-1">Chi phí AI hôm nay</p>
            <p className="text-lg font-bold font-mono text-slate-900">${(breaker?.daily_cost_usd ?? 0).toFixed(4)}</p>
          </div>
          {isSuperAdmin ? (
            <div className="flex items-end gap-2">
              <label className="block">
                <span className="text-xs text-slate-400 mb-1 block">Ngưỡng tự tắt (USD/ngày, để trống = tắt tính năng)</span>
                <input type="number" min="0" step="0.5" value={breakerInput} onChange={e => setBreakerInput(e.target.value)}
                  placeholder="Chưa cấu hình"
                  className="w-48 rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/30" />
              </label>
              <button onClick={handleSaveBreaker} disabled={savingBreaker}
                className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition-fast hover:bg-slate-800 disabled:opacity-50">
                {savingBreaker ? 'Đang lưu...' : 'Lưu'}
              </button>
            </div>
          ) : (
            <div>
              <p className="text-xs text-slate-400 mb-1">Ngưỡng hiện tại</p>
              <p className="text-sm font-semibold text-slate-700">{breaker?.limit_usd !== null && breaker?.limit_usd !== undefined ? `$${breaker.limit_usd.toFixed(2)}` : 'Chưa cấu hình'}</p>
            </div>
          )}
        </div>
      </section>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {data?.alerts.map(alert => (
          <article key={alert.key} className={`rounded-2xl border p-5 hover-lift transition-fast ${tone[alert.status]}`}>
            <div className="flex items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-[0.14em] opacity-70">{alert.status}</p><h3 className="mt-1 font-semibold text-slate-900">{alert.label}</h3></div>{alert.status === 'normal' ? <CircleCheck className="h-5 w-5" /> : <CircleAlert className="h-5 w-5" />}</div>
            <p className="mt-5 text-2xl font-bold text-slate-900">{formatValue(alert)}</p>
            {alert.unit !== 'status' && <p className="mt-1 font-mono text-xs opacity-70">Ngưỡng: {alert.threshold} {alert.unit}</p>}
            <p className="mt-4 text-xs leading-5 opacity-80">{alert.message}</p>
          </article>
        ))}
      </div>

      {!loading && !data && !error && <div className="py-16 text-center text-sm text-slate-400">Không có dữ liệu vận hành.</div>}

      {/* Alert history */}
      <section className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
        <h3 className="text-slate-900 mb-1 font-semibold text-base flex items-center gap-2"><History className="w-4 h-4 text-slate-400" />Lịch sử cảnh báo</h3>
        <p className="text-xs text-slate-400 mb-4">Tối đa 50 sự kiện gần nhất — mỗi lần cảnh báo bắt đầu hoặc tự phục hồi, không phải mỗi lần kiểm tra</p>
        {history.length === 0 ? (
          <p className="text-sm text-slate-400">Chưa có sự kiện cảnh báo nào được ghi nhận.</p>
        ) : (
          <div className="space-y-2 max-h-[320px] overflow-y-auto">
            {history.map(h => (
              <div key={h.id} className="flex items-center justify-between gap-3 py-2 border-b border-slate-100 last:border-0">
                <div className="min-w-0 flex items-center gap-2">
                  <span className={`text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full flex-shrink-0 ${h.event === 'fired' ? 'bg-red-50 text-red-600' : 'bg-emerald-50 text-emerald-600'}`}>
                    {h.event === 'fired' ? 'Bắt đầu' : 'Đã hết'}
                  </span>
                  <span className="text-sm text-slate-700 truncate">{h.label}</span>
                </div>
                <span className="text-xs text-slate-400 flex-shrink-0">{new Date(h.created_at).toLocaleString('vi-VN')}</span>
              </div>
            ))}
          </div>
        )}
      </section>
      {ConfirmDialog}
    </div>
  );
}
