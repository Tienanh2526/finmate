"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import GoogleIdentityButton from "@/components/GoogleIdentityButton";
import { useAuth } from "@/lib/auth-context";
import {
  loginWithGoogle,
  requestEmailRegistrationOtp,
  verifyRegistrationOtp,
  type OtpChallenge,
} from "@/lib/api";

type Step = "form" | "otp";

export default function RegisterPage() {
  const router = useRouter();
  const { refreshMe } = useAuth();
  const [step, setStep] = useState<Step>("form");
  const [form, setForm] = useState({ fullName: "", email: "", password: "", confirmPassword: "" });
  const [challenge, setChallenge] = useState<OtpChallenge | null>(null);
  const [otp, setOtp] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const update = (field: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm(current => ({ ...current, [field]: event.target.value }));

  const handleEmailRegistration = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!form.fullName.trim()) { setError("Vui lòng nhập họ và tên."); return; }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) { setError("Email không hợp lệ."); return; }
    if (form.password.length < 6) { setError("Mật khẩu phải có ít nhất 6 ký tự."); return; }
    if (form.password !== form.confirmPassword) { setError("Mật khẩu xác nhận không khớp."); return; }

    setLoading(true);
    try {
      const result = await requestEmailRegistrationOtp(
        form.fullName.trim(),
        form.email.trim().toLowerCase(),
        form.password,
      );
      setChallenge(result);
      setOtp(result.debug_otp || "");
      setStep("otp");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể gửi mã xác minh.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!challenge || !/^\d{6}$/.test(otp)) { setError("Mã OTP phải gồm đúng 6 chữ số."); return; }
    setLoading(true);
    try {
      await verifyRegistrationOtp(challenge.challenge_id, otp);
      await refreshMe();
      router.push("/user/getting-started");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Mã OTP không hợp lệ.");
      setLoading(false);
    }
  };

  const handleGoogleCredential = async (credential: string) => {
    if (loading) return;
    setError("");
    setLoading(true);
    try {
      await loginWithGoogle(credential);
      await refreshMe();
      router.push("/user/getting-started");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tiếp tục với Google.");
      setLoading(false);
    }
  };

  return (
    <main className="relative min-h-screen overflow-hidden bg-gradient-to-br from-emerald-50 via-white to-sky-50 px-5 py-9">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="animate-orb-drift absolute -left-24 -top-20 h-[360px] w-[360px] rounded-full bg-emerald-200/40 blur-3xl" />
        <div className="animate-orb-drift absolute -bottom-28 -right-20 h-[340px] w-[340px] rounded-full bg-sky-200/40 blur-3xl" style={{ animationDelay: '-10s' }} />
        <div className="animate-orb-drift absolute right-1/4 top-1/3 h-[200px] w-[200px] rounded-full bg-emerald-100/50 blur-3xl" style={{ animationDelay: '-16s' }} />
      </div>

      <div className="relative z-10 mx-auto w-full max-w-[560px]">
        <div className="mb-8 flex items-center justify-center gap-3">
          <img src="/logo.png" alt="Finmate" className="h-12 w-12 rounded-2xl object-cover shadow-sm" />
          <span className="text-2xl font-bold text-slate-950">Finmate</span>
        </div>

        <section className="rounded-3xl border border-slate-100 bg-white p-7 shadow-lg shadow-slate-200/50 sm:p-10">
          <h1 className="text-3xl font-bold text-slate-950">Tạo tài khoản</h1>
          <p className="mt-1 text-slate-500">
            {step === "form" ? "Miễn phí, không cần thẻ tín dụng" : "Xác minh email bằng mã OTP"}
          </p>

          {step === "form" ? (
            <>
              <form onSubmit={handleEmailRegistration} className="mt-8 space-y-5">
                <Field label="Họ và tên" value={form.fullName} onChange={update("fullName")} autoComplete="name" placeholder="Nguyễn Văn A" />
                <Field label="Email" type="email" value={form.email} onChange={update("email")} autoComplete="email" placeholder="ten@email.com" />
                <Field label="Mật khẩu" type="password" value={form.password} onChange={update("password")} autoComplete="new-password" placeholder="Tối thiểu 6 ký tự" />
                <Field label="Xác nhận mật khẩu" type="password" value={form.confirmPassword} onChange={update("confirmPassword")} autoComplete="new-password" placeholder="Nhập lại mật khẩu" />
                <button disabled={loading} className="w-full rounded-2xl bg-emerald-600 py-3.5 font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-60">
                  {loading ? "Đang gửi mã xác minh..." : "Tạo tài khoản"}
                </button>
              </form>

              <div className="my-6 flex items-center gap-4 text-xs font-medium text-slate-400">
                <span className="h-px flex-1 bg-slate-200" />HOẶC<span className="h-px flex-1 bg-slate-200" />
              </div>
              <GoogleIdentityButton onCredential={handleGoogleCredential} disabled={loading} text="continue_with" />
            </>
          ) : (
            <form onSubmit={handleVerifyOtp} className="mt-8 space-y-5">
              <div className="rounded-2xl border border-emerald-100 bg-emerald-50 p-4 text-sm leading-6 text-slate-700">
                Mã OTP đã được gửi tới <strong>{challenge?.destination_hint}</strong>. Mã có hiệu lực {Math.ceil((challenge?.expires_in_seconds ?? 300) / 60)} phút.
              </div>
              {challenge?.debug_otp && (
                <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
                  Chế độ development — OTP: <strong className="font-mono">{challenge.debug_otp}</strong>
                </div>
              )}
              <input aria-label="Mã OTP" value={otp} onChange={event => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" maxLength={6} placeholder="000000" autoFocus className="w-full rounded-2xl border border-slate-200 px-4 py-4 text-center text-2xl tracking-[0.45em] text-slate-900 outline-none transition focus:border-emerald-500 focus:ring-4 focus:ring-emerald-100" />
              <button disabled={loading} className="w-full rounded-2xl bg-emerald-600 py-3.5 font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-60">
                {loading ? "Đang xác minh..." : "Xác nhận OTP"}
              </button>
              <button type="button" onClick={() => { setStep("form"); setChallenge(null); setOtp(""); setError(""); }} className="w-full text-sm font-medium text-slate-500 hover:text-slate-800">
                ← Thay đổi thông tin đăng ký
              </button>
            </form>
          )}

          {error && <div className="mt-5 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">{error}</div>}
        </section>

        <p className="mt-6 text-center text-sm text-slate-500">
          Đã có tài khoản?{" "}
          <button onClick={() => router.push("/login")} className="font-semibold text-emerald-600 hover:text-emerald-700">Đăng nhập</button>
        </p>
      </div>
    </main>
  );
}

function Field({ label, ...props }: React.InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="block text-sm font-semibold text-slate-700">
      {label}
      <input {...props} required className="mt-2 w-full rounded-2xl border border-slate-200 px-4 py-3 text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-emerald-500 focus:ring-4 focus:ring-emerald-100" />
    </label>
  );
}
