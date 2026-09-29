"use client";

import { useState } from "react";
import { Check } from "lucide-react";
import type { BillingCycle } from "@/lib/api";
import { PRICING_PLANS, planPriceFor } from "@/lib/pricingPlans";

const CTA_LABEL: Record<string, string> = {
  free: "Dùng thử miễn phí",
  plus: "Nâng cấp lên Plus",
  pro: "Nâng cấp lên Pro",
};

const plans = PRICING_PLANS.map((p) => ({ ...p, cta: CTA_LABEL[p.tier] }));

export function Pricing() {
  const [cycle, setCycle] = useState<BillingCycle>("monthly");

  return (
    <div id="pricing" className="mx-auto max-w-6xl px-6 py-24">
      <div className="mx-auto mb-5 max-w-xl text-center">
        <span className="mb-[18px] inline-flex items-center gap-1.5 rounded-full border border-emerald-100 bg-emerald-50 px-3 py-[5px] text-[12.5px] font-bold uppercase tracking-wide text-emerald-700">
          Bảng giá
        </span>
        <h2 className="font-landing-heading text-[34px] font-extrabold tracking-tight text-navy text-balance">
          Miễn phí để bắt đầu, nâng cấp khi bạn cần nhiều hơn
        </h2>
        <p className="mt-3 text-[15.5px] leading-relaxed text-muted">
          Theo dõi chi tiêu cơ bản luôn miễn phí. Trả phí chỉ khi bạn muốn AI làm nhiều việc hơn cho bạn.
        </p>
      </div>

      <div className="mb-10 flex justify-center">
        <div className="relative inline-flex gap-0.5 rounded-full bg-slate-100 p-1">
          <span
            className="absolute inset-y-1 w-[calc(50%-2px)] rounded-full bg-emerald-600 shadow-[0_2px_8px_rgba(5,150,105,0.35)] transition-transform duration-200 ease-out"
            style={{ transform: cycle === "yearly" ? "translateX(calc(100% + 4px))" : "translateX(0)" }}
          />
          {(["monthly", "yearly"] as const).map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setCycle(c)}
              className={
                "relative z-10 flex items-center gap-1.5 rounded-full px-5 py-2 text-[13.5px] font-semibold transition-colors " +
                (cycle === c ? "text-white" : "text-muted")
              }
            >
              {c === "monthly" ? "Theo tháng" : "Theo năm"}
              <span
                className={
                  "rounded-full px-[7px] py-px text-[11px] font-bold " +
                  (cycle === c ? "bg-white/25 text-white" : "bg-emerald-50 text-emerald-700")
                }
              >
                -17%
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3 lg:items-stretch">
        {plans.map((plan) => {
          const { price, unit, note } = planPriceFor(plan, cycle);
          return (
          <div
            key={plan.name}
            className={
              plan.featured
                ? "relative flex flex-col rounded-[20px] border-2 border-emerald-600 bg-white p-[30px] pt-[34px] shadow-[0_4px_6px_rgba(5,150,105,0.05),0_20px_40px_rgba(5,150,105,0.14)] lg:-translate-y-2"
                : "relative flex flex-col rounded-[20px] border border-slate-100 bg-white p-[30px] pt-[30px] shadow-[0_1px_2px_rgba(15,23,42,0.06),0_8px_24px_rgba(15,23,42,0.06)]"
            }
          >
            {plan.featured && (
              <span className="absolute -top-[13px] left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full bg-emerald-600 px-3.5 py-[5px] text-[11.5px] font-bold tracking-wide text-white shadow-[0_4px_10px_rgba(5,150,105,0.35)]">
                Phổ biến nhất
              </span>
            )}

            <div
              className={
                plan.featured
                  ? "mb-2.5 text-[13px] font-bold uppercase tracking-wide text-emerald-700"
                  : "mb-2.5 text-[13px] font-bold uppercase tracking-wide text-muted"
              }
            >
              {plan.name}
            </div>

            <div className="mb-1.5 flex items-baseline gap-1">
              <span className="text-[34px] font-extrabold tracking-tight text-navy">{price}</span>
              {unit && <span className="text-sm font-medium text-muted">{unit}</span>}
            </div>
            <div className="mb-1.5 min-h-[15px] text-[12px] font-medium text-emerald-700">{note}</div>
            <div className="mb-[22px] min-h-[18px] text-[13px] text-muted">{plan.tagline}</div>

            <a
              href="/register"
              className={
                plan.featured
                  ? "mb-[26px] flex h-11 items-center justify-center rounded-xl bg-emerald-600 text-[14.5px] font-semibold text-white transition-colors hover:bg-emerald-700"
                  : plan.name === "Pro"
                    ? "mb-[26px] flex h-11 items-center justify-center rounded-xl border border-navy text-[14.5px] font-semibold text-navy transition-colors hover:bg-navy hover:text-white"
                    : "mb-[26px] flex h-11 items-center justify-center rounded-xl border border-slate-200 bg-white text-[14.5px] font-semibold text-navy transition-colors hover:border-slate-300 hover:bg-slate-50"
              }
            >
              {plan.cta}
            </a>

            <ul className="flex flex-1 flex-col gap-3.5">
              {plan.inheritsFrom && (
                <li className="text-[13px] font-semibold text-muted">
                  Tất cả của {plan.inheritsFrom}, cộng thêm:
                </li>
              )}
              {plan.features.map((feature) => (
                <li key={feature} className="flex items-start gap-2.5 text-[13.8px] leading-relaxed text-slate-700">
                  <span
                    className={
                      plan.featured
                        ? "mt-px flex h-[18px] w-[18px] flex-none items-center justify-center rounded-full bg-emerald-100"
                        : "mt-px flex h-[18px] w-[18px] flex-none items-center justify-center rounded-full bg-emerald-50"
                    }
                  >
                    <Check className="h-[11px] w-[11px] text-emerald-600" strokeWidth={3} />
                  </span>
                  {feature}
                </li>
              ))}
            </ul>
          </div>
          );
        })}
      </div>

      <p className="mt-9 text-center text-[13px] text-muted">
        Cần cho nhóm/gia đình?{" "}
        <a href="#cta" className="font-semibold text-emerald-700 hover:text-emerald-800">
          Liên hệ chúng tôi
        </a>
      </p>
    </div>
  );
}
