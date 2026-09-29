"use client";

import { useEffect, useState } from 'react';
import { AlertTriangle, Check, CreditCard, Target, Trash2, Trophy, Users } from 'lucide-react';
import { type DemoDataStatus, adminGetDemoDataStatus, adminResetDemoData, adminSeedDemoData } from '@/lib/api';

export default function DemoData() {
  const [status, setStatus] = useState<DemoDataStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [seeding, setSeeding] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);

  const loadStatus = async () => {
    setLoading(true);
    setError('');
    try {
      setStatus(await adminGetDemoDataStatus());
    } catch {
      setError('Không thể tải trạng thái dữ liệu demo.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadStatus(); }, []);

  const handleSeed = async () => {
    setSeeding(true);
    setError('');
    try {
      await adminSeedDemoData();
      await loadStatus();
    } catch {
      setError('Không thể nạp dữ liệu demo. Vui lòng thử lại.');
    } finally {
      setSeeding(false);
    }
  };

  const handleReset = async () => {
    setResetting(true);
    setError('');
    try {
      await adminResetDemoData();
      await loadStatus();
    } catch {
      setError('Không thể xóa dữ liệu demo. Vui lòng thử lại.');
    } finally {
      setResetting(false);
      setConfirmReset(false);
    }
  };

  return (
    <div className="p-6 space-y-5">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Dữ liệu demo</h2>
        <p className="text-sm text-slate-500 mt-0.5">Quản lý dữ liệu mẫu cho môi trường thử nghiệm</p>
      </div>

      <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-start gap-2">
        <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0" />
        <p className="text-sm text-slate-500">
          <strong className="text-slate-900">Chỉ dùng trong môi trường demo.</strong> Nạp dữ liệu sẽ tạo giao dịch/ngân sách/mục tiêu mẫu cho tài khoản demo. Xóa dữ liệu sẽ xóa vĩnh viễn toàn bộ giao dịch, ngân sách, mục tiêu và log của mọi người dùng.
        </p>
      </div>

      {error && (
        <div className="px-4 py-3 rounded-2xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      {status?.stale && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0" />
          <p className="text-sm text-slate-500">
            <strong className="text-slate-900">Dữ liệu demo chưa có cho tháng này.</strong> Bấm &ldquo;Nạp dữ liệu&rdquo; để bổ sung giao dịch/ngân sách cho tháng hiện tại — dữ liệu các tháng trước vẫn được giữ nguyên.
          </p>
        </div>
      )}

      {loading || !status ? (
        <div className="py-16 text-center text-slate-400 text-sm">Đang tải trạng thái dữ liệu...</div>
      ) : (
        <div className={`bg-white rounded-2xl border p-5 transition-fast hover-lift ${status.seeded ? 'border-emerald-200' : 'border-slate-100'}`}>
          <div className="flex items-start justify-between mb-3">
            <div>
              <h3 className="font-semibold text-slate-900 text-base">Dữ liệu demo cơ bản</h3>
              <p className="text-xs text-slate-500 mt-0.5">Người dùng, danh mục, giao dịch, ngân sách và mục tiêu mẫu</p>
            </div>
            {status.seeded && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-mono uppercase tracking-wide flex-shrink-0 inline-flex items-center gap-1"><Check className="w-3 h-3" />Đã nạp</span>
            )}
          </div>
          <div className="flex gap-3 text-xs text-slate-500 mb-4 flex-wrap">
            <span className="flex items-center gap-1"><Users className="w-3.5 h-3.5" />{status.users} người dùng</span>
            <span className="flex items-center gap-1"><CreditCard className="w-3.5 h-3.5" />{status.transactions} giao dịch</span>
            <span className="flex items-center gap-1"><Target className="w-3.5 h-3.5" />{status.budgets} ngân sách</span>
            <span className="flex items-center gap-1"><Trophy className="w-3.5 h-3.5" />{status.goals} mục tiêu</span>
          </div>
          <button
            onClick={handleSeed}
            disabled={seeding || resetting}
            className={`w-full py-2 rounded-xl text-sm font-semibold transition-fast disabled:opacity-50 ${status.seeded ? 'border border-emerald-200 text-emerald-700 hover:bg-emerald-50' : 'bg-emerald-600 text-white hover:bg-emerald-700'}`}>
            {seeding ? (
              <span className="flex items-center justify-center gap-2">
                <svg className="animate-spin w-3.5 h-3.5" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" className="opacity-25"/><path d="M4 12a8 8 0 018-8V0C5.4 0 0 5.4 0 12h4z" fill="currentColor" className="opacity-75"/></svg>
                Đang nạp...
              </span>
            ) : status.seeded ? (status.stale ? 'Cập nhật dữ liệu tháng này' : 'Đã nạp (nạp lại sau khi xóa)') : 'Nạp dữ liệu'}
          </button>
        </div>
      )}

      <div className="bg-white rounded-2xl border border-slate-100 p-5 hover-lift transition-fast">
        <h3 className="font-semibold text-slate-900 text-base mb-3">Thao tác khác</h3>
        <div className="flex gap-3 flex-wrap">
          <button onClick={() => setConfirmReset(true)} disabled={resetting || seeding} className="flex items-center gap-2 px-4 py-2 rounded-xl border border-red-200 text-sm font-semibold text-red-600 hover:bg-red-50 transition-fast disabled:opacity-50">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/></svg>
            Xóa toàn bộ dữ liệu demo
          </button>
        </div>
      </div>

      {confirmReset && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
          <div className="bg-white rounded-2xl w-full max-w-sm border border-slate-100 shadow-xl p-6 text-center">
            <div className="w-12 h-12 rounded-full bg-red-50 flex items-center justify-center mx-auto mb-4"><Trash2 className="w-6 h-6 text-red-500" /></div>
            <h3 className="font-semibold text-lg text-slate-900 mb-2">Xóa toàn bộ dữ liệu demo?</h3>
            <p className="text-sm text-slate-500 mb-5">Hành động này không thể hoàn tác. Tất cả giao dịch, ngân sách, mục tiêu và log sẽ bị xóa vĩnh viễn.</p>
            <div className="flex gap-3">
              <button onClick={() => setConfirmReset(false)} disabled={resetting} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast disabled:opacity-50">Hủy</button>
              <button onClick={handleReset} disabled={resetting} className="flex-1 py-2.5 rounded-xl bg-red-500 text-white text-sm font-semibold hover:bg-red-600 transition-fast disabled:opacity-50">
                {resetting ? 'Đang xóa...' : 'Xóa'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
