"use client";

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Bot, CheckCircle2, CreditCard, DollarSign, ThumbsUp, Users, XCircle, Zap, type LucideIcon } from 'lucide-react';
import { type AdminStats, type AgentLog, type ToolStat, adminGetStats, adminGetToolStats, adminListAgentLogs } from '@/lib/api';

const WEEKDAY_VI = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
const formatWeekday = (iso: string) => WEEKDAY_VI[new Date(`${iso}T00:00:00`).getDay()];
const formatLatency = (ms: number | null) => ms === null ? '—' : ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
const formatCostUsd = (usd: number | null) => usd === null ? '—' : usd < 0.01 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(2)}`;
// Matches the category names classify_llm_error() (src/services/llm.py) assigns —
// an unrecognized key (shouldn't happen, but never crash the page over it) falls back
// to showing the raw category string via the `?? category` in the render below.
const ERROR_CATEGORY_LABELS: Record<string, string> = {
  rate_limit: 'Rate limit (429)',
  timeout: 'Timeout',
  auth: 'Auth (API key)',
  provider_unavailable: 'Provider unavailable',
  provider_error: 'Provider error khác',
  orchestration_loop: 'Agent lặp vượt giới hạn bước',
  circuit_open: 'Bị chặn bởi circuit breaker',
  other: 'Khác (lỗi trong code)',
};

export default function AdminDashboard() {
  const router = useRouter();
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [recentLogs, setRecentLogs] = useState<AgentLog[]>([]);
  const [toolStats, setToolStats] = useState<ToolStat[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      setLoading(true);
      setError('');
      try {
        const [s, logs, tools] = await Promise.all([adminGetStats(), adminListAgentLogs(), adminGetToolStats()]);
        setStats(s);
        setRecentLogs(logs.slice(0, 4));
        setToolStats(tools);
      } catch {
        setError('Không thể tải dữ liệu hệ thống. Vui lòng kiểm tra kết nối tới máy chủ.');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading || !stats) {
    return <div className="p-6 text-center text-slate-400 text-sm">{error || 'Đang tải dữ liệu hệ thống...'}</div>;
  }

  const maxCalls = Math.max(...stats.calls_by_day.map(d => d.calls), 1);

  const statCards: { label: string; value: string; icon: LucideIcon; color: string; delta?: string }[] = [
    { label: 'Tổng người dùng', value: stats.total_users.toLocaleString('vi-VN'), icon: Users, color: 'text-emerald-600' },
    { label: 'Tổng giao dịch', value: stats.total_transactions.toLocaleString('vi-VN'), icon: CreditCard, color: 'text-emerald-600' },
    { label: 'Lần gọi Agent', value: stats.total_agent_calls.toLocaleString('vi-VN'), icon: Bot, color: 'text-violet-600', delta: `+${stats.agent_calls_today} hôm nay` },
    { label: 'Tool success rate', value: `${stats.tool_success_rate}%`, icon: CheckCircle2, color: 'text-emerald-600' },
    { label: 'Latency trung bình', value: formatLatency(stats.avg_latency_ms), icon: Zap, color: 'text-amber-500', delta: `P95: ${formatLatency(stats.latency_p95_ms)} · P99: ${formatLatency(stats.latency_p99_ms)}` },
    { label: 'Error rate (toàn thời gian)', value: `${stats.error_rate}%`, icon: XCircle, color: stats.error_rate > 10 ? 'text-red-600' : 'text-slate-500', delta: 'Tỉ lệ gần đây: xem trang Vận hành' },
    { label: 'Chi phí AI hôm nay', value: formatCostUsd(stats.cost_today_usd), icon: DollarSign, color: 'text-sky-600', delta: `Tổng: ${formatCostUsd(stats.cost_total_usd)}` },
    { label: 'Tỉ lệ phản hồi được đánh giá', value: `${stats.feedback_rate}%`, icon: ThumbsUp, color: 'text-rose-500', delta: `👍 ${stats.feedback_up} · 👎 ${stats.feedback_down}` },
  ];

  return (
    <div className="p-6 space-y-5">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Tổng quan hệ thống</h2>
        <p className="text-sm text-slate-500 mt-0.5">Giám sát hoạt động Finmate • Model: {stats.ai_model_name}</p>
      </div>

      {error && (
        <div className="px-4 py-3 rounded-2xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      {/* Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
        {statCards.map(s => (
          <div key={s.label} className="bg-white rounded-2xl border border-slate-100 p-4 hover-lift transition-fast">
            <div className="flex items-start gap-3">
              <div className={`w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center flex-shrink-0 ${s.color}`}><s.icon className="w-5 h-5" /></div>
              <div className="min-w-0">
                <p className="text-xs text-slate-500 truncate">{s.label}</p>
                <p className={`text-xl font-bold mt-0.5 ${s.color}`}>{s.value}</p>
                {s.delta && <p className="text-xs text-slate-400 mt-0.5">{s.delta}</p>}
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
          <h3 className="text-slate-900 mb-4 font-semibold text-base">Lần gọi Agent theo ngày (7 ngày)</h3>
          <div className="flex items-end gap-2.5 h-[160px]">
            {stats.calls_by_day.map(d => {
              const h = Math.max(4, Math.round((d.calls / maxCalls) * 100));
              return (
                <div key={d.day} className="flex-1 flex flex-col items-center gap-1.5 h-full justify-end">
                  <span className="text-[10px] font-mono text-slate-400">{d.calls}</span>
                  <div className="w-full flex flex-col justify-end rounded-t-md overflow-hidden" style={{ height: `${h}%` }} title={`${d.day}: ${d.calls} lần gọi, ${d.errors} lỗi, ${formatCostUsd(d.cost_usd)}`}>
                    <div className="w-full bg-emerald-500 flex-1" />
                    {d.errors > 0 && <div className="w-full bg-red-500" style={{ height: `${(d.errors / d.calls) * 100}%` }} />}
                  </div>
                  <span className="text-[10px] font-mono text-slate-400">{formatWeekday(d.day)}</span>
                </div>
              );
            })}
          </div>
          <div className="flex gap-4 mt-3 text-xs text-slate-500">
            <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-500" />Thành công</span>
            <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-red-500" />Lỗi</span>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
          <h3 className="text-slate-900 mb-4 font-semibold text-base">Agent Logs gần đây</h3>
          {recentLogs.length === 0 ? (
            <p className="text-sm text-slate-400">Chưa có agent log nào.</p>
          ) : (
            <div className="space-y-2">
              {recentLogs.map(log => (
                <div key={log.id} className="flex items-center gap-3 py-2 border-b border-slate-100 last:border-0">
                  <div className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${log.status === 'success' ? 'bg-emerald-500' : 'bg-red-500'}`} />
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-medium text-slate-900 truncate">{log.request_type}</p>
                    <p className="text-xs text-slate-500 truncate">{log.model}</p>
                  </div>
                  <div className="text-right flex-shrink-0">
                    <p className="text-xs font-mono text-slate-500">{formatLatency(log.latency_ms)}</p>
                    <p className="text-xs text-slate-400">{log.tokens ?? 0} tok</p>
                  </div>
                </div>
              ))}
            </div>
          )}
          <button onClick={() => router.push('/admin/audit')} className="mt-3 text-xs text-emerald-600 font-medium hover:underline">Xem toàn bộ log →</button>
        </div>
      </div>

      {/* Error breakdown */}
      <div className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
        <h3 className="text-slate-900 mb-4 font-semibold text-base">Lỗi Agent hôm nay theo loại</h3>
        {Object.keys(stats.errors_by_category_today).length === 0 ? (
          <p className="text-sm text-slate-400">Không có lỗi nào hôm nay.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {Object.entries(stats.errors_by_category_today).map(([category, count]) => (
              <span
                key={category}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-red-50 border border-red-100 text-xs font-medium text-red-700"
              >
                {ERROR_CATEGORY_LABELS[category] ?? category}
                <span className="font-mono font-bold">{count}</span>
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Tool reliability */}
      <div className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
        <h3 className="text-slate-900 mb-4 font-semibold text-base">Độ tin cậy theo Tool</h3>
        {toolStats.length === 0 ? (
          <p className="text-sm text-slate-400">Chưa có lượt gọi tool nào được ghi nhận.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-400 uppercase tracking-wide">
                  <th className="font-medium pb-2">Tool</th>
                  <th className="font-medium pb-2 text-right">Số lần gọi</th>
                  <th className="font-medium pb-2 text-right">Tỉ lệ thành công</th>
                  <th className="font-medium pb-2 text-right">Latency TB</th>
                </tr>
              </thead>
              <tbody>
                {toolStats.map(t => (
                  <tr key={t.tool_name} className="border-t border-slate-100">
                    <td className="py-2 font-mono text-xs text-slate-800">{t.tool_name}</td>
                    <td className="py-2 text-right font-mono text-slate-600">{t.call_count}</td>
                    <td className={`py-2 text-right font-mono font-semibold ${t.success_rate < 90 ? 'text-red-600' : 'text-emerald-600'}`}>{t.success_rate}%</td>
                    <td className="py-2 text-right font-mono text-slate-600">{formatLatency(Math.round(t.avg_duration_ms))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* System health */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        {[
          {
            label: 'API Status', status: stats.api_status, ok: stats.api_status === 'online',
            desc: stats.api_status === 'online' ? 'Tất cả endpoint hoạt động bình thường' : 'Một dependency (DB/AI) đang gặp sự cố',
          },
          {
            label: 'AI Model', status: stats.ai_model_status, ok: stats.ai_model_status === 'online',
            desc: stats.ai_model_status === 'online'
              ? `${stats.ai_model_name} sẵn sàng`
              : stats.ai_model_status === 'offline'
                ? 'Provider không phản hồi — có thể đang gặp sự cố (kiểm tra live check gần nhất)'
                : 'Chưa cấu hình API key',
          },
          {
            label: 'Circuit Breaker', status: stats.circuit_state, ok: stats.circuit_state === 'closed',
            desc: stats.circuit_state === 'closed'
              ? 'Bình thường — mọi request được gọi thẳng tới provider'
              : stats.circuit_state === 'half_open'
                ? 'Đang thử lại 1 request để kiểm tra provider đã hồi phục chưa'
                : 'Đang chặn request mới — provider lỗi liên tục gần đây, tự thử lại sau ít phút',
          },
          {
            label: 'Database', status: stats.database_status, ok: stats.database_status === 'online',
            desc: stats.database_status === 'online' ? 'Kết nối SQLite/PostgreSQL bình thường' : 'Không kết nối được cơ sở dữ liệu — kiểm tra ngay',
          },
        ].map(s => (
          <div key={s.label} className="bg-white rounded-2xl border border-slate-100 p-4 flex items-start gap-3 hover-lift transition-fast">
            <div className={`w-2 h-2 rounded-full mt-1 flex-shrink-0 animate-pulse ${s.ok ? 'bg-emerald-500' : 'bg-red-500'}`} />
            <div>
              <p className="text-sm font-semibold text-slate-900">{s.label}</p>
              <p className={`text-xs font-mono uppercase tracking-wide ${s.ok ? 'text-emerald-600' : 'text-red-600'}`}>{s.status}</p>
              <p className="text-xs text-slate-400 mt-0.5">{s.desc}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
