"use client";

import { useEffect, useState } from 'react';
import { Bot, Check, Clock, ClipboardList, GitBranch, ShieldAlert, Timer, X } from 'lucide-react';
import { type AdminAuditLog, type AgentLog, type AgentLogDetail, adminGetAgentLogDetail, adminListAgentLogs, adminListAuditLogs } from '@/lib/api';

const formatTime = (iso: string) => {
  const d = new Date(iso);
  return d.toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
};
const maskEmail = (email: string | null) => {
  if (!email) return '—';
  const [user, domain] = email.split('@');
  return `${user.slice(0, 3)}***@${domain}`;
};
const formatLatency = (ms: number | null) => ms === null ? '—' : ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;

export default function AuditLog() {
  const [tab, setTab] = useState<'audit' | 'agent'>('audit');
  const [statusFilter, setStatusFilter] = useState('');
  const [injectionOnly, setInjectionOnly] = useState(false);
  const [auditLogs, setAuditLogs] = useState<AdminAuditLog[]>([]);
  const [agentLogs, setAgentLogs] = useState<AgentLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [trace, setTrace] = useState<AgentLogDetail | null>(null);
  const [traceLoading, setTraceLoading] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      if (tab === 'audit') {
        setAuditLogs(await adminListAuditLogs(statusFilter as 'pending' | 'approved' | 'rejected' | undefined));
      } else {
        setAgentLogs(await adminListAgentLogs(statusFilter as 'success' | 'error' | undefined, injectionOnly || undefined));
      }
    } catch {
      setError('Không thể tải log. Vui lòng kiểm tra kết nối tới máy chủ.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadData(); }, [tab, statusFilter, injectionOnly]); // eslint-disable-line react-hooks/exhaustive-deps

  const openTrace = async (id: number) => {
    setTraceLoading(true);
    setError('');
    try { setTrace(await adminGetAgentLogDetail(id)); }
    catch (e) { setError(e instanceof Error ? e.message : 'Không thể tải trace'); }
    finally { setTraceLoading(false); }
  };

  return (
    <div className="p-6 space-y-4">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Audit Log & Agent Logs</h2>
        <p className="text-sm text-slate-500 mt-0.5">Lịch sử hoạt động hệ thống và AI Agent</p>
      </div>

      {error && (
        <div className="px-4 py-3 rounded-2xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 p-1 bg-slate-100 rounded-lg w-fit border border-slate-100">
        {[{ k: 'audit', label: 'Audit Log', icon: ClipboardList }, { k: 'agent', label: 'Agent Logs', icon: Bot }].map(t => (
          <button key={t.k} onClick={() => { setTab(t.k as 'audit' | 'agent'); setStatusFilter(''); }}
            className={`px-4 py-2 rounded-lg text-sm font-semibold transition-fast flex items-center gap-1.5 ${tab === t.k ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-900'}`}>
            <t.icon className="w-4 h-4" />{t.label}
          </button>
        ))}
      </div>

      {/* Filters */}
      <div className="flex gap-3 flex-wrap">
        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
          {tab === 'audit'
            ? <><option value="">Tất cả</option><option value="pending">Đang chờ</option><option value="approved">Đã phê duyệt</option><option value="rejected">Đã từ chối</option></>
            : <><option value="">Tất cả</option><option value="success">Thành công</option><option value="error">Lỗi</option></>
          }
        </select>
        {tab === 'agent' && (
          <label className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white text-sm text-slate-600 cursor-pointer select-none hover:border-slate-300 transition-fast">
            <input type="checkbox" checked={injectionOnly} onChange={e => setInjectionOnly(e.target.checked)}
              className="accent-red-600" />
            <ShieldAlert className="w-3.5 h-3.5 text-red-500" />
            Chỉ xem nghi prompt injection
          </label>
        )}
      </div>

      {loading ? (
        <div className="py-16 text-center text-slate-400 text-sm">Đang tải log...</div>
      ) : tab === 'audit' ? (
        <div className="bg-white rounded-2xl border border-slate-100 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50">
                  {['Thời gian', 'Đối tượng', 'Actor', 'Hành động', 'Giá trị cũ', 'Giá trị mới', 'Phê duyệt', 'Kết quả'].map(h => (
                    <th key={h} className="text-left py-3 px-4 text-xs font-mono uppercase tracking-wide text-slate-400 whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {auditLogs.length === 0 ? (
                  <tr><td colSpan={8} className="py-10 text-center text-slate-400 text-sm">Chưa có audit log nào.</td></tr>
                ) : auditLogs.map(log => (
                  <tr key={log.id} className="border-b border-slate-100 hover:bg-slate-50 transition-fast">
                    <td className="py-3 px-4 text-xs text-slate-400 font-mono whitespace-nowrap">{formatTime(log.created_at)}</td>
                    <td className="py-3 px-4 text-xs font-mono text-slate-500 whitespace-nowrap">{maskEmail(log.user_email)}</td>
                    <td className="py-3 px-4 text-xs font-mono text-slate-500 whitespace-nowrap">{maskEmail(log.actor_email)}</td>
                    <td className="py-3 px-4 text-sm font-medium text-slate-900 whitespace-nowrap">{log.action}</td>
                    <td className="py-3 px-4 text-xs text-slate-500 font-mono">{log.old_value ?? '—'}</td>
                    <td className="py-3 px-4 text-xs text-slate-900 font-mono">{log.new_value ?? '—'}</td>
                    <td className="py-3 px-4">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-mono uppercase tracking-wide inline-flex items-center gap-1 ${log.approval === 'approved' ? 'bg-emerald-50 text-emerald-700' : log.approval === 'rejected' ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-600'}`}>
                        {log.approval === 'approved' ? <><Check className="w-3 h-3" />Phê duyệt</> : log.approval === 'rejected' ? <><X className="w-3 h-3" />Từ chối</> : <><Clock className="w-3 h-3" />Đang chờ</>}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-mono uppercase tracking-wide ${log.result === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>
                        {log.result === 'success' ? 'Thành công' : log.result === 'cancelled' ? 'Đã hủy' : 'Đang chờ'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-slate-100 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50">
                  {['Thời gian', 'Request ID', 'Loại yêu cầu', 'Model', 'Tool', 'Latency', 'Tokens', 'Chi phí', 'Trạng thái', 'Lỗi', 'Trace'].map(h => (
                    <th key={h} className="text-left py-3 px-4 text-xs font-mono uppercase tracking-wide text-slate-400 whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {agentLogs.length === 0 ? (
                  <tr><td colSpan={11} className="py-10 text-center text-slate-400 text-sm">Chưa có agent log nào.</td></tr>
                ) : agentLogs.map(log => (
                  <tr key={log.id} className={`border-b border-slate-100 hover:bg-slate-50 transition-fast ${log.flagged_injection ? 'bg-red-50/70' : log.status === 'error' ? 'bg-red-50/50' : ''}`}>
                    <td className="py-3 px-4 text-xs text-slate-400 font-mono whitespace-nowrap">{formatTime(log.created_at)}</td>
                    <td className="py-3 px-4 text-xs font-mono text-slate-400 whitespace-nowrap" title={log.request_id ?? ''}>{log.request_id ? log.request_id.slice(0, 8) : '—'}</td>
                    <td className="py-3 px-4 text-sm font-medium text-slate-900 whitespace-nowrap">
                      <span className="flex items-center gap-1.5">
                        {log.flagged_injection && (
                          <span title={log.injection_patterns ?? 'Nghi prompt injection'} className="flex-shrink-0">
                            <ShieldAlert className="w-3.5 h-3.5 text-red-500" />
                          </span>
                        )}
                        {log.request_type}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-mono uppercase tracking-wide">{log.model}</span>
                    </td>
                    <td className="py-3 px-4 text-xs font-mono text-slate-500 max-w-[220px] truncate" title={log.tool_calls ?? ''}>{log.tool_calls ?? '—'}</td>
                    <td className="py-3 px-4 text-xs font-mono text-slate-500">{formatLatency(log.latency_ms)}</td>
                    <td className="py-3 px-4 text-xs font-mono text-slate-500">{(log.tokens ?? 0).toLocaleString('vi-VN')}</td>
                    <td className="py-3 px-4 text-xs font-mono text-slate-500">{log.cost_usd === null ? '—' : log.cost_usd < 0.01 ? `$${log.cost_usd.toFixed(4)}` : `$${log.cost_usd.toFixed(2)}`}</td>
                    <td className="py-3 px-4">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-mono uppercase tracking-wide inline-flex items-center gap-1 ${log.status === 'success' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-600'}`}>
                        {log.status === 'success' ? <><Check className="w-3 h-3" />OK</> : <><X className="w-3 h-3" />Lỗi</>}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-xs text-red-600 font-mono">{log.error_message ?? '—'}</td>
                    <td className="py-3 px-4"><button onClick={() => openTrace(log.id)} disabled={traceLoading} className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:border-emerald-300 hover:text-emerald-700 disabled:opacity-50">Xem</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {trace && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-sm" onMouseDown={() => setTrace(null)}>
          <aside className="h-full w-full max-w-xl overflow-y-auto bg-slate-950 p-6 text-white shadow-2xl" onMouseDown={e => e.stopPropagation()}>
            <div className="flex items-start justify-between gap-4"><div><p className="font-mono text-xs text-emerald-400">TRACE #{trace.id}</p><h3 className="mt-1 text-xl font-semibold">{trace.request_type}</h3><p className="mt-1 font-mono text-xs text-slate-500">{trace.request_id ?? 'Không có request ID'}</p></div><button onClick={() => setTrace(null)} className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white hover-lift-sm transition-fast"><X className="h-5 w-5" /></button></div>
            <div className="mt-6 grid grid-cols-2 gap-3">
              {[['Model', trace.model], ['Prompt', trace.prompt_version ?? 'legacy'], ['Deployment', trace.agent_version ?? 'legacy'], ['User ref', trace.user_ref ?? 'system'], ['Latency', formatLatency(trace.latency_ms)], ['Cost', trace.cost_usd === null ? '—' : `$${trace.cost_usd.toFixed(4)}`]].map(([label, value]) => <div key={label} className="rounded-xl border border-white/10 bg-white/5 p-3"><p className="text-[10px] uppercase tracking-wider text-slate-500">{label}</p><p className="mt-1 break-all font-mono text-xs text-slate-200">{value}</p></div>)}
            </div>
            {trace.flagged_injection && (
              <div className="mt-4 flex items-start gap-2 rounded-xl border border-red-400/30 bg-red-400/10 p-3">
                <ShieldAlert className="h-4 w-4 text-red-400 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-semibold text-red-300">Nghi prompt injection (chỉ ghi nhận, không tự chặn)</p>
                  <p className="mt-1 font-mono text-xs text-red-200/80">{trace.injection_patterns ?? '—'}</p>
                </div>
              </div>
            )}
            <div className="mt-7 flex items-center gap-2"><GitBranch className="h-4 w-4 text-emerald-400" /><h4 className="text-sm font-semibold">Tool timeline</h4></div>
            <div className="mt-3 space-y-3 border-l border-slate-700 pl-5">
              {trace.tool_call_details.length === 0 ? <p className="text-sm text-slate-500">Agent không gọi tool trong trace này.</p> : trace.tool_call_details.map(call => <div key={call.id} className="relative rounded-xl border border-white/10 bg-white/5 p-4"><span className={`absolute -left-[27px] top-5 h-3 w-3 rounded-full border-2 border-slate-950 ${call.success ? 'bg-emerald-400' : 'bg-red-400'}`} /><div className="flex items-center justify-between gap-3"><p className="font-mono text-xs font-semibold text-slate-100">{call.tool_name}</p><span className="flex items-center gap-1 font-mono text-xs text-slate-400"><Timer className="h-3 w-3" />{formatLatency(call.duration_ms)}</span></div>{call.error_message && <p className="mt-2 rounded-lg bg-red-400/10 px-2.5 py-2 font-mono text-xs text-red-300">{call.error_message}</p>}</div>)}
            </div>
            <div className="mt-7 rounded-xl border border-emerald-400/20 bg-emerald-400/5 p-4 text-xs leading-5 text-emerald-200">Trace không chứa raw prompt, câu trả lời hoặc nội dung giao dịch. PII trong error message được che ở backend.</div>
          </aside>
        </div>
      )}
    </div>
  );
}
