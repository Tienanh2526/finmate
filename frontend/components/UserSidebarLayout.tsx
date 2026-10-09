"use client";

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useEffect, useRef, useState, type Dispatch, type ReactNode, type SetStateAction } from 'react';
import { MessageCircle, MoreHorizontal, PanelLeft } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import {
  type Notification, type Subscription,
  PLANS_MODAL_EVENT, getSubscription, listNotifications, markAllNotificationsRead, markNotificationRead,
} from '@/lib/api';
import { askFinmateAi } from '@/lib/chatHandoff';
import { BackToTop } from './BackToTop';
import { PlansModal } from './PlansModal';

interface Props {
  logout: () => void;
  children: ReactNode;
}

// Matches settings/page.tsx's TIER_LABEL/TIER_BADGE_CLASS — kept in sync by hand since
// each is a two-line const, not worth a shared import for.
const TIER_LABEL: Record<Subscription['tier'], string> = { free: 'Free', plus: 'Plus', pro: 'Pro' };
const TIER_BADGE_CLASS: Record<Subscription['tier'], string> = {
  free: 'bg-slate-100 text-slate-600',
  plus: 'bg-emerald-100 text-emerald-700',
  pro: 'bg-violet-100 text-violet-700',
};

const navItems = [
  { href: '/user/dashboard', label: 'Tổng quan', icon: <HomeIcon /> },
  { href: '/user/transactions', label: 'Giao dịch', icon: <TxIcon /> },
  { href: '/user/budget', label: 'Ngân sách', icon: <BudgetIcon /> },
  { href: '/user/reports', label: 'Báo cáo', icon: <ChartIcon /> },
  { href: '/user/goals', label: 'Mục tiêu', icon: <GoalIcon /> },
  { href: '/user/wallet', label: 'Ví điện tử', icon: <WalletNavIcon /> },
  { href: '/user/ai-chat', label: 'Finmate AI', icon: <AiIcon />, badge: 'AI', highlight: true },
  { href: '/user/usage', label: 'Mức sử dụng', icon: <UsageIcon /> },
  { href: '/user/settings', label: 'Cài đặt', icon: <SettingsIcon /> },
] as const;

const secondaryItems = [
  { href: '/user/getting-started', label: 'Bắt đầu', icon: <StartIcon /> },
  { href: '/user/ocr', label: 'OCR Hóa đơn', icon: <OcrIcon /> },
] as const;

// Bottom tab bar (mobile, below lg): the 4 highest-traffic destinations get a
// permanent slot, everything else (the rest of navItems + secondaryItems) lives
// behind "Thêm" in a bottom sheet — mirrors the reviewed mobile mockup 1:1.
const mobileTabItems = [
  { href: '/user/dashboard', label: 'Tổng quan', icon: <HomeIcon /> },
  { href: '/user/transactions', label: 'Giao dịch', icon: <TxIcon /> },
  { href: '/user/ai-chat', label: 'Finmate AI', icon: <AiIcon />, center: true },
  { href: '/user/wallet', label: 'Ví', icon: <WalletNavIcon /> },
] as const;

const moreSheetItems = [
  { href: '/user/budget', label: 'Ngân sách', icon: <BudgetIcon /> },
  { href: '/user/reports', label: 'Báo cáo', icon: <ChartIcon /> },
  { href: '/user/goals', label: 'Mục tiêu', icon: <GoalIcon /> },
  { href: '/user/usage', label: 'Mức sử dụng', icon: <UsageIcon /> },
  { href: '/user/settings', label: 'Cài đặt', icon: <SettingsIcon /> },
  { href: '/user/getting-started', label: 'Bắt đầu', icon: <StartIcon /> },
  { href: '/user/ocr', label: 'OCR Hóa đơn', icon: <OcrIcon /> },
] as const;

const POLL_MS = 30_000;

const timeAgo = (iso: string) => {
  const diffMs = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diffMs / 60_000);
  if (mins < 1) return 'vừa xong';
  if (mins < 60) return `${mins} phút trước`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} giờ trước`;
  return `${Math.floor(hours / 24)} ngày trước`;
};

const NOTIF_REF_HREF: Record<string, string> = {
  budget: '/user/budget',
  overall_budget: '/user/budget',
  goal: '/user/goals',
  spending_pattern: '/user/reports',
  payday_spending_spike: '/user/reports',
  small_purchase_streak: '/user/reports',
};

function useNotificationsWithToasts() {
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [toasts, setToasts] = useState<Notification[]>([]);
  // null until the first poll resolves, so that first batch never toasts — only
  // notifications that show up on a LATER poll count as "just happened".
  const seenIds = useRef<Set<number> | null>(null);

  const load = () => {
    listNotifications().then(list => {
      if (seenIds.current === null) {
        seenIds.current = new Set(list.map(n => n.id));
      } else {
        const fresh = list.filter(n => !n.read_at && !seenIds.current!.has(n.id));
        if (fresh.length > 0) setToasts(t => [...t, ...fresh]);
        list.forEach(n => seenIds.current!.add(n.id));
      }
      setNotifications(list);
    }).catch(() => {});
  };

  useEffect(() => {
    load();
    const interval = setInterval(load, POLL_MS);
    return () => clearInterval(interval);
  }, []);

  const dismissToast = (id: number) => setToasts(t => t.filter(n => n.id !== id));

  return { notifications, setNotifications, toasts, dismissToast };
}

function NotificationBell({
  notifications,
  setNotifications,
}: {
  notifications: Notification[];
  setNotifications: Dispatch<SetStateAction<Notification[]>>;
}) {
  const [open, setOpen] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);
  const router = useRouter();

  useEffect(() => {
    if (!open) return;
    const onClickOutside = (e: MouseEvent) => {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onClickOutside);
    return () => document.removeEventListener('mousedown', onClickOutside);
  }, [open]);

  const unreadCount = notifications.filter(n => !n.read_at).length;

  const handleMarkRead = async (n: Notification) => {
    if (n.read_at) return;
    setNotifications(list => list.map(x => x.id === n.id ? { ...x, read_at: new Date().toISOString() } : x));
    try { await markNotificationRead(n.id); } catch { listNotifications().then(setNotifications).catch(() => {}); }
  };

  const handleMarkAllRead = async () => {
    setNotifications(list => list.map(x => ({ ...x, read_at: x.read_at ?? new Date().toISOString() })));
    try { await markAllNotificationsRead(); } catch { listNotifications().then(setNotifications).catch(() => {}); }
  };

  return (
    <div className="relative" ref={panelRef}>
      <button onClick={() => setOpen(v => !v)}
        className="relative w-9 h-9 rounded-xl bg-slate-50 hover:bg-slate-100 flex items-center justify-center transition-colors">
        <BellIcon />
        {unreadCount > 0 && <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-red-500" />}
      </button>

      {open && (
        <div className="absolute right-0 top-full mt-2 w-80 max-h-96 overflow-y-auto bg-white rounded-xl border border-slate-100 shadow-lg z-30">
          <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100">
            <span className="text-sm font-semibold text-slate-900">Thông báo</span>
            {unreadCount > 0 && (
              <button onClick={handleMarkAllRead} className="text-xs text-rhythm-900 font-medium hover:underline">
                Đánh dấu tất cả đã đọc
              </button>
            )}
          </div>
          {notifications.length === 0 ? (
            <p className="px-4 py-8 text-center text-sm text-slate-400">Không có thông báo nào.</p>
          ) : (
            <div className="divide-y divide-slate-50">
              {notifications.map(n => (
                <div key={n.id} className={`px-4 py-3 transition-colors ${!n.read_at ? 'bg-rhythm-50/70' : ''}`}>
                  <div className="flex items-start gap-2.5">
                    <span className={`mt-1 w-1.5 h-1.5 rounded-full flex-shrink-0 ${
                      n.severity === 'danger' ? 'bg-red-500' : n.severity === 'warning' ? 'bg-amber-500' : 'bg-blue-500'
                    }`} />
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-semibold text-slate-900">{n.title}</p>
                      <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">{n.body}</p>
                      <p className="text-[11px] text-slate-400 mt-1">{timeAgo(n.created_at)}</p>
                      <div className="mt-2 flex items-center gap-2 flex-wrap">
                        <button
                          onClick={() => { handleMarkRead(n); setOpen(false); askFinmateAi(router, `${n.title}: ${n.body} Bạn giúp tôi xử lý việc này được không?`); }}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold text-white bg-gradient-to-r from-emerald-500 to-emerald-600 shadow-sm shadow-emerald-500/30 hover:shadow-md hover:shadow-emerald-500/40 hover:from-emerald-500 hover:to-emerald-700 transition-all">
                          <MessageCircle className="w-3 h-3" /> Hỏi Finmate AI
                        </button>
                        <Link href={NOTIF_REF_HREF[n.ref_type] ?? '#'} onClick={() => { handleMarkRead(n); setOpen(false); }}
                          className="text-[11px] font-semibold text-rhythm-900 hover:underline">
                          Xem chi tiết
                        </Link>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

const SIDEBAR_COLLAPSED_KEY = 'finmate-sidebar-collapsed';

function ToastItem({ notification, onDismiss }: { notification: Notification; onDismiss: () => void }) {
  const [shown, setShown] = useState(false);

  useEffect(() => {
    const raf = requestAnimationFrame(() => setShown(true));
    const timer = setTimeout(onDismiss, 6000);
    return () => { cancelAnimationFrame(raf); clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <Link href={NOTIF_REF_HREF[notification.ref_type] ?? '#'} onClick={onDismiss}
      className={`flex items-start gap-2.5 bg-white rounded-xl border border-slate-100 shadow-lg px-4 py-3 transition-all duration-300 hover:bg-slate-50 hover-lift ${shown ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-2'}`}>
      <span className={`mt-1 w-1.5 h-1.5 rounded-full flex-shrink-0 ${
        notification.severity === 'danger' ? 'bg-red-500' : notification.severity === 'warning' ? 'bg-amber-500' : 'bg-blue-500'
      }`} />
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold text-slate-900">{notification.title}</p>
        <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">{notification.body}</p>
      </div>
      <button onClick={(e) => { e.preventDefault(); e.stopPropagation(); onDismiss(); }}
        className="text-slate-300 hover:text-slate-500 flex-shrink-0" aria-label="Đóng thông báo">
        <XIcon />
      </button>
    </Link>
  );
}

function ToastStack({ toasts, onDismiss }: { toasts: Notification[]; onDismiss: (id: number) => void }) {
  if (toasts.length === 0) return null;
  return (
    <div className="fixed bottom-4 right-4 z-40 flex flex-col gap-2 w-80 max-w-[calc(100vw-2rem)]">
      {toasts.map(n => (
        <ToastItem key={n.id} notification={n} onDismiss={() => onDismiss(n.id)} />
      ))}
    </div>
  );
}

export default function UserSidebarLayout({ logout, children }: Props) {
  const pathname = usePathname();
  const { fullName } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const { notifications, setNotifications, toasts, dismissToast } = useNotificationsWithToasts();
  const scrollRef = useRef<HTMLDivElement>(null);
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [plansModalOpen, setPlansModalOpen] = useState(false);

  useEffect(() => {
    setCollapsed(localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1');
    getSubscription().then(setSubscription).catch(() => {});
  }, []);

  // Settings' self-service plan switch (requestSubscriptionUpgrade) applies instantly
  // but lives in a separate component tree with its own subscription state — refetch
  // ours too so this tier badge doesn't keep showing the plan the user just left.
  useEffect(() => {
    const onSubscriptionChanged = () => { getSubscription().then(setSubscription).catch(() => {}); };
    window.addEventListener('subscription-changed', onSubscriptionChanged);
    return () => window.removeEventListener('subscription-changed', onSubscriptionChanged);
  }, []);

  // PlansModal lives here (once, overlaying the whole shell) — Settings' "Đổi gói"
  // button has no direct handle on this state, so it opens the modal through this event.
  useEffect(() => {
    const onOpenPlans = () => setPlansModalOpen(true);
    window.addEventListener(PLANS_MODAL_EVENT, onOpenPlans);
    return () => window.removeEventListener(PLANS_MODAL_EVENT, onOpenPlans);
  }, []);

  // Close the "more" sheet whenever the route changes (link click, back button, ...).
  useEffect(() => { setMoreOpen(false); }, [pathname]);

  const toggleCollapsed = () => {
    setCollapsed(prev => {
      const next = !prev;
      localStorage.setItem(SIDEBAR_COLLAPSED_KEY, next ? '1' : '0');
      return next;
    });
  };

  return (
    // h-dvh, not h-screen: iOS Safari's 100vh is sized to the toolbar-collapsed viewport
    // even while the address bar/bottom toolbar is showing, so h-screen made this shell
    // taller than what was actually visible — the fixed bottom tab bar and the chat
    // input above it would shift as Safari's chrome showed/hid on scroll. 100dvh tracks
    // the real visible viewport instead.
    <div className="flex h-dvh bg-slate-50 overflow-hidden font-rhythm">
      {/* Sidebar — desktop only (lg+); below lg, navigation moves to the bottom tab bar */}
      <aside className={`hidden lg:flex flex-col bg-white border-r border-slate-100 flex-shrink-0 lg:static lg:transition-[width] ${collapsed ? 'lg:w-[72px]' : 'lg:w-60'}`}>
        <div className={`flex items-center border-b border-slate-100 h-16 ${collapsed ? 'justify-center px-0' : 'justify-between px-4'}`}>
          {!collapsed && (
            <div className="flex items-center gap-2.5 min-w-0">
              <img src="/logo.png" alt="Finmate" className="w-8 h-8 rounded-lg flex-shrink-0 object-cover" />
              <div className="min-w-0">
                <span className="font-bold text-base text-slate-900 truncate block">Finmate</span>
                <div className="text-xs text-slate-400 truncate">Tài khoản cá nhân</div>
              </div>
            </div>
          )}
          <button onClick={toggleCollapsed} title={collapsed ? 'Mở rộng menu' : 'Thu gọn menu'}
            className="flex w-9 h-9 rounded-lg items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors flex-shrink-0">
            <PanelLeft className="w-[18px] h-[18px]" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-0.5 overflow-y-auto sidebar-scroll">
          {navItems.map(item => {
            const active = pathname === item.href;
            const isHighlight = 'highlight' in item && item.highlight;

            if (isHighlight) {
              return (
                <Link key={item.href} href={item.href} title={collapsed ? item.label : undefined}
                  className={`w-full flex items-center rounded-xl text-sm font-semibold text-white bg-gradient-to-r from-emerald-500 to-emerald-600 shadow-md shadow-emerald-500/30 hover:shadow-lg hover:shadow-emerald-500/40 hover:from-emerald-500 hover:to-emerald-700 transition-all my-1 ${active ? 'ring-2 ring-emerald-300 ring-offset-2 ring-offset-white' : ''} ${collapsed ? 'lg:justify-center lg:px-0 lg:py-2.5 gap-3 px-3 py-2.5' : 'gap-3 px-3 py-2.5'}`}>
                  <span className="text-white">{item.icon}</span>
                  <span className={`flex-1 text-left ${collapsed ? 'lg:hidden' : ''}`}>{item.label}</span>
                  {'badge' in item && item.badge && (
                    <span className={`text-[10px] px-1.5 py-0.5 rounded-md font-bold text-emerald-700 bg-white ${collapsed ? 'lg:hidden' : ''}`}>{item.badge}</span>
                  )}
                </Link>
              );
            }

            return (
              <Link key={item.href} href={item.href} title={collapsed ? item.label : undefined}
                className={`w-full flex items-center rounded-xl text-sm font-medium transition-all ${collapsed ? 'lg:justify-center lg:px-0 lg:py-2.5 gap-3 px-3 py-2.5' : 'gap-3 px-3 py-2.5'} ${active ? 'text-rhythm-900 bg-rhythm-50' : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'}`}>
                <span className={active ? 'text-rhythm-400' : 'text-slate-400'}>{item.icon}</span>
                <span className={`flex-1 text-left ${collapsed ? 'lg:hidden' : ''}`}>{item.label}</span>
                {active && <div className={`w-1 h-4 rounded-full bg-rhythm-400 -mr-0.5 ${collapsed ? 'lg:hidden' : ''}`} />}
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-100 space-y-0.5">
          {secondaryItems.map(item => {
            const active = pathname === item.href;
            return (
              <Link key={item.href} href={item.href} title={collapsed ? item.label : undefined}
                className={`w-full flex items-center rounded-xl text-sm font-medium transition-all ${collapsed ? 'lg:justify-center lg:px-0 lg:py-2.5 gap-3 px-3 py-2.5' : 'gap-3 px-3 py-2.5'} ${active ? 'text-violet-700 bg-violet-50' : 'text-slate-600 hover:bg-slate-50'}`}>
                <span className="text-slate-400">{item.icon}</span>
                <span className={`flex-1 text-left ${collapsed ? 'lg:hidden' : ''}`}>{item.label}</span>
              </Link>
            );
          })}
          <button onClick={logout} title={collapsed ? 'Đăng xuất' : undefined}
            className={`w-full flex items-center rounded-xl text-sm font-medium text-red-500 hover:bg-red-50 transition-all mt-1 ${collapsed ? 'lg:justify-center lg:px-0 lg:py-2.5 gap-3 px-3 py-2.5' : 'gap-3 px-3 py-2.5'}`}>
            <LogoutIcon />
            <span className={collapsed ? 'lg:hidden' : ''}>Đăng xuất</span>
          </button>
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 flex flex-col overflow-hidden min-w-0">
        {/* Top bar */}
        <header className="bg-white border-b border-slate-100 px-4 sm:px-6 py-3.5 flex items-center justify-between gap-3 flex-shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <img src="/logo.png" alt="Finmate" className="lg:hidden w-8 h-8 rounded-lg flex-shrink-0 object-cover" />
            <div className="min-w-0">
              <h2 className="font-semibold text-slate-900 text-base truncate">
                Xin chào, <span className="text-rhythm-900">{fullName ?? '...'}</span> 👋
              </h2>
              <p className="text-xs text-slate-400 mt-0.5 hidden sm:block">
                {new Intl.DateTimeFormat('vi-VN', { month: 'long', year: 'numeric' }).format(new Date())}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3 flex-shrink-0">
            <NotificationBell notifications={notifications} setNotifications={setNotifications} />
            {subscription && (
              <button onClick={() => setPlansModalOpen(true)}
                className="flex items-center gap-1.5 pl-2.5 pr-3 py-1.5 rounded-full bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition-colors">
                <ZapIcon />
                <span className="hidden sm:inline">{subscription.tier === 'pro' ? 'Quản lý gói' : 'Nâng cấp'}</span>
              </button>
            )}
            <Link href="/user/settings" className="hidden sm:flex items-center gap-2 pl-2 border-l border-slate-100 hover:opacity-80 transition-fast">
              <div className="w-8 h-8 rounded-full flex items-center justify-center text-white text-sm font-bold bg-rhythm-900">
                {fullName ? fullName[0] : '?'}
              </div>
              <div className="hidden md:block">
                <div className="text-xs font-semibold text-slate-900">{fullName ?? 'Đang tải...'}</div>
                {subscription && (
                  <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full ${TIER_BADGE_CLASS[subscription.tier]}`}>
                    {TIER_LABEL[subscription.tier]}
                  </span>
                )}
              </div>
            </Link>
          </div>
        </header>

        {/* Page content — pb-6 keeps the last card clear of the floating BackToTop button
            once scrolled all the way down, instead of the two visually touching; below lg
            it needs extra clearance for the fixed bottom tab bar too. */}
        <div ref={scrollRef} className="flex-1 overflow-y-auto overflow-x-hidden pb-24 lg:pb-6">
          {children}
        </div>
      </main>

      <BackToTop containerRef={scrollRef} liftPx={toasts.length > 0 ? toasts.length * 96 + 24 : 0} />
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <PlansModal open={plansModalOpen} onClose={() => setPlansModalOpen(false)} subscription={subscription} onChanged={setSubscription} />

      {/* Bottom tab bar — replaces the sidebar as primary navigation below lg. */}
      <nav className="mobile-tab-bar lg:hidden fixed inset-x-0 bottom-0 z-30 flex items-end justify-around bg-white border-t border-slate-100 px-1.5 pt-1.5 pb-2.5">
        {mobileTabItems.map(item => {
          const active = pathname === item.href;
          if ('center' in item && item.center) {
            return (
              <Link key={item.href} href={item.href}
                className={`flex-1 flex flex-col items-center gap-0.5 -mt-6 text-[10px] font-semibold ${active ? 'text-emerald-700' : 'text-slate-400'}`}>
                <span className="w-[46px] h-[46px] rounded-full bg-gradient-to-br from-emerald-500 to-emerald-700 shadow-lg shadow-emerald-500/40 flex items-center justify-center text-white mb-0.5">
                  {item.icon}
                </span>
                {item.label}
              </Link>
            );
          }
          return (
            <Link key={item.href} href={item.href}
              className={`flex-1 flex flex-col items-center gap-1 py-1 text-[10px] font-semibold ${active ? 'text-emerald-700' : 'text-slate-400'}`}>
              {item.icon}
              {item.label}
            </Link>
          );
        })}
        <button onClick={() => setMoreOpen(true)}
          className="flex-1 flex flex-col items-center gap-1 py-1 text-[10px] font-semibold text-slate-400">
          <MoreHorizontal className="w-4 h-4" />
          Thêm
        </button>
      </nav>

      {/* "More" bottom sheet — the rest of navItems + secondaryItems, below lg only. */}
      {moreOpen && (
        <div className="lg:hidden fixed inset-0 z-40 bg-black/40" onClick={() => setMoreOpen(false)}>
          <div
            className="mobile-tab-bar absolute inset-x-0 bottom-0 bg-white rounded-t-2xl pt-2 pb-3 px-2 max-h-[70vh] overflow-y-auto"
            onClick={e => e.stopPropagation()}
          >
            <div className="w-9 h-1 rounded-full bg-slate-200 mx-auto mb-3" />
            {moreSheetItems.map(item => (
              <Link key={item.href} href={item.href}
                className="flex items-center gap-3 px-3.5 py-3 rounded-xl text-sm font-semibold text-slate-800 active:bg-slate-50">
                <span className="text-slate-400">{item.icon}</span>
                {item.label}
              </Link>
            ))}
            <button onClick={logout}
              className="w-full flex items-center gap-3 px-3.5 py-3 rounded-xl text-sm font-semibold text-red-500 active:bg-red-50">
              <LogoutIcon />
              Đăng xuất
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function HomeIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z"/><polyline points="9,22 9,12 15,12 15,22"/></svg>; }
function TxIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="1" y="4" width="22" height="16" rx="2" ry="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>; }
function BudgetIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 000 7h5a3.5 3.5 0 010 7H6"/></svg>; }
function ChartIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>; }
function GoalIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>; }
function WalletNavIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 12V7H5a2 2 0 010-4h14v4"/><path d="M3 5v14a2 2 0 002 2h16v-5"/><path d="M18 12a2 2 0 000 4h4v-4z"/></svg>; }
function AiIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>; }
function SettingsIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z"/></svg>; }
function UsageIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M13 2 3 14h7l-1 8 10-12h-7z"/></svg>; }
function OcrIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M14.5 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V7.5L14.5 2z"/><polyline points="14,2 14,8 20,8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10,9 9,9 8,9"/></svg>; }
function StartIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10"/><polygon points="10,8 16,12 10,16"/></svg>; }
function LogoutIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4"/><polyline points="16,17 21,12 16,7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>; }
function BellIcon() { return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#64748b" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M18 8A6 6 0 006 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 01-3.46 0"/></svg>; }
function ZapIcon() { return <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>; }
function XIcon() { return <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>; }
