"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { requestPasswordResetOtp, resetForgottenPassword, type OtpChallenge } from "@/lib/api";

type Step = "identifier" | "reset" | "success";

export default function ForgotPasswordPage() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("identifier");
  const [identifier, setIdentifier] = useState("");
  const [challenge, setChallenge] = useState<OtpChallenge | null>(null);
  const [otp, setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const requestOtp = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!identifier.trim()) { setError("Vui lòng nhập Email."); return; }
    setLoading(true);
    try {
      const result = await requestPasswordResetOtp(identifier.trim());
      setChallenge(result);
      setOtp(result.debug_otp || "");
      setStep("reset");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể gửi mã OTP.");
    } finally {
      setLoading(false);
    }
  };

  const resetPassword = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!challenge || !/^\d{6}$/.test(otp)) { setError("OTP phải gồm đúng 6 chữ số."); return; }
    if (password.length < 6) { setError("Mật khẩu mới phải có ít nhất 6 ký tự."); return; }
    if (password !== confirmPassword) { setError("Mật khẩu xác nhận không khớp."); return; }
    setLoading(true);
    try {
      await resetForgottenPassword(challenge.challenge_id, otp, password);
      setStep("success");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đặt lại mật khẩu.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-br from-emerald-50 via-white to-sky-50 px-5 py-10">
      <div className="w-full max-w-[500px]">
        <button type="button" onClick={() => router.push('/login')} className="mx-auto mb-8 flex items-center gap-3 text-slate-950">
          <img src="/logo.png" alt="Finmate" className="h-11 w-11 rounded-xl object-cover" />
          <span className="text-2xl font-bold">Finmate</span>
        </button>

        <section className="rounded-3xl border border-slate-100 bg-white p-7 shadow-lg shadow-slate-200/50 sm:p-10">
          {step === "success" ? (
            <div className="text-center">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-emerald-100 text-3xl text-emerald-600">✓</div>
              <h1 className="mt-5 text-2xl font-bold text-slate-950">Đổi mật khẩu thành công</h1>
              <p className="mt-2 text-sm leading-6 text-slate-500">Bạn có thể sử dụng mật khẩu mới để đăng nhập vào Finmate.</p>
              <button type="button" onClick={() => router.push('/login')} className="mt-7 w-full rounded-xl bg-emerald-600 py-3 font-semibold text-white hover:bg-emerald-700">Quay lại đăng nhập</button>
            </div>
          ) : (
            <>
              <h1 className="text-3xl font-bold text-slate-950">Quên mật khẩu</h1>
              <p className="mt-2 text-sm leading-6 text-slate-500">
                {step === "identifier" ? "Nhập Email đã đăng ký để nhận mã OTP." : `Nhập mã OTP đã gửi tới ${challenge?.destination_hint} và tạo mật khẩu mới.`}
              </p>

              {step === "identifier" ? (
                <form onSubmit={requestOtp} className="mt-7 space-y-5">
                  <label className="block text-sm font-semibold text-slate-700">Email
                    <input type="email" value={identifier} onChange={event => setIdentifier(event.target.value)} autoComplete="email" placeholder="ten@email.com" autoFocus className="mt-2 h-13 w-full rounded-xl border border-slate-200 px-4 outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20" />
                  </label>
                  <button disabled={loading} className="h-12 w-full rounded-xl bg-emerald-600 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60">{loading ? "Đang gửi OTP..." : "Gửi mã OTP"}</button>
                </form>
              ) : (
                <form onSubmit={resetPassword} className="mt-7 space-y-5">
                  {challenge?.debug_otp && <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-700">Development OTP: <strong className="font-mono">{challenge.debug_otp}</strong></div>}
                  <label className="block text-sm font-semibold text-slate-700">Mã OTP
                    <input value={otp} onChange={event => setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))} inputMode="numeric" maxLength={6} placeholder="000000" autoFocus className="mt-2 h-13 w-full rounded-xl border border-slate-200 px-4 text-center text-xl tracking-[0.35em] outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20" />
                  </label>
                  <label className="block text-sm font-semibold text-slate-700">Mật khẩu mới
                    <div className="relative mt-2">
                      <input type={showPassword ? "text" : "password"} value={password} onChange={event => setPassword(event.target.value)} autoComplete="new-password" placeholder="Tối thiểu 6 ký tự" className="h-13 w-full rounded-xl border border-slate-200 px-4 pr-14 outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20" />
                      <button type="button" onClick={() => setShowPassword(value => !value)} className="absolute inset-y-0 right-0 px-4 text-sm text-slate-400">{showPassword ? "Ẩn" : "Hiện"}</button>
                    </div>
                  </label>
                  <label className="block text-sm font-semibold text-slate-700">Xác nhận mật khẩu
                    <input type={showPassword ? "text" : "password"} value={confirmPassword} onChange={event => setConfirmPassword(event.target.value)} autoComplete="new-password" placeholder="Nhập lại mật khẩu mới" className="mt-2 h-13 w-full rounded-xl border border-slate-200 px-4 outline-none focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20" />
                  </label>
                  <button disabled={loading} className="h-12 w-full rounded-xl bg-emerald-600 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60">{loading ? "Đang cập nhật..." : "Đặt lại mật khẩu"}</button>
                  <button type="button" onClick={() => { setStep("identifier"); setChallenge(null); setOtp(""); setError(""); }} className="w-full text-sm font-medium text-slate-500 hover:text-slate-800">← Gửi OTP tới tài khoản khác</button>
                </form>
              )}
            </>
          )}

          {error && <div className="mt-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">{error}</div>}
        </section>
      </div>
    </main>
  );
}
