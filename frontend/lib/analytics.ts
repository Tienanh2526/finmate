import type { Budget, Category, Goal, RecurringTransaction, Transaction } from './api';

export interface MonthBucket {
  month: string; // "YYYY-MM"
  income: number;
  expense: number;
}

/** Mirrors the backend's REAL_MONEY_FILTERS (src/services/analytics.py): a transaction
 * only represents real, settled money if it's actually settled (not cho_xu_ly/that_bai —
 * see api.ts's TxStatus) and isn't one leg of a transfer between the user's own accounts
 * (that's not real income or expense at all, unlike a refund which nets against its
 * original chi instead of being excluded outright). Every aggregator below filters
 * through this first so a function added later doesn't have to remember both rules
 * independently. */
export function isRealMoney(tx: Transaction): boolean {
  return tx.status === 'hoan_thanh' && !tx.is_internal_transfer;
}

/** Total refunded so far, keyed by the original `chi` transaction's id — a `thu` row
 * counts toward its linked_transaction_id's total regardless of which month the refund
 * itself landed in, mirroring the backend's category_spent_range
 * (src/services/analytics.py) so this client-side path nets the same way. */
function refundedTotalsByChiId(transactions: Transaction[]): Map<number, number> {
  const totals = new Map<number, number>();
  for (const tx of transactions) {
    if (tx.type === 'thu' && tx.linked_transaction_id && isRealMoney(tx)) {
      totals.set(tx.linked_transaction_id, (totals.get(tx.linked_transaction_id) ?? 0) + tx.amount);
    }
  }
  return totals;
}

/** Net spend for one `chi` transaction — gross minus any linked refunds, floored at 0. */
function netExpenseAmount(tx: Transaction, refundedTotals: Map<number, number>): number {
  return Math.max(Math.abs(tx.amount) - (refundedTotals.get(tx.id) ?? 0), 0);
}

/** Sums income/expense per calendar month across all given transactions. A linked
 * refund (`thu` with linked_transaction_id set) is excluded from income — it's a
 * reversal of an earlier expense, not new money — and its matching `chi` is netted
 * down instead, so a fully-refunded purchase doesn't inflate both sides. */
export function groupByMonth(transactions: Transaction[]): MonthBucket[] {
  const refundedTotals = refundedTotalsByChiId(transactions);
  const map = new Map<string, MonthBucket>();
  for (const tx of transactions) {
    if (!isRealMoney(tx)) continue;
    const key = tx.tx_date.slice(0, 7);
    if (!map.has(key)) map.set(key, { month: key, income: 0, expense: 0 });
    const bucket = map.get(key)!;
    if (tx.type === 'thu') {
      if (tx.linked_transaction_id) continue;
      bucket.income += tx.amount;
    } else {
      bucket.expense += netExpenseAmount(tx, refundedTotals);
    }
  }
  return Array.from(map.values()).sort((a, b) => a.month.localeCompare(b.month));
}

export interface CategoryTotal {
  categoryId: number | null;
  name: string;
  value: number;
  color: string;
}

/** Sums expense transactions by category, optionally scoped to one "YYYY-MM" period —
 * each `chi` transaction is netted against any linked refunds first (see
 * netExpenseAmount above), so a fully-refunded purchase drops out of the breakdown
 * instead of still counting as real spend. */
export function groupExpensesByCategory(
  transactions: Transaction[],
  categories: Category[],
  period?: string
): CategoryTotal[] {
  const byId = Object.fromEntries(categories.map(c => [c.id, c]));
  const refundedTotals = refundedTotalsByChiId(transactions);
  const totals = new Map<number | null, number>();
  for (const tx of transactions) {
    if (tx.type !== 'chi' || !isRealMoney(tx)) continue;
    if (period && !tx.tx_date.startsWith(period)) continue;
    const net = netExpenseAmount(tx, refundedTotals);
    if (net <= 0) continue;
    totals.set(tx.category_id, (totals.get(tx.category_id) ?? 0) + net);
  }
  return Array.from(totals.entries())
    .map(([id, value]) => ({
      categoryId: id,
      name: id !== null ? (byId[id]?.name ?? 'Khác') : 'Khác',
      value,
      color: id !== null ? (byId[id]?.color ?? '#94a3b8') : '#94a3b8',
    }))
    .sort((a, b) => b.value - a.value);
}

export function monthShortLabel(ym: string): string {
  const [, m] = ym.split('-');
  return `T${Number(m)}`;
}

export function pctChange(current: number, previous: number): number {
  if (!previous) return 0;
  return Math.round(((current - previous) / previous) * 100);
}

// ---- Financial rhythm (payday countdown, safe-to-spend, cash flow, insights) ----
// Everything here is derived from data already loaded on the dashboard (transactions,
// confirmed recurring patterns, goals) — no backend calls, no LLM guessing. Every
// number traces back to a real row; where data is too thin to say anything
// (fewer than 2 income transactions, no deadline on a goal), the function returns
// null/skips rather than fabricating a plausible-looking estimate.

function daysBetween(fromIso: string, toIso: string): number {
  const from = new Date(fromIso + 'T00:00:00');
  const to = new Date(toIso + 'T00:00:00');
  return Math.max(1, Math.round((to.getTime() - from.getTime()) / 86_400_000));
}

// Signed day difference (toIso - fromIso), unlike daysBetween which floors at 1 — needed
// wherever the sign matters (an overdue deadline, or comparing two dates in either order).
function signedDayDiff(fromIso: string, toIso: string): number {
  const from = new Date(fromIso + 'T00:00:00');
  const to = new Date(toIso + 'T00:00:00');
  return Math.round((to.getTime() - from.getTime()) / 86_400_000);
}

function shiftPeriod(period: string, monthOffset: number): string {
  const [y, m] = period.split('-').map(Number);
  const d = new Date(y, m - 1 + monthOffset, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

function monthsBetween(from: Date, to: Date): number {
  return (to.getFullYear() - from.getFullYear()) * 12 + (to.getMonth() - from.getMonth());
}

export interface PaydayEstimate {
  date: string; // "YYYY-MM-DD"
  daysUntil: number;
  /** 'declared' = the user told Finmate directly (Settings, or asked the agent) —
   * always trusted over detection. 'recurring' = a confirmed recurring income pattern
   * (real signal, but only fires after a CSV import). 'estimated' = fallback from the
   * typical day-of-month of past income transactions. */
  source: 'declared' | 'recurring' | 'estimated';
}

/** Projects a day-of-month forward to its next occurrence from `today` (today's own
 * day counts as "next" only if it hasn't passed yet this month). */
function nextOccurrenceOfDay(dayOfMonth: number, today: Date): string {
  const next = new Date(today);
  next.setHours(0, 0, 0, 0);
  next.setDate(dayOfMonth);
  if (next < today) next.setMonth(next.getMonth() + 1);
  return next.toISOString().slice(0, 10);
}

/** Next payday — a user-declared day-of-month (Settings or the agent's
 * set_payday_and_salary tool) always wins; otherwise prefers a confirmed recurring
 * income pattern; otherwise falls back to the most common day-of-month among past
 * income transactions (needs >= 2 to say anything). Returns null when there isn't
 * enough data to estimate honestly. */
export function estimateNextPayday(
  transactions: Transaction[],
  recurring: RecurringTransaction[],
  today: Date = new Date(),
  declaredPaydayDayOfMonth?: number | null
): PaydayEstimate | null {
  const todayStr = today.toISOString().slice(0, 10);

  if (declaredPaydayDayOfMonth) {
    const dateStr = nextOccurrenceOfDay(declaredPaydayDayOfMonth, today);
    return { date: dateStr, daysUntil: daysBetween(todayStr, dateStr), source: 'declared' };
  }

  const nextRecurringIncome = recurring
    .filter(r => r.type === 'thu' && r.status === 'confirmed' && r.next_expected_date >= todayStr)
    .sort((a, b) => a.next_expected_date.localeCompare(b.next_expected_date))[0];
  if (nextRecurringIncome) {
    return {
      date: nextRecurringIncome.next_expected_date,
      daysUntil: daysBetween(todayStr, nextRecurringIncome.next_expected_date),
      source: 'recurring',
    };
  }

  // A linked refund isn't a payday — excluded the same way groupByMonth excludes it
  // from income, so a refund landing near a real payday can't skew the detected day.
  const incomeDays = transactions
    .filter(tx => tx.type === 'thu' && !tx.linked_transaction_id && isRealMoney(tx))
    .map(tx => Number(tx.tx_date.slice(8, 10)));
  if (incomeDays.length < 2) return null;

  const dayCounts = new Map<number, number>();
  for (const d of incomeDays) dayCounts.set(d, (dayCounts.get(d) ?? 0) + 1);
  const typicalDay = [...dayCounts.entries()].sort((a, b) => b[1] - a[1])[0][0];

  const dateStr = nextOccurrenceOfDay(typicalDay, today);
  return { date: dateStr, daysUntil: daysBetween(todayStr, dateStr), source: 'estimated' };
}

export interface CashFlowBreakdown {
  income: number;
  /** Confirmed recurring bills, prorated to a monthly-equivalent amount. */
  essential: number;
  /** Suggested monthly contribution toward active goals that have a deadline. */
  goalTarget: number;
  /** Actual spending this period outside recognized recurring bills. */
  flexible: number;
  /** income - essential - goalTarget - flexible — can go negative if overspent. */
  free: number;
}

const RECURRING_FREQUENCY_MONTHS: Record<RecurringTransaction['frequency'], number> = {
  monthly: 1,
  quarterly: 3,
  yearly: 12,
};

/** Splits the period's cash flow into essential/goals/flexible/free. "Essential" comes
 * from confirmed recurring bills (objectively recurring, not a subjective category
 * guess); "goals" from active goals' required monthly pace toward their deadline. */
export function computeCashFlow(
  transactions: Transaction[],
  recurring: RecurringTransaction[],
  goals: Goal[],
  period: string,
  today: Date = new Date()
): CashFlowBreakdown {
  // refundedTotals is built from the FULL transaction list, not just periodTx — a chi
  // in this period can be refunded by a thu landing in a later period and should still
  // net down here, same as groupByMonth/groupExpensesByCategory above.
  const refundedTotals = refundedTotalsByChiId(transactions);
  const periodTx = transactions.filter(tx => tx.tx_date.startsWith(period) && isRealMoney(tx));
  const income = periodTx.filter(tx => tx.type === 'thu' && !tx.linked_transaction_id).reduce((s, tx) => s + tx.amount, 0);
  const totalExpense = periodTx.filter(tx => tx.type === 'chi').reduce((s, tx) => s + netExpenseAmount(tx, refundedTotals), 0);

  const essential = recurring
    .filter(r => r.type === 'chi' && r.status === 'confirmed')
    .reduce((s, r) => s + Math.round(r.amount / RECURRING_FREQUENCY_MONTHS[r.frequency]), 0);

  const goalTarget = goals.reduce((s, g) => {
    if (!g.deadline) return s;
    const monthsLeft = Math.max(1, monthsBetween(today, new Date(g.deadline + 'T00:00:00')));
    const remaining = Math.max(0, g.target_amount - g.saved_amount);
    return s + Math.round(remaining / monthsLeft);
  }, 0);

  const flexible = Math.max(0, totalExpense - essential);
  const free = income - essential - goalTarget - flexible;

  return { income, essential, goalTarget, flexible, free };
}

export interface SafeToSpend {
  perDay: number;
  daysUntilPayday: number;
  payday: PaydayEstimate;
  /** True when availableBalance (not the monthly cash-flow rate) was the tighter
   * constraint — i.e. money committed to savings goals is the reason perDay is lower
   * than cashFlow.free alone would suggest. */
  limitedByGoalCommitment: boolean;
}

/** Safe daily spend for the rest of the cycle — the "free" slice of cash flow spread
 * evenly over the days left until payday, capped so it never recommends spending more
 * than what's actually available in the wallet once money committed to savings goals
 * (available_balance from GET /wallet — see src/services/wallet.py's
 * get_goal_committed_amount) is accounted for. Null when payday can't be estimated.
 *
 * availableBalance is a snapshot (stock), cashFlow.free is a monthly rate (flow) — the
 * cap intentionally doesn't touch cashFlow.free/goalTarget's own math, it only bounds
 * the final per-day number so a large one-time goal commitment can't be silently
 * ignored just because this month's flow alone would allow more spending. */
export function computeSafeToSpend(
  cashFlow: CashFlowBreakdown, payday: PaydayEstimate | null, availableBalance?: number
): SafeToSpend | null {
  if (!payday) return null;
  const flowPerDay = cashFlow.free / payday.daysUntil;
  const balancePerDay = availableBalance !== undefined ? availableBalance / payday.daysUntil : Infinity;
  const limitedByGoalCommitment = balancePerDay < flowPerDay;
  return {
    perDay: Math.max(0, Math.floor(Math.min(flowPerDay, balancePerDay))),
    daysUntilPayday: payday.daysUntil,
    payday,
    limitedByGoalCommitment,
  };
}

export interface Insight {
  id: string;
  message: string;
  evidence: string;
  action: { label: string; href: string };
}

function daysInMonth(period: string): number {
  const [y, m] = period.split('-').map(Number);
  return new Date(y, m, 0).getDate();
}

/** Evidence-based, actionable notes — never a generic tip, always traceable to a real
 * comparison the user can go verify. Pulls from every data source already on the
 * dashboard (transactions, budgets, goals, recurring bills) rather than just spending
 * pace, so a thinner category history doesn't leave the section empty. Capped so the
 * dashboard stays scannable rather than a wall of alerts. */
export function buildInsights(
  transactions: Transaction[],
  categories: Category[],
  recurring: RecurringTransaction[],
  budgets: Budget[],
  goals: Goal[],
  period: string,
  today: Date = new Date()
): Insight[] {
  const budgetInsights: Insight[] = [];
  const goalInsights: Insight[] = [];
  const paceInsights: Insight[] = [];
  const clusterInsights: Insight[] = [];
  const dayOfMonth = today.getDate();

  // 1) Budget pace — ahead of where the elapsed share of the month would suggest, or
  // already past 90%. Uses budgets already loaded for the selected period.
  const elapsedPct = (dayOfMonth / daysInMonth(period)) * 100;
  for (const b of budgets) {
    if (!b.limit_amount) continue;
    const usedPct = (b.spent / b.limit_amount) * 100;
    if (usedPct >= 90 || usedPct - elapsedPct >= 15) {
      budgetInsights.push({
        id: `budget-${b.id}`,
        message: `Ngân sách ${b.category_name} đã dùng ${Math.round(usedPct)}% dù mới qua ${Math.round(elapsedPct)}% tháng`,
        evidence: `Đã chi ${b.spent.toLocaleString('vi-VN')}đ / hạn mức ${b.limit_amount.toLocaleString('vi-VN')}đ`,
        action: { label: 'Xem ngân sách', href: '/user/budget' },
      });
    }
  }

  // 2) Goal urgency — deadline approaching with a meaningful amount still needed,
  // expressed as a concrete daily rate rather than a vague reminder.
  for (const g of goals) {
    if (!g.deadline) continue;
    const daysLeft = signedDayDiff(today.toISOString().slice(0, 10), g.deadline);
    const remaining = g.target_amount - g.saved_amount;
    if (remaining <= 0 || daysLeft <= 0 || daysLeft > 30) continue;
    goalInsights.push({
      id: `goal-${g.id}`,
      message: `Mục tiêu "${g.name}" còn ${daysLeft} ngày, cần ${Math.ceil(remaining / daysLeft).toLocaleString('vi-VN')}đ/ngày để hoàn thành đúng hạn`,
      evidence: `Đã tiết kiệm ${g.saved_amount.toLocaleString('vi-VN')}đ / mục tiêu ${g.target_amount.toLocaleString('vi-VN')}đ`,
      action: { label: 'Xem mục tiêu', href: '/user/goals' },
    });
  }

  // 3) Category spending pace vs. recent history — only 1 prior period with data
  // needed (not 2), and a lower bar (15%), so newer accounts still get a signal.
  const spentByCatUpToToday = (p: string) =>
    groupExpensesByCategory(
      transactions.filter(tx => tx.tx_date.startsWith(p) && Number(tx.tx_date.slice(8, 10)) <= dayOfMonth),
      categories
    );
  const currentByCat = spentByCatUpToToday(period);
  const priorPeriods = [1, 2, 3].map(offset => shiftPeriod(period, -offset));
  for (const cat of currentByCat.slice(0, 5)) {
    if (cat.categoryId === null || cat.value <= 0) continue;
    const priorValues = priorPeriods
      .map(p => spentByCatUpToToday(p).find(c => c.categoryId === cat.categoryId)?.value ?? 0)
      .filter(v => v > 0);
    if (priorValues.length < 1) continue;
    const avg = priorValues.reduce((s, v) => s + v, 0) / priorValues.length;
    const changePct = avg > 0 ? Math.round(((cat.value - avg) / avg) * 100) : 0;
    if (changePct >= 15) {
      paceInsights.push({
        id: `pace-${cat.categoryId}`,
        message: `${cat.name} đang cao hơn nhịp bình thường ${changePct}%`,
        evidence: `Tính đến ngày ${dayOfMonth}: đã chi ${cat.value.toLocaleString('vi-VN')}đ, trung bình cùng kỳ ${priorValues.length} tháng trước là ${Math.round(avg).toLocaleString('vi-VN')}đ`,
        action: { label: 'Xem giao dịch', href: `/user/transactions?category=${encodeURIComponent(cat.name)}&type=chi&period=${period}` },
      });
    }
  }

  // 4) Recurring bills clustering — within a 3-day window of each other, not just an
  // exact same-day match, since bill dates rarely line up to the day.
  const upcoming = recurring
    .filter(r => r.status === 'confirmed' && r.next_expected_date >= period)
    .sort((a, b) => a.next_expected_date.localeCompare(b.next_expected_date));
  for (let i = 0; i < upcoming.length; i++) {
    const cluster = upcoming.filter(
      r => Math.abs(signedDayDiff(upcoming[i].next_expected_date, r.next_expected_date)) <= 3
    );
    if (cluster.length >= 2) {
      const [, m, d] = upcoming[i].next_expected_date.split('-');
      const total = cluster.reduce((s, r) => s + r.amount, 0);
      clusterInsights.push({
        id: `cluster-${upcoming[i].next_expected_date}`,
        message: `${cluster.length} khoản định kỳ cùng đến hạn quanh ngày ${d}/${m}`,
        evidence: `${cluster.map(r => r.description).join(', ')} — tổng ${total.toLocaleString('vi-VN')}đ`,
        action: { label: 'Xem ngân sách', href: '/user/budget' },
      });
      break; // one clustering insight is enough, avoid repeating overlapping windows
    }
  }

  const insights = [...budgetInsights, ...goalInsights, ...paceInsights, ...clusterInsights];

  return insights.slice(0, 5);
}
