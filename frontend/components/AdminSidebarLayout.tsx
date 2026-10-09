"use client";

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Menu, X } from 'lucide-react';
import type { AdminRole } from '@/lib/api';
import { BackToTop } from './BackToTop';

interface Props {
  adminRole: AdminRole | null;
  logout: () => void;
  children: ReactNode;
}

const ALL_ADMIN_ROLES: AdminRole[] = ['super_admin', 'reviewer', 'read_only'];
const navItems = [
  { href: '/admin/dashboard', label: 'Tổng quan hệ thống', icon: <HomeIcon />, roles: ALL_ADMIN_ROLES },
  { href: '/admin/monitoring', label: 'Giám sát Người dùng', icon: <TrendUpIcon />, roles: ALL_ADMIN_ROLES },
  { href: '/admin/ai-oversight', label: 'Giám sát AI', icon: <ShieldIcon />, roles: ALL_ADMIN_ROLES },
  { href: '/admin/review-queue', label: 'Hàng đợi duyệt', icon: <ReviewIcon />, roles: ALL_ADMIN_ROLES },
  { href: '/admin/ops', label: 'Vận hành & cảnh báo', icon: <PulseIcon />, roles: ALL_ADMIN_ROLES },
  { href: '/admin/accounts', label: 'Tài khoản & quyền', icon: <UsersIcon />, roles: ['super_admin'] as AdminRole[] },
  { href: '/admin/demo-data', label: 'Dữ liệu demo', icon: <DatabaseIcon />, roles: ['super_admin'] as AdminRole[] },
  { href: '/admin/audit', label: 'Audit & Traces', icon: <LogIcon />, roles: ALL_ADMIN_ROLES },
] as const;

export default function AdminSidebarLayout({ adminRole, logout, children }: Props) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const effectiveRole = adminRole ?? 'super_admin';
  const roleLabel = effectiveRole === 'super_admin' ? 'Super Admin' : effectiveRole === 'reviewer' ? 'Reviewer' : 'Read-only';

  useEffect(() => { setMobileOpen(false); }, [pathname]);

  return (
    <div className="flex h-screen overflow-hidden" style={{ background: '#0f172a' }}>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 bg-black/40 lg:hidden" onClick={() => setMobileOpen(false)} />
      )}

      {/* Sidebar — off-canvas drawer below lg, static sidebar at lg+ */}
      <aside className={`w-64 lg:w-60 flex flex-col flex-shrink-0 fixed inset-y-0 left-0 z-50 transform transition-transform duration-200 lg:static lg:translate-x-0 ${mobileOpen ? 'translate-x-0' : '-translate-x-full'}`} style={{ background: '#1e293b' }}>
        <div className="p-5 border-b flex items-center justify-between" style={{ borderColor: '#334155' }}>
          <div className="flex items-center gap-2.5 min-w-0">
            <img src="/logo.png" alt="Finmate" className="w-8 h-8 rounded-lg object-cover flex-shrink-0" />
            <div className="min-w-0">
              <span className="font-bold text-base text-white truncate block">Finmate</span>
              <div className="text-xs truncate" style={{ color: '#64748b' }}>Bảng điều khiển Admin</div>
            </div>
          </div>
          <button onClick={() => setMobileOpen(false)} aria-label="Đóng menu"
            className="flex lg:hidden w-8 h-8 rounded-lg items-center justify-center text-slate-400 hover:text-white hover:bg-white/10 transition-colors flex-shrink-0">
            <X className="w-[18px] h-[18px]" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-0.5 overflow-y-auto sidebar-scroll">
          {navItems.filter(item => item.roles.includes(effectiveRole)).map(item => {
            const active = pathname === item.href;
            return (
              <Link key={item.href} href={item.href}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${active ? 'text-emerald-400 bg-emerald-900/30' : 'text-slate-400 hover:text-slate-200 hover:bg-white/5'}`}>
                <span className={active ? 'text-emerald-400' : 'text-slate-500'}>{item.icon}</span>
                <span className="flex-1 text-left">{item.label}</span>
                {active && <div className="w-1 h-4 rounded-full bg-emerald-500" />}
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t" style={{ borderColor: '#334155' }}>
          <button onClick={logout}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium text-red-400 hover:bg-red-900/20 transition-all">
            <LogoutIcon />
            <span>Đăng xuất</span>
          </button>
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 flex flex-col overflow-hidden bg-slate-50 min-w-0">
        <header className="bg-white border-b border-slate-100 px-4 sm:px-6 py-3.5 flex items-center justify-between gap-3 flex-shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <button onClick={() => setMobileOpen(true)} aria-label="Mở menu"
              className="flex lg:hidden w-9 h-9 rounded-lg items-center justify-center text-slate-500 hover:bg-slate-100 transition-colors flex-shrink-0">
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <h2 className="font-semibold text-slate-900 truncate">Quản trị hệ thống</h2>
              <p className="text-xs text-slate-400 mt-0.5 hidden sm:block">Finmate Admin Portal</p>
            </div>
          </div>
          <div className="flex items-center gap-3 flex-shrink-0">
            <div className="px-2.5 py-1 rounded-lg bg-red-100 text-red-700 text-xs font-semibold whitespace-nowrap">{roleLabel}</div>
            <div className="hidden sm:flex items-center gap-2 pl-2 border-l border-slate-100">
              <div className="w-8 h-8 rounded-full flex items-center justify-center text-white text-sm font-bold" style={{ background: '#ef4444' }}>A</div>
              <div className="hidden md:block">
                <div className="text-xs font-semibold text-slate-900">Admin</div>
                <div className="text-xs text-slate-400">Quản trị viên</div>
              </div>
            </div>
          </div>
        </header>
        <div ref={scrollRef} className="flex-1 overflow-y-auto overflow-x-hidden pb-6">
          {children}
        </div>
      </main>

      <BackToTop containerRef={scrollRef} />
    </div>
  );
}

function HomeIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>; }
function UsersIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 00-3-3.87"/><path d="M16 3.13a4 4 0 010 7.75"/></svg>; }
function ShieldIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="M9 12l2 2 4-4"/></svg>; }
function TrendUpIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="23,6 13.5,15.5 8.5,10.5 1,18"/><polyline points="17,6 23,6 23,12"/></svg>; }
function ReviewIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11"/></svg>; }
function PulseIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg>; }
function LogIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14,2 14,8 20,8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10,9 9,9 8,9"/></svg>; }
function DatabaseIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>; }
function LogoutIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4"/><polyline points="16,17 21,12 16,7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>; }
