// Same-origin (relative) — next.config.ts rewrites /api/* to the real backend
// server-side, so the browser only ever talks to this app's own origin. Keeps the
// auth cookie first-party instead of third-party, which some mobile browsers
// silently block regardless of SameSite=None/Secure being set correctly.
const API_BASE_URL = '';

// Still `instanceof Error`, so every existing `err instanceof Error ? err.message : ...`
// call site keeps working unchanged — `.status` is there for callers that need to branch
// on a specific HTTP status (e.g. 429 login-lockout) instead of string-matching the message.
export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function parseErrorDetail(res: Response): Promise<string> {
  const text = await res.text().catch(() => '');
  try {
    const parsed = JSON.parse(text);
    if (typeof parsed?.detail === 'string') return parsed.detail;
  } catch {
    // not JSON — fall back to raw text
  }
  return text || `Request failed (${res.status})`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include', // send/receive the httpOnly session cookie
    ...init,
  });

  if (!res.ok) throw new ApiError(await parseErrorDetail(res), res.status);
  if (res.status === 204) return undefined as T;
  return res.json();
}

// Returns raw audio bytes, not JSON — can't reuse request()'s res.json().
export async function requestTts(text: string): Promise<Blob> {
  const res = await fetch(`${API_BASE_URL}/api/v1/tts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ text }),
  });
  if (!res.ok) throw new ApiError(await parseErrorDetail(res), res.status);
  return res.blob();
}

// No Content-Type header here — the browser sets the multipart boundary automatically for FormData.
async function uploadFile<T>(path: string, formData: FormData): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    credentials: 'include',
    body: formData,
  });

  if (!res.ok) throw new ApiError(await parseErrorDetail(res), res.status);
  return res.json();
}

function toQueryString(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

// ---- Auth ----

export type AuthRole = 'user' | 'admin';
export type AdminRole = 'super_admin' | 'reviewer' | 'read_only';

export interface AuthUser {
  id: number;
  full_name: string;
  email: string | null;
  phone: string | null;
  avatar_url: string | null;
  auth_provider: 'password' | 'google' | 'phone';
  role: AuthRole;
  admin_role: AdminRole | null;
  payday_day_of_month: number | null;
  expected_salary_amount: number | null;
}

export interface OtpChallenge {
  challenge_id: number;
  destination_hint: string;
  expires_in_seconds: number;
  debug_otp: string | null;
}

export async function loginWithGoogle(credential: string): Promise<AuthUser> {
  return request('/api/v1/auth/google/login', {
    method: 'POST', body: JSON.stringify({ credential }),
  });
}

export async function requestEmailRegistrationOtp(fullName: string, email: string, password: string): Promise<OtpChallenge> {
  return request('/api/v1/auth/email/request-otp', {
    method: 'POST', body: JSON.stringify({ full_name: fullName, email, password }),
  });
}

export async function verifyRegistrationOtp(challengeId: number, code: string): Promise<AuthUser> {
  return request('/api/v1/auth/otp/verify', {
    method: 'POST', body: JSON.stringify({ challenge_id: challengeId, code }),
  });
}

export async function requestPasswordResetOtp(identifier: string): Promise<OtpChallenge> {
  return request('/api/v1/auth/forgot-password/request-otp', {
    method: 'POST', body: JSON.stringify({ identifier }),
  });
}

export async function resetForgottenPassword(challengeId: number, code: string, newPassword: string): Promise<void> {
  return request('/api/v1/auth/forgot-password/reset', {
    method: 'POST', body: JSON.stringify({ challenge_id: challengeId, code, new_password: newPassword }),
  });
}

export async function apiLogin(email: string, password: string): Promise<AuthUser> {
  return request('/api/v1/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) });
}

export async function apiLogout(): Promise<void> {
  return request('/api/v1/auth/logout', { method: 'POST' });
}

export async function apiUpdateProfile(payload: { full_name?: string; email?: string; payday_day_of_month?: number | null; expected_salary_amount?: number | null }): Promise<AuthUser> {
  return request('/api/v1/auth/me', { method: 'PATCH', body: JSON.stringify(payload) });
}

export async function apiChangePassword(currentPassword: string, newPassword: string): Promise<void> {
  return request('/api/v1/auth/change-password', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
}

export async function apiGetMe(): Promise<AuthUser> {
  return request('/api/v1/auth/me');
}

// ---- Chat ----

export interface UserInputRequest {
  input_type: 'date' | 'choice' | 'amount' | 'confirm';
  prompt: string;
  options: string[] | null;
}

export interface ChartPoint {
  label: string;
  value: number | null;
  income: number | null;
  expense: number | null;
  target: number | null;
  color: string | null;
}

export interface ChartData {
  chart_type: 'pie' | 'bar' | 'line';
  title: string;
  data: ChartPoint[];
}

export interface WebCitation {
  title: string;
  url: string;
  cited_text: string | null;
  source_tier: 'official' | 'academic' | 'nonprofit' | 'standard' | 'internal';
}

export interface DashboardSummary {
  period: string;
  income: number;
  expense: number;
  balance: number;
  savings_rate: number | null;
  top_category: { name: string; amount: number } | null;
  budget: { total: number; over_limit: number };
  goals: { count: number; total_saved: number; total_target: number };
}

export interface BudgetCard {
  category: string;
  icon: string;
  color: string;
  period: string;
  spent: number;
  limit: number;
  remaining: number;
  days_left: number;
}

export interface GoalSimulationPoint {
  month: string;
  projected_saved: number;
}

export interface GoalProjection {
  goal_name: string;
  icon: string;
  target_amount: number;
  saved_amount: number;
  remaining: number;
  months_needed: number | null;
  timeline: GoalSimulationPoint[];
}

export interface GoalSimulation {
  avg_income: number;
  avg_expense: number;
  current_net: number;
  extra_monthly_savings: number;
  new_net: number;
  horizon_months: number;
  projections: GoalProjection[];
}

export interface TransactionListItem {
  code: string;
  tx_date: string;
  description: string;
  category_name: string | null;
  type: TxType;
  amount: number;
  linked_transaction_id: number | null;
}

export interface TransactionListData {
  transactions: TransactionListItem[];
  // Pre-netted by the backend against linked refunds (see routes.py's
  // _attach_netted_totals) — null only for older cached chat history saved before this
  // field existed, in which case the widget falls back to summing raw amounts itself.
  total_chi_net: number | null;
  total_thu_net: number | null;
}

export interface TransactionDetail {
  code: string;
  tx_date: string;
  description: string;
  category_name: string | null;
  type: TxType;
  amount: number;
  payment_method: string | null;
  note: string | null;
  status: string;
  source: string;
  created_at: string;
}

export interface TopExpenseCompare {
  current_label: string;
  current: TransactionListItem;
  previous_label: string | null;
  previous: TransactionListItem | null;
  pct_change: number | null;
}

export interface SpendingPersonality {
  period_label: string;
  top_category_name: string | null;
  top_category_pct: number | null;
  weekend_pct: number | null;
  volatility_pct: number | null;
  savings_rate: number | null;
  late_night_pct: number | null;
  late_night_sample_size: number;
}

export interface ChatResponse {
  session_id: number;
  used_fallback_model: string | null;
  response: string;
  analysis: string;
  message_id: number | null;
  proposal_ids: number[];
  user_input_request: UserInputRequest | null;
  chart_data: ChartData | null;
  dashboard_data: DashboardSummary | null;
  budget_card: BudgetCard | null;
  goal_simulation: GoalSimulation | null;
  transaction_list: TransactionListData | null;
  transaction_detail: TransactionDetail | null;
  top_expense_compare: TopExpenseCompare | null;
  spending_personality: SpendingPersonality | null;
  suggested_replies: string[];
  citations: WebCitation[];
}

export async function sendChatMessage(
  message: string, sessionId?: number | null, voiceMode?: boolean, chartContext?: ChartData | null,
): Promise<ChatResponse> {
  return request('/api/v1/chat', {
    method: 'POST',
    body: JSON.stringify({
      message, session_id: sessionId ?? null, voice_mode: voiceMode ?? false, chart_context: chartContext ?? null,
    }),
  });
}

// The OCR/CSV-import preview flow in ai-chat runs its own extraction call and never
// goes through sendChatMessage — this records that exchange (and creates/continues a
// session for it, same rule as sendChatMessage's sessionId) so it isn't silently lost
// on reload, especially when it's the very first message of a new conversation.
// ocrResult/csvPreview (at most one) get replayed as a read-only recap card on reload —
// see messageFromRow's `historical` flag in ai-chat/page.tsx for why it's never
// editable/save-able again once reloaded.
export async function logChatTurn(
  userContent: string, aiContent: string, sessionId?: number | null,
  ocrResult?: OcrScanResult | null, csvPreview?: CsvImportPreview | null, imageUrl?: string | null,
): Promise<{ session_id: number }> {
  return request('/api/v1/chat/log-turn', {
    method: 'POST',
    body: JSON.stringify({
      session_id: sessionId ?? null, user_content: userContent, ai_content: aiContent,
      ocr_result: ocrResult ?? null, csv_preview: csvPreview ?? null, image_url: imageUrl ?? null,
    }),
  });
}

export type ChatMessageRole = 'user' | 'ai';

export interface ChatMessageOut {
  id: number;
  role: ChatMessageRole;
  content: string;
  // One entry per pending-or-resolved proposal this AI turn created — a turn describing
  // several expenses at once ("60k xăng, 30k trà chanh, 3k gửi xe") creates one proposal
  // per expense, not just one. approval is looked up fresh on every history load.
  proposals: { id: number; approval: 'pending' | 'approved' | 'rejected' | null; result_transaction_id: number | null }[];
  feedback: 'up' | 'down' | null;
  created_at: string;
  // Whichever ONE widget this message rendered live (see backend _pick_single_widget) —
  // persisted so reloading history shows it again instead of just the text.
  chart_data: ChartData | null;
  dashboard_data: DashboardSummary | null;
  budget_card: BudgetCard | null;
  goal_simulation: GoalSimulation | null;
  transaction_list: TransactionListData | null;
  transaction_detail: TransactionDetail | null;
  top_expense_compare: TopExpenseCompare | null;
  spending_personality: SpendingPersonality | null;
  // Same widget replay, for a turn logged via logChatTurn (OCR/CSV-import preview).
  ocr_result: OcrScanResult | null;
  csv_preview: CsvImportPreview | null;
  // The real, persisted URL for a USER message's attached picture (see uploadChatImage)
  // — re-shows the actual photo on history reload instead of a raw filename.
  image_url: string | null;
  // Persisted so the "Nguồn tham khảo" sidebar re-shows this message's sources on
  // history reload instead of going empty.
  citations: WebCitation[];
}

export interface ChatSessionOut {
  id: number;
  // None until the session's first message arrives (see backend ChatSession.title).
  title: string | null;
  created_at: string;
  updated_at: string;
}

export async function listChatSessions(): Promise<ChatSessionOut[]> {
  return request('/api/v1/chat/sessions');
}

export async function createChatSession(): Promise<ChatSessionOut> {
  return request('/api/v1/chat/sessions', { method: 'POST' });
}

export async function getChatSessionMessages(sessionId: number): Promise<ChatMessageOut[]> {
  return request(`/api/v1/chat/sessions/${sessionId}/messages`);
}

export async function deleteChatSession(sessionId: number): Promise<void> {
  return request(`/api/v1/chat/sessions/${sessionId}`, { method: 'DELETE' });
}

export async function setMessageFeedback(messageId: number, feedback: 'up' | 'down' | null): Promise<ChatMessageOut> {
  return request(`/api/v1/chat/history/${messageId}/feedback`, { method: 'PATCH', body: JSON.stringify({ feedback }) });
}

// ---- HITL Proposals ----

export type ApprovalStatus = 'pending' | 'approved' | 'rejected';

export interface Proposal {
  id: number;
  user_id: number | null;
  action: string;
  old_value: string | null;
  new_value: string | null;
  category_name: string | null;
  approval: ApprovalStatus;
  result: string;
  created_at: string;
  // Set only once approved and only for a "create_transaction" proposal — powers the
  // chat UI's "Xem giao dịch" link straight to the real row.
  result_transaction_id: number | null;
}

export async function getProposal(id: number): Promise<Proposal> {
  return request(`/api/v1/proposals/${id}`);
}

export async function approveProposal(id: number): Promise<Proposal> {
  return request(`/api/v1/proposals/${id}/approve`, { method: 'POST' });
}

export async function rejectProposal(id: number): Promise<Proposal> {
  return request(`/api/v1/proposals/${id}/reject`, { method: 'POST' });
}

// ---- Categories ----

export type TxType = 'chi' | 'thu';

export interface Category {
  id: number;
  name: string;
  icon: string;
  color: string;
  type: TxType;
  is_default: boolean;
  user_id: number | null; // null = danh mục chung; có giá trị = danh mục riêng của user đó
}

export async function listCategories(type?: TxType): Promise<Category[]> {
  return request(`/api/v1/categories${toQueryString({ type })}`);
}

export async function createCategory(payload: { name: string; icon?: string; color?: string; type: TxType }): Promise<Category> {
  return request('/api/v1/categories', { method: 'POST', body: JSON.stringify(payload) });
}

export async function deleteCategory(id: number): Promise<void> {
  return request(`/api/v1/categories/${id}`, { method: 'DELETE' });
}

// ---- Memory (things Finmate AI has remembered about you) ----

export interface UserMemory {
  id: number;
  content: string;
  created_at: string;
}

export async function listMemories(): Promise<UserMemory[]> {
  return request('/api/v1/memories');
}

export async function deleteMemory(id: number): Promise<void> {
  return request(`/api/v1/memories/${id}`, { method: 'DELETE' });
}

// ---- Transactions ----

export type TxStatus = 'hoan_thanh' | 'cho_xu_ly' | 'that_bai';

export type ClassificationStatus = 'classified' | 'needs_review' | 'failed' | 'skipped';

export interface Transaction {
  id: number;
  user_id: number;
  category_id: number | null;
  bank_account_id: number | null;
  cash_account_id: number | null;
  tx_date: string;
  description: string;
  type: TxType;
  amount: number;
  payment_method: string | null;
  note: string | null;
  status: TxStatus;
  source: string;
  reference_code: string | null;
  classification_confidence: number | null;
  classification_status: ClassificationStatus | null;
  merchant: string | null;
  linked_transaction_id: number | null;
  is_internal_transfer: boolean;
  created_at: string;
}

export interface TransactionInput {
  tx_date: string;
  description: string;
  type: TxType;
  category_id?: number | null;
  amount: number;
  payment_method?: string | null;
  note?: string | null;
  is_cash?: boolean;
  linked_transaction_id?: number | null;
  is_internal_transfer?: boolean;
}

// Stages which transaction rows the Transactions page should scroll to and highlight
// on its next load (see that page's own read of this key) — callers still do the
// actual `router.push('/user/transactions')` themselves right after. One shared key
// (a JSON array, even for a single id) instead of one-off ad-hoc keys per caller.
const HIGHLIGHT_TRANSACTIONS_KEY = 'finmate:highlightTransactionIds';
export function stageTransactionHighlight(ids: number[]) {
  sessionStorage.setItem(HIGHLIGHT_TRANSACTIONS_KEY, JSON.stringify(ids));
}
export function consumeStagedTransactionHighlight(): number[] {
  const raw = sessionStorage.getItem(HIGHLIGHT_TRANSACTIONS_KEY);
  sessionStorage.removeItem(HIGHLIGHT_TRANSACTIONS_KEY);
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((x): x is number => typeof x === 'number') : [];
  } catch {
    return [];
  }
}

export async function listTransactions(
  filters: { type?: TxType; category_id?: number; search?: string; page?: number; per_page?: number } = {}
): Promise<Transaction[]> {
  return request(`/api/v1/transactions${toQueryString(filters)}`);
}

export async function createTransaction(payload: TransactionInput): Promise<Transaction> {
  return request('/api/v1/transactions', { method: 'POST', body: JSON.stringify(payload) });
}

export async function updateTransaction(id: number, payload: Partial<TransactionInput>): Promise<Transaction> {
  return request(`/api/v1/transactions/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
}

export async function deleteTransaction(id: number): Promise<void> {
  return request(`/api/v1/transactions/${id}`, { method: 'DELETE' });
}

// ---- Budgets ----

export interface Budget {
  id: number;
  user_id: number;
  category_id: number;
  category_name: string;
  period: string;
  limit_amount: number;
  spent: number;
}

export async function listBudgets(period: string): Promise<Budget[]> {
  return request(`/api/v1/budgets${toQueryString({ period })}`);
}

export async function createBudget(payload: { category_id: number; period: string; limit_amount: number }): Promise<Budget> {
  return request('/api/v1/budgets', { method: 'POST', body: JSON.stringify(payload) });
}

export async function updateBudget(id: number, limitAmount: number): Promise<Budget> {
  return request(`/api/v1/budgets/${id}`, { method: 'PUT', body: JSON.stringify({ limit_amount: limitAmount }) });
}

export async function deleteBudget(id: number): Promise<void> {
  return request(`/api/v1/budgets/${id}`, { method: 'DELETE' });
}

export interface OverallBudget {
  id: number;
  user_id: number;
  period: string;
  limit_amount: number;
  spent: number;
}

export async function getOverallBudget(period: string): Promise<OverallBudget | null> {
  return request(`/api/v1/budgets/overall${toQueryString({ period })}`);
}

export async function upsertOverallBudget(period: string, limitAmount: number): Promise<OverallBudget> {
  return request('/api/v1/budgets/overall', { method: 'PUT', body: JSON.stringify({ period, limit_amount: limitAmount }) });
}

export async function deleteOverallBudget(id: number): Promise<void> {
  return request(`/api/v1/budgets/overall/${id}`, { method: 'DELETE' });
}

// ---- Goals ----

export interface Goal {
  id: number;
  user_id: number;
  name: string;
  icon: string;
  target_amount: number;
  saved_amount: number;
  deadline: string | null;
  created_at: string;
  // Only ever set right after POST /goals — advisory, never blocks creation. null on
  // every other response (list/update).
  feasibility_warning: string | null;
}

export async function listGoals(): Promise<Goal[]> {
  return request('/api/v1/goals');
}

export async function createGoal(payload: {
  name: string;
  icon?: string;
  target_amount: number;
  deadline?: string | null;
}): Promise<Goal> {
  return request('/api/v1/goals', { method: 'POST', body: JSON.stringify(payload) });
}

export async function contributeToGoal(id: number, amount: number): Promise<Goal> {
  return request(`/api/v1/goals/${id}/contribute`, { method: 'PATCH', body: JSON.stringify({ amount }) });
}

export async function updateGoal(id: number, payload: { name?: string; icon?: string; target_amount?: number; deadline?: string | null }): Promise<Goal> {
  return request(`/api/v1/goals/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
}

export async function deleteGoal(id: number): Promise<void> {
  return request(`/api/v1/goals/${id}`, { method: 'DELETE' });
}

// ---- Admin: Users ----

export type Role = 'user' | 'admin';
export type AccountStatus = 'active' | 'locked';

export interface AdminUser {
  id: number;
  full_name: string;
  email: string | null;
  role: Role;
  admin_role: AdminRole | null;
  status: AccountStatus;
  created_at: string;
  tier: SubscriptionTier;
  pending_upgrade_request_tier: SubscriptionTier | null;
}

export async function adminListUsers(): Promise<AdminUser[]> {
  return request('/api/v1/admin/users');
}

// Granting/changing a tier here also auto-resolves any pending self-service upgrade
// request from that user (backend-side — see PUT /admin/users/{id}/subscription).
export async function adminUpdateUserSubscription(id: number, tier: SubscriptionTier): Promise<Subscription> {
  return request(`/api/v1/admin/users/${id}/subscription`, { method: 'PUT', body: JSON.stringify({ tier }) });
}

export async function adminUpdateUserStatus(id: number, status: AccountStatus): Promise<AdminUser> {
  return request(`/api/v1/admin/users/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) });
}

export async function adminUpdateUserAccess(id: number, role: Role, adminRole: AdminRole | null): Promise<AdminUser> {
  return request(`/api/v1/admin/users/${id}/access`, {
    method: 'PATCH', body: JSON.stringify({ role, admin_role: adminRole }),
  });
}

// ---- Admin: Stats ----

export interface AgentCallsByDay {
  day: string;
  calls: number;
  errors: number;
  cost_usd: number;
}

export interface AdminStats {
  total_users: number;
  total_transactions: number;
  total_agent_calls: number;
  agent_calls_today: number;
  tool_success_rate: number;
  avg_latency_ms: number | null;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
  latency_p99_ms: number | null;
  error_rate: number;
  calls_by_day: AgentCallsByDay[];
  errors_by_category_today: Record<string, number>;
  api_status: string;
  ai_model_status: string;
  circuit_state: string;
  ai_model_name: string;
  database_status: string;
  cost_today_usd: number | null;
  cost_total_usd: number | null;
  feedback_up: number;
  feedback_down: number;
  feedback_rate: number;
}

export async function adminGetStats(): Promise<AdminStats> {
  return request('/api/v1/admin/stats');
}

export interface ToolStat {
  tool_name: string;
  call_count: number;
  success_count: number;
  success_rate: number;
  avg_duration_ms: number;
}

export async function adminGetToolStats(): Promise<ToolStat[]> {
  return request('/api/v1/admin/tool-stats');
}

// ---- Admin: System & User Monitoring ----

export interface UserMetricsPoint {
  day: string;
  new_users: number;
  active_users: number;
}

export interface UserMetrics {
  daily: UserMetricsPoint[];
  total_users: number;
  active_7d: number;
  active_30d: number;
  inactive_users: number;
}

export type UserMetricsGranularity = 'day' | 'week' | 'month';

export async function adminGetUserMetrics(granularity: UserMetricsGranularity = 'day', periods = 30): Promise<UserMetrics> {
  return request(`/api/v1/admin/user-metrics${toQueryString({ granularity, periods })}`);
}

export interface FeatureUsageItem {
  feature: string;
  count: number;
}

export interface FeatureUsage {
  items: FeatureUsageItem[];
}

export async function adminGetFeatureUsage(): Promise<FeatureUsage> {
  return request('/api/v1/admin/feature-usage');
}

export interface RevenuePlanBreakdown {
  plan: string;
  subscribers: number;
  price: number;
  revenue: number;
}

export interface RevenuePeriodPoint {
  period: string;
  subscriptions: number;
  revenue: number;
}

export interface RevenueSubscriber {
  user_id: number;
  full_name: string;
  email_masked: string | null;
  plan: string;
  price: number;
  subscribed_since: string;
}

export interface RevenueMock {
  is_mock: boolean;
  total_revenue: number;
  total_subscriptions: number;
  by_plan: RevenuePlanBreakdown[];
  by_period: RevenuePeriodPoint[];
  subscribers: RevenueSubscriber[];
}

export async function adminGetRevenue(): Promise<RevenueMock> {
  return request('/api/v1/admin/revenue');
}

// ---- Admin: AI Oversight ----

export interface ProposalTypeCount {
  type: string;
  count: number;
}

export interface ToolFailureSample {
  tool_name: string;
  error_message: string;
  error_category: string | null;
  created_at: string;
}

export interface ToolHealthTrendDay {
  day: string;
  calls: number;
  failures: number;
}

export interface FeedbackTrendDay {
  day: string;
  up: number;
  down: number;
}

export interface RagZeroResultQuery {
  tool_name: string;
  query: string;
  created_at: string;
}

export interface RagToolBreakdown {
  tool_name: string;
  query_count: number;
  zero_result_count: number;
  zero_result_rate: number;
}

export interface AiOversight {
  needs_review_count: number;
  classified_count: number;
  classification_avg_confidence: number | null;
  needs_review_by_source: ProposalTypeCount[];
  proposals_total: number;
  proposals_approved: number;
  proposals_rejected: number;
  proposals_pending: number;
  approval_rate: number | null;
  proposals_by_type: ProposalTypeCount[];
  tool_health_trend: ToolHealthTrendDay[];
  top_failing_tools: ToolStat[];
  slowest_tools: ToolStat[];
  recent_tool_failures: ToolFailureSample[];
  feedback_trend: FeedbackTrendDay[];
  month_to_date_cost_usd: number | null;
  projected_month_cost_usd: number | null;
  rag_query_count: number;
  rag_zero_result_count: number;
  rag_zero_result_rate: number | null;
  rag_by_tool: RagToolBreakdown[];
  rag_top_cited_docs: ProposalTypeCount[];
  rag_never_cited_docs: string[];
  rag_recent_zero_result_queries: RagZeroResultQuery[];
}

export async function adminGetAiOversight(): Promise<AiOversight> {
  return request('/api/v1/admin/ai-oversight');
}

// ---- Admin: Logs ----

export interface AdminAuditLog {
  id: number;
  user_id: number | null;
  user_email: string | null;
  actor_user_id: number | null;
  actor_email: string | null;
  action: string;
  old_value: string | null;
  new_value: string | null;
  source: string;
  approval: ApprovalStatus;
  result: string;
  review_notes: string | null;
  created_at: string;
}

export async function adminListAuditLogs(approval?: ApprovalStatus): Promise<AdminAuditLog[]> {
  return request(`/api/v1/admin/audit-logs${toQueryString({ approval })}`);
}

export type AgentLogStatus = 'success' | 'error';

export interface AgentLog {
  id: number;
  user_id: number | null;
  request_id: string | null;
  request_type: string;
  model: string;
  prompt_version: string | null;
  agent_version: string | null;
  tool_calls: string | null;
  tokens: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  cost_usd: number | null;
  latency_ms: number | null;
  status: AgentLogStatus;
  error_message: string | null;
  flagged_injection: boolean;
  injection_patterns: string | null;
  created_at: string;
}

export async function adminListAgentLogs(status?: AgentLogStatus, flaggedInjection?: boolean): Promise<AgentLog[]> {
  return request(`/api/v1/admin/agent-logs${toQueryString({ status, flagged_injection: flaggedInjection })}`);
}

export interface AgentToolCallDetail {
  id: number;
  tool_name: string;
  duration_ms: number;
  success: boolean;
  error_message: string | null;
  created_at: string;
}

export interface AgentLogDetail extends AgentLog {
  user_ref: string | null;
  tool_call_details: AgentToolCallDetail[];
}

export async function adminGetAgentLogDetail(id: number): Promise<AgentLogDetail> {
  return request(`/api/v1/admin/agent-logs/${id}`);
}

// ---- Admin: Human review ----

export interface ReviewCategory {
  id: number;
  name: string;
  icon: string;
  type: 'chi' | 'thu';
}

export interface ReviewQueueItem {
  id: number;
  user_ref: string;
  tx_date: string;
  description_masked: string;
  type: 'chi' | 'thu';
  amount: number;
  source: string;
  classification_confidence: number | null;
  current_category_id: number | null;
  created_at: string;
}

export interface ReviewQueue {
  items: ReviewQueueItem[];
  categories: ReviewCategory[];
}

export async function adminGetReviewQueue(): Promise<ReviewQueue> {
  return request('/api/v1/admin/review-queue');
}

export async function adminResolveReviewItem(id: number, categoryId: number, notes: string): Promise<ReviewQueueItem> {
  return request(`/api/v1/admin/review-queue/${id}/resolve`, {
    method: 'POST', body: JSON.stringify({ category_id: categoryId, notes }),
  });
}

// ---- Admin: Operations ----

export interface OpsAlert {
  key: string;
  label: string;
  status: 'normal' | 'warning' | 'critical' | 'unknown';
  value: number | null;
  threshold: number | null;
  unit: string;
  message: string;
}

export interface OpsStatus {
  alerts: OpsAlert[];
  active_count: number;
  email_configured: boolean;
  checked_at: string;
}

export async function adminGetOpsStatus(): Promise<OpsStatus> {
  return request('/api/v1/admin/ops-status');
}

export interface AlertHistoryEntry {
  id: number;
  key: string;
  label: string;
  event: 'fired' | 'cleared';
  status: string;
  value: number | null;
  threshold: number | null;
  unit: string | null;
  message: string;
  created_at: string;
}

export async function adminGetAlertHistory(): Promise<AlertHistoryEntry[]> {
  return request('/api/v1/admin/alert-history');
}

export interface ChatEnabled {
  chat_enabled: boolean;
  updated_at: string | null;
  updated_by_email: string | null;
  disabled_reason: 'manual' | 'auto:cost_limit' | null;
}

export async function adminGetChatEnabled(): Promise<ChatEnabled> {
  return request('/api/v1/admin/system-settings/chat-enabled');
}

export async function adminSetChatEnabled(chatEnabled: boolean): Promise<ChatEnabled> {
  return request('/api/v1/admin/system-settings/chat-enabled', {
    method: 'PATCH', body: JSON.stringify({ chat_enabled: chatEnabled }),
  });
}

export interface CostCircuitBreaker {
  limit_usd: number | null;
  daily_cost_usd: number;
}

export async function adminGetCostCircuitBreaker(): Promise<CostCircuitBreaker> {
  return request('/api/v1/admin/system-settings/cost-circuit-breaker');
}

export async function adminSetCostCircuitBreaker(limitUsd: number | null): Promise<CostCircuitBreaker> {
  return request('/api/v1/admin/system-settings/cost-circuit-breaker', {
    method: 'PATCH', body: JSON.stringify({ limit_usd: limitUsd }),
  });
}

// ---- Admin: Demo data ----

export interface DemoDataStatus {
  seeded: boolean;
  users: number;
  transactions: number;
  budgets: number;
  goals: number;
  stale: boolean;
}

export interface DemoDataResult {
  users: number;
  categories: number;
  transactions: number;
  budgets: number;
  goals: number;
  already_seeded: boolean;
}

export async function adminGetDemoDataStatus(): Promise<DemoDataStatus> {
  return request('/api/v1/admin/demo-data/status');
}

export async function adminSeedDemoData(): Promise<DemoDataResult> {
  return request('/api/v1/admin/demo-data/seed', { method: 'POST' });
}

export async function adminResetDemoData(): Promise<{ deleted: Record<string, number> }> {
  return request('/api/v1/admin/demo-data/reset', { method: 'POST' });
}

// ---- Notifications ----

export type NotificationType = 'budget_warning' | 'budget_exceeded' | 'goal_milestone' | 'goal_completed';
export type NotificationSeverity = 'info' | 'warning' | 'danger';

export interface Notification {
  id: number;
  type: NotificationType;
  title: string;
  body: string;
  severity: NotificationSeverity;
  ref_type: string;
  ref_id: number | null;
  read_at: string | null;
  created_at: string;
}

export async function listNotifications(unreadOnly?: boolean): Promise<Notification[]> {
  return request(`/api/v1/notifications${toQueryString({ unread_only: unreadOnly ? 'true' : undefined })}`);
}

export async function markNotificationRead(id: number): Promise<Notification> {
  return request(`/api/v1/notifications/${id}/read`, { method: 'PATCH' });
}

export async function markAllNotificationsRead(): Promise<void> {
  return request('/api/v1/notifications/read-all', { method: 'PATCH' });
}

// ---- AI usage ----

export interface UsageByDay {
  day: string;
  calls: number;
  tokens: number;
}

export interface UsageSummary {
  period: string;
  model_name: string;
  calls_this_month: number;
  tokens_this_month: number;
  prompt_tokens_this_month: number;
  cached_tokens_this_month: number;
  calls_total: number;
  tokens_total: number;
  cost_usd_this_month: number | null;
  cost_usd_total: number | null;
  success_rate_this_month: number;
  avg_latency_ms_this_month: number | null;
  by_day: UsageByDay[];
}

export async function getUsageSummary(): Promise<UsageSummary> {
  return request('/api/v1/usage/summary');
}

export type SubscriptionTier = 'free' | 'plus' | 'pro';
export type BillingCycle = 'monthly' | 'yearly';

export interface Subscription {
  tier: SubscriptionTier;
  status: 'active' | 'expired';
  billing_cycle: BillingCycle;
  current_period_end: string | null;
  // Only set for the tier they're relevant to — e.g. a Plus/Pro user has no
  // chat_used_today (that's a Free-only daily cap), a non-Pro user has no voice fields.
  chat_used_today: number | null;
  chat_limit_today: number | null;
  chat_used_this_month: number | null;
  chat_limit_this_month: number | null;
  voice_minutes_used_this_month: number | null;
  voice_minutes_limit_this_month: number | null;
  // Legacy field from before self-service went instant — only ever set if an admin
  // manually creates a request; the settings page's own upgrade/downgrade flow never
  // leaves one pending anymore (requestSubscriptionUpgrade below applies right away).
  pending_upgrade_request_tier: SubscriptionTier | null;
}

// No payment gateway yet — this only ever reflects a tier granted by demo seed data,
// self-service (requestSubscriptionUpgrade below), or an admin override.
export async function getSubscription(): Promise<Subscription> {
  return request('/api/v1/subscription');
}

// Self-service plan switch — applies immediately (no admin approval), since there's no
// payment gateway yet and every tier should be free to try. An admin can still override
// a user's plan by hand via the admin accounts page (PUT /admin/users/{id}/subscription).
export async function requestSubscriptionUpgrade(
  tier: SubscriptionTier, billingCycle: BillingCycle = 'monthly'
): Promise<Subscription> {
  const subscription = await request<Subscription>('/api/v1/subscription/upgrade-request', {
    method: 'POST', body: JSON.stringify({ tier, billing_cycle: billingCycle }),
  });
  // Tells UserSidebarLayout's own subscription state (a separate component tree) to
  // refetch, so its tier badge doesn't keep showing the plan the user just left.
  window.dispatchEvent(new Event('subscription-changed'));
  return subscription;
}

// The plans modal (components/PlansModal.tsx) lives once in UserSidebarLayout so it can
// overlay the whole app shell — any page below it (e.g. Settings' "Đổi gói" button) opens
// it through this event instead of holding its own copy of the modal.
export const PLANS_MODAL_EVENT = 'open-plans-modal';
export function openPlansModal() {
  window.dispatchEvent(new Event(PLANS_MODAL_EVENT));
}

// ---- CSV Import ----

export interface CsvImportRow {
  row_number: number;
  tx_date: string | null;
  tx_time: string | null;
  description: string | null;
  type: TxType | null;
  amount: number | null;
  category_name: string | null;
  matched_category_id: number | null;
  suggested_category_id: number | null;
  suggestion_confidence: number | null;
  suggested_merchant: string | null;
  note: string | null;
  valid: boolean;
  error: string | null;
}

export interface CsvImportPreview {
  total: number;
  valid_count: number;
  invalid_count: number;
  rows: CsvImportRow[];
}

export async function previewCsvImport(file: File): Promise<CsvImportPreview> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('auto_categorize', 'true');
  return uploadFile('/api/v1/transactions/import-csv/preview', formData);
}

export interface CsvImportConfirmRow {
  tx_date: string;
  tx_time?: string | null;
  description: string;
  type: TxType;
  amount: number;
  category_id?: number | null;
  note?: string | null;
  merchant?: string | null;
}

export interface CsvImportResult {
  imported: number;
  recurring_detected: number;
}

export async function confirmCsvImport(rows: CsvImportConfirmRow[]): Promise<CsvImportResult> {
  return request('/api/v1/transactions/import-csv/confirm', { method: 'POST', body: JSON.stringify({ rows }) });
}

// ---- Recurring transactions ----

export type RecurringFrequency = 'monthly' | 'quarterly' | 'yearly';
export type RecurringStatus = 'pending_confirmation' | 'confirmed' | 'dismissed';

export interface RecurringTransaction {
  id: number;
  description: string;
  category_id: number | null;
  type: TxType;
  amount: number;
  frequency: RecurringFrequency;
  occurrence_count: number;
  last_transaction_date: string;
  next_expected_date: string;
  status: RecurringStatus;
  created_at: string;
}

export async function listRecurringTransactions(status?: RecurringStatus): Promise<RecurringTransaction[]> {
  return request(`/api/v1/recurring-transactions${toQueryString({ status })}`);
}

export async function confirmRecurringTransaction(id: number): Promise<RecurringTransaction> {
  return request(`/api/v1/recurring-transactions/${id}/confirm`, { method: 'PATCH' });
}

export async function dismissRecurringTransaction(id: number): Promise<RecurringTransaction> {
  return request(`/api/v1/recurring-transactions/${id}/dismiss`, { method: 'PATCH' });
}

// ---- Wallet (MOCK — not connected to any real payment provider) ----

export interface CashAccount {
  id: number;
  name: string;
  opening_balance: number;
  balance: number;
}

export interface Wallet {
  user_id: number;
  balance: number;
  // balance trừ phần còn thiếu (target_amount - saved_amount) của mọi mục tiêu có hạn —
  // tiền đang "cam kết" cho mục tiêu, không tự do để chi. Xem GoalCommittedAmount ở backend.
  available_balance: number;
  cash: CashAccount;
}

export async function getWallet(): Promise<Wallet> {
  return request('/api/v1/wallet');
}

export async function updateCashAccount(openingBalance: number): Promise<Wallet> {
  return request('/api/v1/wallet/cash-account', {
    method: 'PUT', body: JSON.stringify({ opening_balance: openingBalance }),
  });
}

export async function transferWalletMock(amount: number, direction: 'in' | 'out', note?: string): Promise<Wallet> {
  return request('/api/v1/wallet/transfer', {
    method: 'POST', body: JSON.stringify({ amount, direction, note: note || null }),
  });
}

// ---- OCR receipt scan ----

export interface OcrScanResult {
  is_receipt: boolean;
  description: string;
  tx_date: string | null;
  amount: number | null;
  type: TxType;
  suggested_category_id: number | null;
  suggested_category_name: string | null;
  confidence: number;
}

export async function previewOcrScan(file: File): Promise<OcrScanResult> {
  const formData = new FormData();
  formData.append('file', file);
  return uploadFile('/api/v1/transactions/ocr/preview', formData);
}

// Persists a chat-attached image to a real URL (see logChatTurn) so it survives a
// reload or switching sessions and back — separate call from previewOcrScan above,
// which only reads the bytes for extraction and never stores them.
export async function uploadChatImage(file: File): Promise<{ image_url: string }> {
  const formData = new FormData();
  formData.append('file', file);
  return uploadFile('/api/v1/chat/upload-image', formData);
}

export interface OcrConfirmInput {
  tx_date: string;
  description: string;
  type: TxType;
  amount: number;
  category_id?: number | null;
  note?: string | null;
}

export async function confirmOcrScan(payload: OcrConfirmInput): Promise<Transaction> {
  return request('/api/v1/transactions/ocr/confirm', { method: 'POST', body: JSON.stringify(payload) });
}

// ---- Bank accounts (SePay sync) ----

export type BalanceSource = 'real' | 'estimated';
export type BankConnectionStatus = 'connected' | 'disconnected' | 'error';

export interface BankAccount {
  id: number;
  bank_name: string;
  account_number_masked: string;
  current_balance: number | null;
  balance_source: BalanceSource | null;
  connection_status: BankConnectionStatus;
  last_synced_at: string | null;
  created_at: string;
}

export interface SepayAvailableAccount {
  sepay_bank_account_id: string;
  bank_name: string;
  account_number_masked: string;
}

export async function listBankAccounts(): Promise<BankAccount[]> {
  return request('/api/v1/bank-accounts');
}

export async function lookupSepayAccount(accountNumber: string): Promise<SepayAvailableAccount | null> {
  return request(`/api/v1/bank-accounts/sepay/lookup${toQueryString({ account_number: accountNumber })}`);
}

export async function linkBankAccount(sepayBankAccountId: string): Promise<BankAccount> {
  return request('/api/v1/bank-accounts/link', {
    method: 'POST', body: JSON.stringify({ sepay_bank_account_id: sepayBankAccountId }),
  });
}

export async function unlinkBankAccount(id: number): Promise<void> {
  return request(`/api/v1/bank-accounts/${id}`, { method: 'DELETE' });
}

// ---- Bank Hub (self-service bank linking — each user connects THEIR OWN account) ----

export interface BankHubLinkToken {
  hosted_link_url: string;
  expires_at: string | null;
}

export async function createBankHubLinkToken(): Promise<BankHubLinkToken> {
  return request('/api/v1/bankhub/link-token', { method: 'POST' });
}

export async function syncBankHubAccounts(): Promise<BankAccount[]> {
  return request('/api/v1/bankhub/sync', { method: 'POST' });
}
