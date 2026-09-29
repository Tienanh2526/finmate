"use client";

import { useEffect, useState } from 'react';
import { Lock, Unlock } from 'lucide-react';
import {
  type AdminRole, type AdminUser, type SubscriptionTier,
  adminListUsers, adminUpdateUserAccess, adminUpdateUserStatus, adminUpdateUserSubscription,
} from '@/lib/api';

const TIER_LABEL: Record<SubscriptionTier, string> = { free: 'Free', plus: 'Plus', pro: 'Pro' };
const TIER_SELECT_CLASS: Record<SubscriptionTier, string> = {
  free: 'bg-slate-100 text-slate-600',
  plus: 'bg-emerald-100 text-emerald-700',
  pro: 'bg-violet-100 text-violet-700',
};

const formatDate = (iso: string) => {
  const [datePart] = iso.split('T');
  const [y, m, d] = datePart.split('-');
  return `${d}/${m}/${y}`;
};

function ConfirmModal({ action, name, onClose, onConfirm }: { action: 'lock' | 'unlock'; name: string; onClose: () => void; onConfirm: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl w-full max-w-sm border border-slate-100 shadow-xl p-6 text-center">
        <div className={`w-12 h-12 rounded-full flex items-center justify-center mx-auto mb-4 ${action === 'lock' ? 'bg-red-50' : 'bg-emerald-50'}`}>
          {action === 'lock' ? <Lock className="w-6 h-6 text-red-500" /> : <Unlock className="w-6 h-6 text-emerald-600" />}
        </div>
        <h3 className="font-semibold text-lg text-slate-900 mb-2">
          {action === 'lock' ? 'Khóa tài khoản?' : 'Mở khóa tài khoản?'}
        </h3>
        <p className="text-sm text-slate-500 mb-5">
          {action === 'lock'
            ? `Tài khoản "${name}" sẽ bị khóa và không thể đăng nhập.`
            : `Tài khoản "${name}" sẽ được mở khóa.`}
        </p>
        <div className="flex gap-3">
          <button onClick={onClose} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Hủy</button>
          <button onClick={onConfirm} className={`flex-1 py-2.5 rounded-xl text-sm font-semibold transition-fast ${action === 'lock' ? 'bg-red-500 text-white hover:bg-red-600' : 'bg-emerald-600 text-white hover:bg-emerald-700'}`}>
            {action === 'lock' ? 'Khóa' : 'Mở khóa'}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function Accounts() {
  const [accounts, setAccounts] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [modal, setModal] = useState<{ id: number; action: 'lock' | 'unlock'; name: string } | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      setAccounts(await adminListUsers());
    } catch {
      setError('Không thể tải danh sách tài khoản. Vui lòng kiểm tra kết nối tới máy chủ.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadData(); }, []);

  const filtered = accounts.filter(a =>
    (!search || a.full_name.toLowerCase().includes(search.toLowerCase()) || (a.email ?? '').toLowerCase().includes(search.toLowerCase())) &&
    (!statusFilter || a.status === statusFilter)
  );

  const handleConfirm = async () => {
    if (!modal) return;
    try {
      const updated = await adminUpdateUserStatus(modal.id, modal.action === 'lock' ? 'locked' : 'active');
      setAccounts(a => a.map(acc => acc.id === updated.id ? updated : acc));
    } catch {
      setError('Không thể cập nhật trạng thái tài khoản. Vui lòng thử lại.');
    } finally {
      setModal(null);
    }
  };

  const handleAccessChange = async (account: AdminUser, value: string) => {
    const role = value === 'user' ? 'user' : 'admin';
    const adminRole = value === 'user' ? null : value as AdminRole;
    setError('');
    try {
      const updated = await adminUpdateUserAccess(account.id, role, adminRole);
      setAccounts(current => current.map(item => item.id === updated.id ? updated : item));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể cập nhật quyền tài khoản.');
    }
  };

  const handleTierChange = async (account: AdminUser, tier: SubscriptionTier) => {
    setError('');
    try {
      await adminUpdateUserSubscription(account.id, tier);
      // Also clears pending_upgrade_request_tier locally — granting any tier resolves
      // whatever the user was asking for (see PUT .../subscription's backend docstring).
      setAccounts(current => current.map(item => item.id === account.id ? { ...item, tier, pending_upgrade_request_tier: null } : item));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Không thể cập nhật gói.');
    }
  };

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Quản lý tài khoản</h2>
          <p className="text-sm text-slate-500 mt-0.5">{filtered.length} tài khoản</p>
        </div>
      </div>

      {error && (
        <div className="px-4 py-3 rounded-2xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      <div className="flex gap-3 flex-wrap">
        <input type="text" placeholder="Tìm tên hoặc email..." value={search} onChange={e => setSearch(e.target.value)}
          className="flex-1 min-w-48 px-4 py-2 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
          <option value="">Tất cả trạng thái</option>
          <option value="active">Hoạt động</option>
          <option value="locked">Đã khóa</option>
        </select>
      </div>

      <div className="bg-white rounded-2xl border border-slate-100 overflow-hidden">
        {loading ? (
          <div className="py-16 text-center text-slate-400 text-sm">Đang tải tài khoản...</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50">
                  {['Họ tên', 'Email', 'Vai trò', 'Gói', 'Trạng thái', 'Ngày đăng ký', 'Thao tác'].map(h => (
                    <th key={h} className="text-left py-3 px-4 text-xs font-mono uppercase tracking-wide text-slate-400">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.map(acc => (
                  <tr key={acc.id} className="border-b border-slate-100 hover:bg-slate-50 transition-fast">
                    <td className="py-3.5 px-4">
                      <div className="flex items-center gap-2.5">
                        <div className={`w-8 h-8 rounded-full flex items-center justify-center text-white text-xs font-bold flex-shrink-0 ${acc.role === 'admin' ? 'bg-red-500' : 'bg-emerald-600'}`}>
                          {acc.full_name[0]}
                        </div>
                        <span className="font-medium text-slate-900">{acc.full_name}</span>
                      </div>
                    </td>
                    <td className="py-3.5 px-4 text-slate-500 text-xs font-mono">{acc.email ?? 'Chưa có email'}</td>
                    <td className="py-3.5 px-4">
                      <select value={acc.role === 'admin' ? (acc.admin_role ?? 'super_admin') : 'user'} onChange={e => handleAccessChange(acc, e.target.value)} className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-medium text-slate-700 outline-none focus:border-emerald-500">
                        <option value="user">User</option>
                        <option value="super_admin">Super Admin</option>
                        <option value="reviewer">Reviewer</option>
                        <option value="read_only">Read-only</option>
                      </select>
                    </td>
                    <td className="py-3.5 px-4">
                      <div className="flex items-center gap-2">
                        <select value={acc.tier} onChange={e => handleTierChange(acc, e.target.value as SubscriptionTier)}
                          className={`rounded-lg border-0 px-2 py-1.5 text-xs font-bold outline-none focus:ring-2 focus:ring-emerald-500/40 ${TIER_SELECT_CLASS[acc.tier]}`}>
                          <option value="free">Free</option>
                          <option value="plus">Plus</option>
                          <option value="pro">Pro</option>
                        </select>
                        {acc.pending_upgrade_request_tier && (
                          <span title={`Đã yêu cầu nâng cấp lên ${TIER_LABEL[acc.pending_upgrade_request_tier]}`}
                            className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 whitespace-nowrap">
                            🔔 muốn {TIER_LABEL[acc.pending_upgrade_request_tier]}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-mono uppercase tracking-wide ${acc.status === 'active' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>
                        {acc.status === 'active' ? '● Hoạt động' : '○ Đã khóa'}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-xs text-slate-400">{formatDate(acc.created_at)}</td>
                    <td className="py-3.5 px-4">
                      {acc.role !== 'admin' && (
                        <button
                          onClick={() => setModal({ id: acc.id, action: acc.status === 'active' ? 'lock' : 'unlock', name: acc.full_name })}
                          className={`text-xs px-3 py-1.5 rounded-xl font-medium transition-fast inline-flex items-center gap-1 ${acc.status === 'active' ? 'bg-red-50 text-red-600 hover:bg-red-100' : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'}`}>
                          {acc.status === 'active' ? <><Lock className="w-3 h-3" />Khóa</> : <><Unlock className="w-3 h-3" />Mở khóa</>}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {modal && <ConfirmModal action={modal.action} name={modal.name} onClose={() => setModal(null)} onConfirm={handleConfirm} />}
    </div>
  );
}
