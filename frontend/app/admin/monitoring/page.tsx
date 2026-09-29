"use client";

import { useEffect, useState } from 'react';
import { Activity, DollarSign, TrendingUp, UserCheck, UserMinus, Users } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {
  type FeatureUsage, type RevenueMock, type UserMetrics, type UserMetricsGranularity,
  adminGetFeatureUsage, adminGetRevenue, adminGetUserMetrics,
} from '@/lib/api';

const fmtVnd = (n: number) => n.toLocaleString('vi-VN') + 'đ';
const fmtInt = (n: number) => n.toLocaleString('vi-VN');

const WEEKDAY_VI = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
const asDate = (iso: string) => new Date(`${iso}T00:00:00`);
const pad2 = (n: number) => String(n).padStart(2, '0');

// Chart x-axis ticks and tooltip labels read differently per bucket size — a day
// point shows its weekday, a week point shows its start date, a month point shows
// the month name. Each range option below carries its own pair of formatters.
const TICK_LABEL_BY_GRANULARITY: Record<UserMetricsGranularity, { tick: (iso: string) => string; label: (iso: string) => string }> = {
  day: {
    tick: iso => WEEKDAY_VI[asDate(iso).getDay()],
    label: iso => { const d = asDate(iso); return `${WEEKDAY_VI[d.getDay()]}, ${d.toLocaleDateString('vi-VN')}`; },
  },
  week: {
    tick: iso => { const d = asDate(iso); return `${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}`; },
    label: iso => {
      const start = asDate(iso);
      const end = new Date(start);
      end.setDate(end.getDate() + 6);
      const fmt = (d: Date) => `${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}/${d.getFullYear()}`;
      return `Tuần ${fmt(start)} – ${fmt(end)}`;
    },
  },
  month: {
    tick: iso => `Thg ${asDate(iso).getMonth() + 1}`,
    label: iso => { const d = asDate(iso); return `Tháng ${d.getMonth() + 1}/${d.getFullYear()}`; },
  },
};

const RANGE_OPTIONS: { key: string; label: string; granularity: UserMetricsGranularity; periods: number }[] = [
  { key: 'day7', label: '7 ngày qua', granularity: 'day', periods: 7 },
  { key: 'week12', label: '12 tuần qua', granularity: 'week', periods: 12 },
  { key: 'month12', label: '12 tháng qua', granularity: 'month', periods: 12 },
];

export default function AdminMonitoring() {
  const [rangeKey, setRangeKey] = useState(RANGE_OPTIONS[0].key);
  const rangeOption = RANGE_OPTIONS.find(o => o.key === rangeKey) ?? RANGE_OPTIONS[0];
  const [userMetrics, setUserMetrics] = useState<UserMetrics | null>(null);
  const [featureUsage, setFeatureUsage] = useState<FeatureUsage | null>(null);
  const [revenue, setRevenue] = useState<RevenueMock | null>(null);
  const [loading, setLoading] = useState(true);
  const [metricsLoading, setMetricsLoading] = useState(false);
  const [error, setError] = useState('');

  // Feature usage and revenue aren't scoped by the range filter, so only fetch them once —
  // the range filter only needs to re-fetch user-metrics.
  useEffect(() => {
    (async () => {
      setLoading(true);
      setError('');
      try {
        const [fu, rev] = await Promise.all([adminGetFeatureUsage(), adminGetRevenue()]);
        setFeatureUsage(fu);
        setRevenue(rev);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Không thể tải dữ liệu giám sát.');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    (async () => {
      setMetricsLoading(true);
      try {
        setUserMetrics(await adminGetUserMetrics(rangeOption.granularity, rangeOption.periods));
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Không thể tải dữ liệu giám sát.');
      } finally {
        setMetricsLoading(false);
      }
    })();
  }, [rangeOption.granularity, rangeOption.periods]);

  if (loading || !userMetrics || !featureUsage || !revenue) {
    return <div className="p-6 text-center text-slate-400 text-sm">{error || 'Đang tải dữ liệu giám sát...'}</div>;
  }

  const { tick: formatTick, label: formatTooltipLabel } = TICK_LABEL_BY_GRANULARITY[rangeOption.granularity];
  const maxFeatureCount = Math.max(...featureUsage.items.map(i => i.count), 1);
  const maxPeriodRevenue = Math.max(...revenue.by_period.map(p => p.revenue), 1);

  return (
    <div className="p-6 space-y-5">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Giám sát Hệ thống & Người dùng</h2>
        <p className="text-sm text-slate-500 mt-0.5">Sức khỏe hệ thống qua tăng trưởng người dùng, mức dùng tính năng và doanh thu</p>
      </div>

      {error && <div className="px-4 py-3 rounded-2xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>}

      {/* User metrics stat cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Tổng người dùng', value: fmtInt(userMetrics.total_users), icon: Users, color: 'text-slate-700' },
          { label: 'Active 7 ngày', value: fmtInt(userMetrics.active_7d), icon: UserCheck, color: 'text-emerald-600' },
          { label: 'Active 30 ngày', value: fmtInt(userMetrics.active_30d), icon: Activity, color: 'text-sky-600' },
          { label: 'Chưa từng dùng', value: fmtInt(userMetrics.inactive_users), icon: UserMinus, color: 'text-slate-400' },
        ].map(c => (
          <div key={c.label} className="bg-white rounded-2xl border border-slate-100 p-4 hover-lift transition-fast">
            <div className="flex items-start gap-3">
              <div className={`w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center flex-shrink-0 ${c.color}`}><c.icon className="w-5 h-5" /></div>
              <div className="min-w-0">
                <p className="text-xs text-slate-500 truncate">{c.label}</p>
                <p className={`text-xl font-bold mt-0.5 ${c.color}`}>{c.value}</p>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* New vs active users over time */}
      <div className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
        <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
          <h3 className="text-slate-900 font-semibold text-base">Người dùng mới &amp; hoạt động</h3>
          <div className="flex items-center gap-4">
            <div className="flex gap-4 text-xs text-slate-500">
              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-violet-500" />Mới</span>
              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-emerald-500" />Hoạt động</span>
            </div>
            <select value={rangeKey} onChange={e => setRangeKey(e.target.value)}
              className="text-xs px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-700 focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
              {RANGE_OPTIONS.map(o => <option key={o.key} value={o.key}>{o.label}</option>)}
            </select>
          </div>
        </div>
        <div className={`h-[200px] transition-opacity ${metricsLoading ? 'opacity-40' : ''}`}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={userMetrics.daily} margin={{ top: 4, right: 4, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
              <XAxis dataKey="day" tickFormatter={formatTick}
                interval={0} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={32} />
              <Tooltip formatter={(v) => fmtInt(Number(v))} labelFormatter={(iso) => formatTooltipLabel(String(iso))}
                contentStyle={{ borderRadius: 12, border: '1px solid #f1f5f9', fontSize: 12 }} />
              <Line type="monotone" dataKey="new_users" name="Mới" stroke="#8b5cf6" strokeWidth={2} dot={false} activeDot={{ r: 5, strokeWidth: 2, stroke: '#fff' }} />
              <Line type="monotone" dataKey="active_users" name="Hoạt động" stroke="#10b981" strokeWidth={2} dot={false} activeDot={{ r: 5, strokeWidth: 2, stroke: '#fff' }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Feature usage */}
      <div className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
        <h3 className="text-slate-900 mb-1 font-semibold text-base">Tính năng được dùng nhiều nhất</h3>
        <p className="text-xs text-slate-400 mb-4">Đếm thật từ số bản ghi mỗi tính năng tạo ra — dùng làm cơ sở ưu tiên cải thiện.</p>
        <div className="space-y-2.5">
          {featureUsage.items.map(item => (
            <div key={item.feature} className="flex items-center gap-3">
              <span className="text-xs text-slate-600 w-48 flex-shrink-0 truncate">{item.feature}</span>
              <div className="flex-1 h-5 bg-slate-50 rounded-md overflow-hidden">
                <div className="h-full bg-sky-500 rounded-md" style={{ width: `${Math.max(item.count > 0 ? 2 : 0, Math.round((item.count / maxFeatureCount) * 100))}%` }} />
              </div>
              <span className="text-xs font-mono text-slate-500 w-14 text-right flex-shrink-0">{fmtInt(item.count)}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Revenue (mock) */}
      <div className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
        <div className="flex items-center gap-2 mb-1">
          <h3 className="text-slate-900 font-semibold text-base">Doanh thu &amp; gói đăng ký</h3>
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 font-semibold uppercase tracking-wide">Mock</span>
        </div>
        <p className="text-xs text-slate-400 mb-4">App chưa có hệ thống thanh toán thật — số liệu mô phỏng theo tổng số người dùng thật, chỉ để demo bố cục.</p>

        <div className="grid grid-cols-2 gap-4 mb-5">
          <div className="rounded-xl border border-slate-100 p-4 hover-lift transition-fast">
            <div className="flex items-center gap-2 text-slate-400 mb-1"><DollarSign className="w-4 h-4" /><span className="text-xs">Tổng doanh thu (tháng)</span></div>
            <p className="text-xl font-bold text-slate-900">{fmtVnd(revenue.total_revenue)}</p>
          </div>
          <div className="rounded-xl border border-slate-100 p-4 hover-lift transition-fast">
            <div className="flex items-center gap-2 text-slate-400 mb-1"><TrendingUp className="w-4 h-4" /><span className="text-xs">Tổng thuê bao</span></div>
            <p className="text-xl font-bold text-slate-900">{fmtInt(revenue.total_subscriptions)}</p>
          </div>
        </div>

        {/* Revenue trend */}
        <div className="mb-5">
          <p className="text-xs text-slate-500 mb-2">Xu hướng 6 tháng gần nhất</p>
          <div className="flex items-end gap-3 h-[100px]">
            {revenue.by_period.map(p => (
              <div key={p.period} className="flex-1 flex flex-col items-center gap-1.5 h-full justify-end">
                <span className="text-[10px] font-mono text-slate-400">{fmtInt(p.subscriptions)}</span>
                <div className="w-full bg-amber-400 rounded-t-sm" style={{ height: `${Math.max(2, Math.round((p.revenue / maxPeriodRevenue) * 100))}%` }} title={`${p.period}: ${fmtVnd(p.revenue)}`} />
                <span className="text-[10px] font-mono text-slate-400">{p.period.slice(5)}</span>
              </div>
            ))}
          </div>
        </div>

        {/* By plan */}
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-400 uppercase tracking-wide">
                <th className="font-medium pb-2">Gói</th>
                <th className="font-medium pb-2 text-right">Giá/tháng</th>
                <th className="font-medium pb-2 text-right">Thuê bao</th>
                <th className="font-medium pb-2 text-right">Doanh thu</th>
              </tr>
            </thead>
            <tbody>
              {revenue.by_plan.map(p => (
                <tr key={p.plan} className="border-t border-slate-100">
                  <td className="py-2 text-slate-800">{p.plan}</td>
                  <td className="py-2 text-right font-mono text-slate-600">{fmtVnd(p.price)}</td>
                  <td className="py-2 text-right font-mono text-slate-600">{fmtInt(p.subscribers)}</td>
                  <td className="py-2 text-right font-mono text-slate-800 font-semibold">{fmtVnd(p.revenue)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Subscriber list — mock plan/price attached to real user accounts */}
        {revenue.subscribers.length > 0 && (
          <div className="mt-5 pt-5 border-t border-slate-100">
            <p className="text-xs text-slate-500 mb-2">Gắn trên user thật — {revenue.subscribers.length} tài khoản được mô phỏng là đang trả phí</p>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-slate-400 uppercase tracking-wide">
                    <th className="font-medium pb-2">Người dùng</th>
                    <th className="font-medium pb-2">Email</th>
                    <th className="font-medium pb-2">Gói</th>
                    <th className="font-medium pb-2 text-right">Bắt đầu trả phí</th>
                  </tr>
                </thead>
                <tbody>
                  {revenue.subscribers.map(s => (
                    <tr key={s.user_id} className="border-t border-slate-100">
                      <td className="py-2 text-slate-800">{s.full_name}</td>
                      <td className="py-2 text-slate-500 font-mono text-xs">{s.email_masked ?? '—'}</td>
                      <td className="py-2 text-slate-800">{s.plan}</td>
                      <td className="py-2 text-right font-mono text-slate-500">{s.subscribed_since}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
