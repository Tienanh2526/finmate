"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { ApiError, loginWithGoogle } from "@/lib/api";
import type { Role } from "@/lib/types";
import GoogleIdentityButton from "@/components/GoogleIdentityButton";

const demoAccounts = [
  { label: "Người dùng", email: "user@finmate.vn", password: "user123" },
  { label: "Quản trị viên", email: "admin@finmate.vn", password: "admin123" },
  { label: "Trần Thị Bích", email: "bich@finmate.vn", password: "demo123" },
  { label: "Lê Văn Hùng", email: "hung@finmate.vn", password: "demo123" },
  { label: "Phạm Thị Lan", email: "lan@finmate.vn", password: "demo123" },
  { label: "Đỗ Minh Quân", email: "quan@finmate.vn", password: "demo123" },
];

// Each visual is a small, meaningful loop tied to what its card claims — a live bar
// report, the AI "thinking" (same 3-dot motif as the real chat loading state), a
// savings ring filling up, a security check drawing on — not generic motion.
const features = [
  {
    title: "Báo cáo thông minh",
    description: "Phân tích chi tiêu tự động",
    visual: (
      <div className="flex h-[22px] items-end gap-[3px]" aria-hidden="true">
        {[0.85, 0.5, 1, 0.35, 0.7].map((delay, i) => (
          <span key={i} className="animate-bars-grow h-full w-[3px] rounded-full bg-white/85" style={{ animationDelay: `${delay * -1.8}s` }} />
        ))}
      </div>
    ),
  },
  {
    title: "Finmate AI",
    description: "Trợ lý tài chính 24/7",
    visual: (
      <div className="flex h-[22px] items-center gap-1.5" aria-hidden="true">
        {[0, 1, 2].map((i) => (
          <span key={i} className="animate-typing-dot h-2 w-2 rounded-full bg-white/90" style={{ animationDelay: `${i * 0.15}s` }} />
        ))}
      </div>
    ),
  },
  {
    title: "Mục tiêu tiết kiệm",
    description: "Theo dõi tiến độ dễ dàng",
    visual: (
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
        <circle cx="11" cy="11" r="9" fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth="2.5" />
        <circle className="animate-ring-fill" cx="11" cy="11" r="9" fill="none" stroke="white" strokeWidth="2.5"
          strokeLinecap="round" pathLength={100} strokeDasharray={100} transform="rotate(-90 11 11)" />
      </svg>
    ),
  },
  {
    title: "Kiểm soát truy cập",
    description: "Xác thực và kiểm soát truy cập an toàn.",
    visual: (
      <div className="relative h-[22px] w-[22px]" aria-hidden="true">
        <span className="animate-shield-pulse absolute inset-0 rounded-full bg-white/40" />
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" className="relative" stroke="white" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 3l7 3v5c0 4.8-3 8.1-7 10-4-1.9-7-5.2-7-10V6l7-3z" />
          <path className="animate-check-draw" d="M9 12l2 2 4-4" pathLength={12} strokeDasharray={12} />
        </svg>
      </div>
    ),
  },
];

// Faint currency symbols / trend arrows drifting behind the login panel's content —
// texture, not clipart, so opacity stays low (0.08–0.18) and z-index keeps them behind
// the real content (z-10). Each has its own drift distance/rotation/timing via CSS
// custom properties consumed by .animate-money-float (globals.css).
function TrendUpIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 17l6-6 4 4 6-8" /><path d="M14 7h6v6" />
    </svg>
  );
}
function TrendDownIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 7l6 6 4-4 6 8" /><path d="M14 17h6v-6" />
    </svg>
  );
}
function CoinIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4">
      <circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5.5" />
    </svg>
  );
}
function BanknoteIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size * 0.64} viewBox="0 0 24 15" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round">
      <rect x="1" y="1" width="22" height="13" rx="2" /><circle cx="12" cy="7.5" r="2.6" /><path d="M4.5 4.5h.01M19.5 10.5h.01" />
    </svg>
  );
}
function SparklineIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size * 0.55} viewBox="0 0 28 15" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M1 12l5-6 4 4 6-8 6 5 5-4" />
    </svg>
  );
}
function WalletIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="6" width="18" height="13" rx="2.5" /><path d="M3 10h18" /><path d="M16 14.2h2.2" />
    </svg>
  );
}
function CardIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size * 0.7} viewBox="0 0 24 17" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <rect x="1" y="1" width="22" height="15" rx="2.2" /><path d="M1 6.5h22" /><path d="M4 12.5h5" />
    </svg>
  );
}
function PercentIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
      <circle cx="7" cy="7" r="2.3" /><circle cx="17" cy="17" r="2.3" /><path d="M18 6 6 18" />
    </svg>
  );
}
function PiggyBankIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 12.5C4 8.9 7.6 6 12 6s8 2.5 8 6.2c0 1.7-.7 3.1-2 4.1V19h-3v-1.6a10 10 0 0 1-2 .2c-.7 0-1.4-.1-2-.2V19H8v-2.7c-2.4-1-4-2.6-4-3.8Z" />
      <circle cx="8.7" cy="10.5" r=".6" fill="currentColor" stroke="none" /><path d="M18.5 11.5 21 10" /><path d="M6.5 6.5 5 4.5" />
    </svg>
  );
}

const moneyFloaters = [
  { top: "6%", right: "9%", size: 44, opacity: 0.14, duration: "10s", delay: "-1s", node: (s: number) => <span className="font-bold leading-none">₫</span> },
  { top: "20%", right: "30%", size: 24, opacity: 0.18, duration: "8s", delay: "-4s", node: (s: number) => <TrendUpIcon size={s} /> },
  { top: "37%", right: "7%", size: 30, opacity: 0.13, duration: "11s", delay: "-6s", node: (s: number) => <CoinIcon size={s} /> },
  { top: "58%", right: "24%", size: 34, opacity: 0.1, duration: "9s", delay: "-2.5s", node: (s: number) => <span className="font-bold leading-none">₫</span> },
  { top: "70%", right: "6%", size: 22, opacity: 0.18, duration: "7.5s", delay: "-5s", node: (s: number) => <TrendDownIcon size={s} /> },
  { top: "82%", right: "32%", size: 30, opacity: 0.14, duration: "10.5s", delay: "-3s", node: (s: number) => <SparklineIcon size={s} /> },
  { top: "13%", right: "48%", size: 26, opacity: 0.1, duration: "9.5s", delay: "-7s", node: (s: number) => <BanknoteIcon size={s} /> },
  { top: "9%", left: "6%", size: 26, opacity: 0.13, duration: "9s", delay: "-2s", node: (s: number) => <WalletIcon size={s} /> },
  { top: "28%", left: "10%", size: 30, opacity: 0.11, duration: "10s", delay: "-5.5s", node: (s: number) => <CardIcon size={s} /> },
  { top: "46%", left: "4%", size: 24, opacity: 0.16, duration: "8.5s", delay: "-3.5s", node: (s: number) => <PercentIcon size={s} /> },
  { top: "64%", left: "9%", size: 32, opacity: 0.12, duration: "11.5s", delay: "-1.5s", node: (s: number) => <PiggyBankIcon size={s} /> },
  { top: "88%", left: "16%", size: 36, opacity: 0.1, duration: "9.5s", delay: "-6.5s", node: (s: number) => <span className="font-bold leading-none">₫</span> },
  { top: "45%", right: "40%", size: 20, opacity: 0.14, duration: "7s", delay: "-4.5s", node: (s: number) => <TrendUpIcon size={s} /> },
  { top: "3%", left: "36%", size: 22, opacity: 0.12, duration: "10s", delay: "-8s", node: (s: number) => <CoinIcon size={s} /> },
];

function MoneyFloaters() {
  return (
    <>
      {moneyFloaters.map((f, i) => (
        <div key={i} className="animate-money-float absolute text-white"
          style={{
            top: f.top, right: f.right, left: f.left, opacity: f.opacity, fontSize: f.size,
            ["--money-duration" as string]: f.duration,
            ["--money-delay" as string]: f.delay,
            ["--money-drift-x" as string]: `${(i % 2 === 0 ? 1 : -1) * (8 + (i % 5) * 2)}px`,
            ["--money-drift-y" as string]: `${-18 - (i % 5) * 3}px`,
            ["--money-rot-from" as string]: `${-8 + (i % 7)}deg`,
            ["--money-rot-to" as string]: `${8 - (i % 7)}deg`,
          } as React.CSSProperties}>
          {f.node(f.size)}
        </div>
      ))}
    </>
  );
}

function Logo() {
  return (
    <div className="flex items-center gap-3">
      <img src="/logo.png" alt="Finmate" className="h-12 w-12 rounded-xl object-cover" />
      <span className="text-2xl font-bold">Finmate</span>
    </div>
  );
}

// Small, muted arrow placed inline before the logo (same row, not a separate floating
// element) — clicking anywhere in this cluster goes back to the landing page.
function BackToHomeArrow({ className }: { className?: string }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 ${className ?? ""}`} aria-hidden="true">
      <path d="M19 12H5M11 18l-6-6 6-6" />
    </svg>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const { login, refreshMe } = useAuth();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showDemo, setShowDemo] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  // Set when the backend refuses login outright (429) after too many wrong passwords —
  // further attempts are pointless until the password is reset, so the form nudges the
  // user straight to "Quên mật khẩu" instead of just showing another error string.
  const [lockedOut, setLockedOut] = useState(false);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    setLockedOut(false);

    if (!identifier.trim() || !password) {
      setError("Vui lòng nhập đầy đủ email và mật khẩu.");
      return;
    }

    setLoading(true);
    try {
      const role: Role = await login(identifier.trim(), password);
      router.push(role === "admin" ? "/admin/dashboard" : "/user/dashboard");
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) setLockedOut(true);
      setError(err instanceof Error ? err.message : "Thông tin đăng nhập không đúng.");
      setLoading(false);
    }
  };

  const handleGoogleLogin = async (credential: string) => {
    setError("");
    setLoading(true);
    try {
      const user = await loginWithGoogle(credential);
      await refreshMe();
      router.push(user.role === "admin" ? "/admin/dashboard" : "/user/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đăng nhập bằng Google.");
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen bg-[#effcf7] lg:grid lg:grid-cols-[45%_55%]">
      <section className="relative hidden min-h-screen overflow-hidden bg-gradient-to-br from-[#079668] to-[#047453] lg:block">
        {/* Ambient background orbs — decorative only, kept out of the a11y tree */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
          <div className="animate-orb-drift absolute -left-24 -top-24 h-[420px] w-[420px] rounded-full bg-white/10 blur-3xl" />
          <div className="animate-orb-drift absolute -bottom-32 -right-16 h-[380px] w-[380px] rounded-full bg-emerald-300/20 blur-3xl" style={{ animationDelay: '-9s' }} />
          <div className="animate-orb-drift absolute bottom-1/3 left-1/4 h-[220px] w-[220px] rounded-full bg-white/10 blur-3xl" style={{ animationDelay: '-15s' }} />
          <MoneyFloaters />
        </div>

        <div className="relative z-10 flex h-full min-h-screen flex-col justify-between px-14 py-10 text-white">
          <Link href="/" className="flex w-fit items-center gap-3.5 transition-opacity hover:opacity-80">
            <BackToHomeArrow className="text-white/60" />
            <Logo />
          </Link>

          <div className="relative max-w-[510px]">
            <div className="relative z-10 max-w-[330px]">
              <div className="mb-7 h-1 w-20 rounded-full bg-white/40" />
              <h1 className="mb-5 text-[36px] font-bold leading-[1.25]">
              Hiểu dòng tiền.<br />Làm chủ tài chính.
              </h1>
              <p className="text-lg leading-8 text-white/90">
              Finmate tự động phân loại giao dịch, theo dõi ngân sách và giúp bạn đưa ra quyết định tài chính tốt hơn.
              </p>
            </div>

            <img
              src="/login-secure-mascot.png"
              alt=""
              aria-hidden="true"
              width={1039}
              height={1514}
              className="pointer-events-none absolute -right-8 -top-7 w-[190px] drop-shadow-[0_20px_30px_rgba(3,61,43,0.2)] xl:-right-11 xl:w-[205px]"
            />

            <div className="relative z-10 mt-8 grid grid-cols-2 gap-4">
              {features.map((feature) => (
                <div key={feature.title} className="min-h-28 rounded-2xl border border-white/15 bg-white/10 p-4 hover-lift transition-fast">
                  {feature.visual}
                  <h2 className="mt-2.5 font-semibold">{feature.title}</h2>
                  <p className="mt-1 text-sm leading-5 text-white/70">{feature.description}</p>
                </div>
              ))}
            </div>
          </div>

          <p className="text-sm text-white/80">© 2026 Finmate. Bảo lưu mọi quyền.</p>
        </div>
      </section>

      <section className="relative flex min-h-screen items-center justify-center overflow-y-auto px-5 py-6 sm:px-10">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
          <div className="animate-orb-drift absolute -right-20 -top-16 h-[300px] w-[300px] rounded-full bg-emerald-200/40 blur-3xl" />
          <div className="animate-orb-drift absolute -bottom-24 -left-16 h-[260px] w-[260px] rounded-full bg-emerald-100/50 blur-3xl" style={{ animationDelay: '-11s' }} />
        </div>

        <div className="relative z-10 w-full max-w-[560px] py-4">
          <Link href="/" className="mb-5 flex items-center justify-center gap-3.5 text-emerald-700 transition-opacity hover:opacity-80 lg:hidden">
            <BackToHomeArrow className="text-emerald-700/50" />
            <Logo />
          </Link>

          <div className="rounded-[22px] border border-slate-100 bg-white px-6 py-6 shadow-sm sm:px-9 sm:py-8">
            <header className="mb-5">
              <h2 className="text-2xl font-bold text-slate-950">Đăng nhập</h2>
              <p className="mt-1 text-sm text-slate-500">Trợ lý tài chính cá nhân thông minh</p>
            </header>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label htmlFor="identifier" className="mb-1.5 block text-sm font-medium text-slate-800">Email</label>
                <input id="identifier" type="email" autoComplete="email" value={identifier} onChange={(event) => { setIdentifier(event.target.value); setLockedOut(false); }}
                  className="h-12 w-full rounded-xl border border-slate-200 px-4 text-base text-slate-900 outline-none transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20"
                  placeholder="ten@email.com" />
              </div>

              <div>
                <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-slate-800">Mật khẩu</label>
                <div className="relative">
                  <input id="password" type={showPassword ? "text" : "password"} autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)}
                    className="h-12 w-full rounded-xl border border-slate-200 px-4 pr-12 text-base text-slate-900 outline-none transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20"
                    placeholder="••••••••" />
                  <button type="button" onClick={() => setShowPassword((value) => !value)} className="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-slate-400 hover:text-emerald-600 hover-lift-sm transition-fast" aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}>
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z" /><circle cx="12" cy="12" r="2.5" /></svg>
                  </button>
                </div>
              </div>

              <div className="flex items-center justify-between gap-4">
                <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-600">
                  <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} className="h-5 w-5 accent-emerald-600" />
                  Ghi nhớ đăng nhập
                </label>
                <button type="button" onClick={() => router.push('/forgot-password')} className="text-sm font-medium text-emerald-600 hover:text-emerald-700">Quên mật khẩu?</button>
              </div>

              {lockedOut ? (
                <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800">
                  <p className="font-medium">{error}</p>
                  <button type="button" onClick={() => router.push('/forgot-password')}
                    className="mt-2.5 h-10 w-full rounded-lg bg-amber-600 font-semibold text-white text-sm transition hover:bg-amber-700">
                    Đặt lại mật khẩu ngay
                  </button>
                </div>
              ) : (
                error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">{error}</div>
              )}

              <button type="submit" disabled={loading || lockedOut} className="h-[46px] w-full rounded-xl bg-emerald-600 font-semibold text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60">
                {loading ? "Đang đăng nhập..." : "Đăng nhập"}
              </button>
            </form>

            <div className="my-4 flex items-center gap-3 text-xs text-slate-400">
              <span className="h-px flex-1 bg-slate-200" />HOẶC<span className="h-px flex-1 bg-slate-200" />
            </div>
            <GoogleIdentityButton onCredential={handleGoogleLogin} disabled={loading} text="continue_with" />

            <div className="my-4 border-t border-slate-100" />
            <p className="text-center text-sm text-slate-500">
              Chưa có tài khoản?{" "}
              <button type="button" onClick={() => router.push("/register")} className="font-semibold text-emerald-600 hover:text-emerald-700">Tạo tài khoản</button>
            </p>

            <button type="button" onClick={() => setShowDemo((value) => !value)} className="mx-auto mt-3 flex items-center gap-2 text-sm text-slate-400 hover:text-slate-600">
              <span className={`transition-transform ${showDemo ? "rotate-180" : ""}`}>⌄</span>
              Sử dụng tài khoản demo
            </button>

            {showDemo && (
              <div className="mt-4 grid gap-2 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
                {demoAccounts.map((account) => (
                  <button key={account.email} type="button" onClick={() => { setIdentifier(account.email); setPassword(account.password); setShowDemo(false); setLockedOut(false); }} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-xs text-slate-600 hover:border-emerald-300 hover:text-emerald-700 hover-lift transition-fast">
                    <span className="block font-semibold">{account.label}</span>
                    {account.email}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}
