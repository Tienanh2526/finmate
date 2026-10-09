"use client";

import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { AlertTriangle, Camera, Check, Mic, Paperclip, Sparkles, Target, ThumbsDown, ThumbsUp, Volume2, VolumeX } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {
  type BudgetCard, type Category, type ChartData, type ChatMessageOut, type ChatSessionOut,
  type CsvImportConfirmRow, type CsvImportPreview,
  type DashboardSummary, type GoalSimulation, type OcrScanResult, type Proposal,
  type SpendingPersonality,
  type TopExpenseCompare, type TransactionDetail, type TransactionListData, type TransactionListItem,
  type UserInputRequest,
  type WebCitation, ApiError, apiGetMe, approveProposal, confirmCsvImport, confirmOcrScan, createChatSession,
  deleteChatSession, getChatSessionMessages, getProposal, listCategories, listChatSessions, logChatTurn,
  previewCsvImport, previewOcrScan, rejectProposal, requestTts, sendChatMessage, setMessageFeedback,
  stageTransactionHighlight, uploadChatImage,
} from '@/lib/api';
import { useConfirm } from '@/components/ConfirmDialog';
import { VnDateInput } from '@/components/VnDateInput';
import { CHAT_DRAFT_STORAGE_KEY } from '@/lib/chatHandoff';

// Web Speech API isn't in TypeScript's default DOM lib — minimal shape for what we
// actually use (Chrome/Edge only; feature-detected at runtime, never assumed present).
interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: { results: { [i: number]: { [j: number]: { transcript: string } }; length: number } }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}
interface WindowWithSpeech extends Window {
  webkitSpeechRecognition?: new () => SpeechRecognitionLike;
  SpeechRecognition?: new () => SpeechRecognitionLike;
}

interface Message {
  id: number;
  role: 'user' | 'ai';
  text: string;
  imageUrl?: string;
  messageId?: number;
  feedback?: 'up' | 'down';
  // One per proposal this AI turn created — a turn describing several expenses at once
  // creates one proposal per expense, not just one (see ChatMessageOut.proposals).
  proposals?: { id: number; status?: 'approved' | 'rejected'; transactionId?: number }[];
  userInputRequest?: UserInputRequest;
  chartData?: ChartData;
  dashboardData?: DashboardSummary;
  budgetCard?: BudgetCard;
  goalSimulation?: GoalSimulation;
  transactionList?: TransactionListData;
  transactionDetail?: TransactionDetail;
  topExpenseCompare?: TopExpenseCompare;
  spendingPersonality?: SpendingPersonality;
  suggestedReplies?: string[];
  citations?: WebCitation[];
  usedFallbackModel?: string | null;
  ocrResult?: OcrScanResult;
  csvPreview?: CsvImportPreview;
  // True for a message rebuilt from GET /chat/sessions/{id}/messages (a reload or a
  // switched-to session) rather than one that just arrived live. MiniOcrConfirm/
  // MiniCsvConfirm key off this to render a read-only recap instead of the live,
  // save-able form — there's no server-side record of whether the live card was
  // already confirmed/rejected before the reload, so it must never come back editable.
  historical?: boolean;
}

const fmtVnd = (n: number) => n.toLocaleString('vi-VN') + 'đ';

const faviconUrl = (url: string) => {
  try {
    return `https://www.google.com/s2/favicons?sz=32&domain=${new URL(url).hostname}`;
  } catch {
    return null;
  }
};

const citationKey = (c: WebCitation) => `${c.title}-${c.url}`;

const TIER_LABEL: Record<WebCitation['source_tier'], string> = {
  official: 'Chính thức', academic: 'Học thuật', nonprofit: 'Phi lợi nhuận',
  standard: 'Web', internal: 'Tài liệu nội bộ',
};

// Mirrors the trust hierarchy source_tier encodes — official/academic sources read as
// more authoritative than a generic web result, so the badge should say so at a glance
// instead of every tier looking like identical gray text.
const TIER_BADGE_CLASS: Record<WebCitation['source_tier'], string> = {
  official: 'bg-blue-50 text-blue-700', academic: 'bg-purple-50 text-purple-700',
  nonprofit: 'bg-teal-50 text-teal-700', standard: 'bg-slate-100 text-slate-500',
  internal: 'bg-amber-50 text-amber-700',
};

// A document/reference glyph — reused from the same fallback icon below it so the
// collapsed rail reads as "citations", not the magnifying glass "search" affordance.
function AiAvatar({ className }: { className?: string }) {
  return (
    <div className={`rounded-xl bg-emerald-50 flex items-center justify-center flex-shrink-0 ${className ?? ''}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/finmate.png" alt="Finmate AI" className="w-[78%] h-[78%] object-contain" />
    </div>
  );
}

// Big welcome card shown only for a brand-new, empty conversation — replaces the old
// plain chat-bubble greeting with the mascot + a few real conversation starters
// (each just sends a real question through the normal chat path, same as any typed message).
function GreetingCard({ name, onPick }: { name: string; onPick: (text: string) => void }) {
  const starters = ['Tháng này mình tiêu bao nhiêu rồi?', 'Lập ngân sách mới', 'Mẹo tiết kiệm cho mình'];
  return (
    <div className="flex items-end gap-4 rounded-2xl border border-emerald-100 bg-gradient-to-b from-emerald-50 to-white px-6 pt-5 overflow-hidden">
      <div className="flex-1 min-w-0 pb-5 flex flex-col gap-4">
        <div>
          <h3 className="text-lg font-bold text-slate-900">Chào {name || 'bạn'}, mình là Finmate!</h3>
          <p className="text-sm text-slate-600 mt-1 leading-relaxed">
            Hỏi mình bất cứ điều gì về chi tiêu, ngân sách hay mục tiêu tiết kiệm của bạn nhé.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {starters.map(s => (
            <button key={s} onClick={() => onPick(s)}
              className="px-3 py-1.5 rounded-full border border-emerald-200 bg-emerald-50 text-xs font-medium text-emerald-700 hover:bg-emerald-100 transition-fast">
              {s}
            </button>
          ))}
        </div>
      </div>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/mascot.png" alt="Finmate" className="w-28 flex-shrink-0 -mb-1" />
    </div>
  );
}

const CitationIcon = ({ className }: { className?: string }) => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className}>
    <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z" /><polyline points="14 2 14 8 20 8" />
    <line x1="9" y1="14" x2="15" y2="14" /><line x1="9" y1="17" x2="13" y2="17" />
  </svg>
);

// A failed favicon request (blocked network, no favicon at that domain) shouldn't show
// a broken-image glyph — falls back to the same document icon used when the URL itself
// can't be parsed, so both failure modes look identical to the user.
function CitationFavicon({ url }: { url: string }) {
  const favicon = faviconUrl(url);
  const [failed, setFailed] = useState(false);
  if (!favicon || failed) {
    return <CitationIcon className="text-slate-400" />;
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={favicon} alt="" className="w-5 h-5" onError={() => setFailed(true)} />
  );
}

function SourcesPanel({ citations, collapsed, onToggle }: { citations: WebCitation[]; collapsed: boolean; onToggle: () => void }) {
  if (collapsed) {
    return (
      <button onClick={onToggle} title="Mở bảng nguồn tham khảo"
        className="w-11 flex-shrink-0 border-l border-slate-100 bg-white flex flex-col items-center pt-4 gap-1.5 hover:bg-slate-50 transition-fast">
        <CitationIcon className="text-slate-400" />
        <span className="text-[10px] font-bold text-slate-400">{citations.length}</span>
      </button>
    );
  }

  return (
    <div className="w-72 flex-shrink-0 border-l border-slate-100 bg-white flex flex-col">
      <div className="p-4 border-b border-slate-100 flex items-center justify-between flex-shrink-0">
        <span className="text-sm font-semibold text-slate-900 flex items-center gap-2">
          <CitationIcon className="text-slate-400" />
          Nguồn tham khảo
        </span>
        <button onClick={onToggle} title="Thu gọn" className="text-slate-400 hover:text-slate-600 transition-fast">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M9 18l6-6-6-6" /></svg>
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {citations.map(c => {
          const content = (
            <>
              <div className="w-10 h-10 rounded-lg bg-slate-100 flex items-center justify-center flex-shrink-0 overflow-hidden">
                {c.url ? <CitationFavicon url={c.url} /> : <CitationIcon className="text-slate-400" />}
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-slate-900 truncate">{c.title}</p>
                <div className="flex items-center gap-1.5 mt-0.5">
                  <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-md flex-shrink-0 ${TIER_BADGE_CLASS[c.source_tier]}`}>
                    {TIER_LABEL[c.source_tier]}
                  </span>
                  {c.url && <span className="text-xs text-slate-400 truncate">{new URL(c.url).hostname.replace('www.', '')}</span>}
                </div>
              </div>
            </>
          );
          const rowClass = "flex items-center gap-2.5 rounded-xl border border-slate-200 bg-white p-2.5 shadow-sm transition-fast hover-lift";
          return c.url ? (
            <a key={citationKey(c)} href={c.url} target="_blank" rel="noreferrer" title={c.cited_text ?? c.title}
              className={`${rowClass} hover:border-emerald-300 hover:shadow`}>
              {content}
            </a>
          ) : (
            <div key={citationKey(c)} title={c.cited_text ?? c.title} className={rowClass}>
              {content}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function AnalyzeChartButton({ chart, onAnalyze, disabled }: { chart: ChartData; onAnalyze?: (text: string, chartContext?: ChartData) => void; disabled?: boolean }) {
  if (!onAnalyze) return null;
  return (
    <button
      onClick={() => onAnalyze(`Phân tích chi tiết biểu đồ "${chart.title}" giúp tôi`, chart)}
      disabled={disabled}
      className="mt-2.5 w-full flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-full border border-emerald-200 bg-emerald-50 text-emerald-700 text-[11px] font-semibold hover:bg-emerald-100 transition-fast disabled:opacity-50 disabled:cursor-not-allowed">
      <Sparkles className="w-3 h-3" />
      Hỏi AI phân tích biểu đồ này
    </button>
  );
}

function MiniChart({ chart, onAnalyze, disabled }: { chart: ChartData; onAnalyze?: (text: string, chartContext?: ChartData) => void; disabled?: boolean }) {
  if (chart.chart_type === 'pie') {
    return (
      <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[340px] hover-lift transition-fast">
        <p className="text-xs font-semibold text-slate-900 mb-2">{chart.title}</p>
        <ResponsiveContainer width="100%" height={160}>
          <PieChart>
            <Pie data={chart.data} cx="50%" cy="50%" outerRadius={65} dataKey="value" nameKey="label" paddingAngle={0}>
              {chart.data.map((d, i) => <Cell key={i} fill={d.color ?? '#94a3b8'} stroke="none" />)}
            </Pie>
            <Tooltip formatter={(v) => fmtVnd(Number(v))} />
          </PieChart>
        </ResponsiveContainer>
        <div className="grid grid-cols-2 gap-1 mt-1">
          {chart.data.map(d => (
            <div key={d.label} className="flex items-center justify-between text-xs p-1 rounded-lg gap-1.5">
              <span className="flex items-center gap-1.5 text-slate-600 truncate">
                <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: d.color ?? '#94a3b8' }} />
                {d.label}
              </span>
              <span className="font-mono font-semibold text-slate-700 flex-shrink-0">{fmtVnd(d.value ?? 0)}</span>
            </div>
          ))}
        </div>
        <div className="flex items-center justify-between text-xs p-1 mt-1 pt-2 border-t border-slate-100">
          <span className="font-semibold text-slate-500">Tổng cộng</span>
          <span className="font-mono font-bold text-slate-900">
            {fmtVnd(chart.data.reduce((sum, d) => sum + (d.value ?? 0), 0))}
          </span>
        </div>
        <AnalyzeChartButton chart={chart} onAnalyze={onAnalyze} disabled={disabled} />
      </div>
    );
  }

  if (chart.chart_type === 'line') {
    return (
      <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[380px] hover-lift transition-fast">
        <p className="text-xs font-semibold text-slate-900 mb-2">{chart.title}</p>
        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={chart.data}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
            <YAxis tickFormatter={v => `${Number(v) / 1e6}tr`} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={36} />
            <Tooltip formatter={(v) => fmtVnd(Number(v))} />
            <Line type="monotone" dataKey="value" name="Giá trị" stroke="#10b981" strokeWidth={2} dot={{ r: 3, fill: '#10b981', strokeWidth: 0 }} activeDot={{ r: 5 }} />
          </LineChart>
        </ResponsiveContainer>
        <AnalyzeChartButton chart={chart} onAnalyze={onAnalyze} disabled={disabled} />
      </div>
    );
  }

  const isGoalChart = chart.data.some(d => d.target !== null && d.target !== undefined);
  const isFlowChart = !isGoalChart && chart.data.some(d => d.income !== null || d.expense !== null);
  const barData = isGoalChart
    ? chart.data.map(d => ({ ...d, remaining: Math.max((d.target ?? 0) - (d.value ?? 0), 0) }))
    : chart.data;

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[380px] hover-lift transition-fast">
      <div className="flex items-center justify-between mb-2">
        <p className="text-xs font-semibold text-slate-900">{chart.title}</p>
        <div className="flex items-center gap-3">
          {isGoalChart ? (
            <>
              <span className="flex items-center gap-1 text-[10px] text-slate-500"><span className="w-2 h-2 rounded-full bg-emerald-500" />Đã tiết kiệm</span>
              <span className="flex items-center gap-1 text-[10px] text-slate-500"><span className="w-2 h-2 rounded-full bg-slate-200" />Còn thiếu</span>
            </>
          ) : isFlowChart ? (
            <>
              <span className="flex items-center gap-1 text-[10px] text-slate-500"><span className="w-2 h-2 rounded-full bg-emerald-500" />Thu nhập</span>
              <span className="flex items-center gap-1 text-[10px] text-slate-500"><span className="w-2 h-2 rounded-full bg-red-400" />Chi tiêu</span>
            </>
          ) : null}
        </div>
      </div>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={barData} barCategoryGap="30%">
          <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
          <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
          <YAxis tickFormatter={v => `${Number(v) / 1e6}tr`} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={36} />
          <Tooltip formatter={(v) => fmtVnd(Number(v))} />
          {isGoalChart ? (
            <>
              <Bar dataKey="value" name="Đã tiết kiệm" stackId="goal" fill="#10b981" />
              <Bar dataKey="remaining" name="Còn thiếu" stackId="goal" fill="#e2e8f0" radius={[4, 4, 0, 0]} />
            </>
          ) : isFlowChart ? (
            <>
              <Bar dataKey="income" name="Thu nhập" fill="#10b981" radius={[4, 4, 0, 0]} />
              <Bar dataKey="expense" name="Chi tiêu" fill="#f87171" radius={[4, 4, 0, 0]} />
            </>
          ) : (
            <Bar dataKey="value" name="Giá trị" fill="#10b981" radius={[4, 4, 0, 0]} />
          )}
        </BarChart>
      </ResponsiveContainer>
      <AnalyzeChartButton chart={chart} onAnalyze={onAnalyze} disabled={disabled} />
    </div>
  );
}

function MiniDashboard({ data }: { data: DashboardSummary }) {
  const overBudget = data.budget.over_limit > 0;
  const goalsPct = data.goals.total_target > 0 ? Math.round((data.goals.total_saved / data.goals.total_target) * 100) : null;

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[380px] hover-lift transition-fast">
      <p className="text-xs font-semibold text-slate-900 mb-3">Tổng quan tháng {data.period}</p>
      <div className="grid grid-cols-2 gap-2">
        <div className="rounded-xl bg-emerald-50 p-2.5">
          <p className="text-[10px] text-emerald-700 font-medium mb-0.5">Thu nhập</p>
          <p className="text-sm font-bold text-emerald-700 font-mono">{fmtVnd(data.income)}</p>
        </div>
        <div className="rounded-xl bg-red-50 p-2.5">
          <p className="text-[10px] text-red-600 font-medium mb-0.5">Chi tiêu</p>
          <p className="text-sm font-bold text-red-600 font-mono">{fmtVnd(data.expense)}</p>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Chênh lệch thu chi</p>
          <p className={`text-sm font-bold font-mono ${data.balance >= 0 ? 'text-slate-900' : 'text-red-600'}`}>{fmtVnd(data.balance)}</p>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Tỉ lệ tiết kiệm</p>
          <p className="text-sm font-bold text-slate-900 font-mono">{data.savings_rate !== null ? `${data.savings_rate}%` : '—'}</p>
        </div>
      </div>
      {(data.top_category || data.budget.total > 0 || data.goals.count > 0) && (
        <div className="mt-2.5 pt-2.5 border-t border-slate-100 space-y-1.5 text-xs text-slate-600">
          {data.top_category && (
            <div className="flex items-center justify-between gap-2">
              <span className="flex-shrink-0">Chi nhiều nhất</span>
              <span className="font-medium text-slate-800 truncate">{data.top_category.name} · {fmtVnd(data.top_category.amount)}</span>
            </div>
          )}
          {data.budget.total > 0 && (
            <div className="flex items-center justify-between gap-2">
              <span className="flex-shrink-0">Ngân sách</span>
              <span className={`font-medium ${overBudget ? 'text-red-600' : 'text-slate-800'}`}>
                {overBudget ? `${data.budget.over_limit}/${data.budget.total} vượt hạn mức` : `${data.budget.total} danh mục trong tầm kiểm soát`}
              </span>
            </div>
          )}
          {data.goals.count > 0 && (
            <div className="flex items-center justify-between gap-2">
              <span className="flex-shrink-0">Mục tiêu tiết kiệm</span>
              <span className="font-medium text-slate-800">{data.goals.count} mục tiêu · {goalsPct}%</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function MiniBudgetCard({ card }: { card: BudgetCard }) {
  const overLimit = card.remaining < 0;
  const pct = card.limit > 0 ? Math.min(100, Math.round((card.spent / card.limit) * 100)) : 0;

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[320px] hover-lift transition-fast">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-full flex items-center justify-center text-lg flex-shrink-0" style={{ background: `${card.color}1a` }}>
          {card.icon || '💰'}
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-slate-900 truncate">{card.category}</p>
          <p className="text-xs text-slate-500">Đã chi {fmtVnd(card.spent)}/{fmtVnd(card.limit)}</p>
        </div>
      </div>
      <div className="mt-2 h-1.5 rounded-full bg-slate-100 overflow-hidden">
        <div className={`h-full rounded-full ${overLimit ? 'bg-red-500' : 'bg-emerald-500'}`} style={{ width: `${pct}%` }} />
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Còn lại</p>
          <p className={`text-sm font-bold font-mono ${overLimit ? 'text-red-600' : 'text-slate-900'}`}>{fmtVnd(card.remaining)}</p>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Chi cho</p>
          <p className="text-sm font-bold text-slate-900 font-mono">{card.days_left} ngày nữa</p>
        </div>
      </div>
    </div>
  );
}

function MiniGoalSimulation({ data }: { data: GoalSimulation }) {
  const positive = data.extra_monthly_savings >= 0;

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[380px] hover-lift transition-fast">
      <p className="text-xs font-semibold text-slate-900 mb-2">Mô phỏng what-if</p>
      <div className="grid grid-cols-2 gap-2 mb-3">
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Số dư hiện tại</p>
          <p className="text-sm font-bold text-slate-900 font-mono">{fmtVnd(data.current_net)}/th</p>
        </div>
        <div className={`rounded-xl p-2.5 ${positive ? 'bg-emerald-50' : 'bg-red-50'}`}>
          <p className={`text-[10px] font-medium mb-0.5 ${positive ? 'text-emerald-700' : 'text-red-600'}`}>Số dư mới</p>
          <p className={`text-sm font-bold font-mono ${positive ? 'text-emerald-700' : 'text-red-600'}`}>{fmtVnd(data.new_net)}/th</p>
        </div>
      </div>
      {data.projections.length > 0 && (
        <div className="space-y-3">
          {data.projections.map((p, i) => {
            const pct = p.target_amount > 0 ? Math.min(100, Math.round((p.saved_amount / p.target_amount) * 100)) : 0;
            return (
              <div key={p.goal_name} className={i > 0 ? 'pt-3 border-t border-slate-100' : ''}>
                <div className="flex items-center justify-between mb-1.5 gap-2">
                  <span className="text-xs font-medium text-slate-800 truncate flex items-center gap-1.5">
                    <span>{p.icon}</span>{p.goal_name}
                  </span>
                  <span className="text-[10px] text-slate-500 flex-shrink-0">
                    {p.months_needed !== null ? `~${p.months_needed} tháng nữa` : 'chưa rút ngắn được'}
                  </span>
                </div>
                <ResponsiveContainer width="100%" height={70}>
                  <BarChart data={p.timeline} barCategoryGap="20%">
                    <XAxis dataKey="month" tick={{ fontSize: 9, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                    <Tooltip formatter={(v) => fmtVnd(Number(v))} />
                    <Bar dataKey="projected_saved" fill="#10b981" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
                <div className="h-1.5 rounded-full bg-slate-100 overflow-hidden mt-1.5">
                  <div className="h-full rounded-full bg-emerald-500" style={{ width: `${pct}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// "2026-08-15" -> "15/08/2026" — matches the DD/MM/YYYY convention used on the
// Giao dịch page's own table (frontend/app/user/transactions/page.tsx).
const fmtFullDate = (iso: string) => {
  const [y, m, d] = iso.split('-');
  return `${d}/${m}/${y}`;
};

const TX_LIST_PAGE_SIZE = 6;

// Mirrors the table + pagination on the Giao dịch page (frontend/app/user/transactions/
// page.tsx) — a flat, scannable table reads better here than a chart for "what did I
// spend between two dates", and keeps the two views of the same data consistent.
function MiniTransactionList({ data, onPick }: { data: TransactionListData; onPick: (text: string) => void }) {
  const [page, setPage] = useState(1);
  // Prefer the backend's already-netted totals (excludes refunds from income, nets
  // them off the chi they correct) — raw client-side summing here would double-count
  // a refunded purchase, same bug already fixed for budgets/reports. Fall back to a
  // raw sum only for older cached chat history saved before total_chi_net existed.
  const totalChi = data.total_chi_net ?? data.transactions.filter(tx => tx.type === 'chi').reduce((sum, tx) => sum + Math.abs(tx.amount), 0);
  const totalThu = data.total_thu_net ?? data.transactions.filter(tx => tx.type === 'thu').reduce((sum, tx) => sum + tx.amount, 0);
  const totalPages = Math.max(1, Math.ceil(data.transactions.length / TX_LIST_PAGE_SIZE));
  const paged = data.transactions.slice((page - 1) * TX_LIST_PAGE_SIZE, page * TX_LIST_PAGE_SIZE);
  // Reflects what's actually in the (already filtered) result set — "Danh sách chi
  // tiêu" when it's all expenses, "...thu nhập" when it's all income, the generic
  // "...giao dịch" title only when both kinds are mixed together.
  const title = totalChi > 0 && totalThu === 0 ? 'Danh sách chi tiêu'
    : totalThu > 0 && totalChi === 0 ? 'Danh sách thu nhập'
    : 'Danh sách giao dịch';

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm overflow-hidden w-full max-w-[560px] hover-lift transition-fast">
      <div className="flex items-center justify-between px-4 py-3">
        <div>
          <p className="text-xs font-semibold text-slate-900">{title}</p>
          <p className="text-[10px] text-slate-400 mt-0.5">{data.transactions.length} giao dịch (tất cả các trang)</p>
        </div>
        <div className="flex items-center gap-3 font-mono text-[11px] font-semibold">
          {totalThu > 0 && (
            <span className="text-emerald-600" title="Tổng thu nhập (tất cả các trang)">Tổng thu +{fmtVnd(totalThu)}</span>
          )}
          {totalChi > 0 && (
            <span className="text-slate-500" title="Tổng chi tiêu (tất cả các trang)">Tổng chi -{fmtVnd(totalChi)}</span>
          )}
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-y border-slate-100 bg-slate-50">
              {['Ngày', 'Nội dung', 'Loại', 'Danh mục', 'Số tiền'].map(h => (
                <th key={h} className="text-left py-2 px-3 font-mono uppercase tracking-wide font-semibold text-slate-500 text-[10px]">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {paged.map(tx => (
              <tr key={tx.code} onClick={() => onPick(`Xem chi tiết giao dịch ${tx.code}`)}
                className="border-b border-slate-100 last:border-b-0 hover:bg-slate-50 transition-fast cursor-pointer">
                <td className="py-2.5 px-3 text-slate-400 whitespace-nowrap">{fmtFullDate(tx.tx_date)}</td>
                <td className="py-2.5 px-3 font-medium text-slate-900 max-w-[160px] truncate">{tx.description}</td>
                <td className="py-2.5 px-3">
                  <span className={`px-2 py-0.5 rounded-full font-medium whitespace-nowrap ${tx.type === 'thu' ? 'bg-emerald-50 text-emerald-600' : 'bg-red-50 text-red-500'}`}>
                    {tx.type === 'thu' ? 'Thu nhập' : 'Chi tiêu'}
                  </span>
                </td>
                <td className="py-2.5 px-3">
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-500 whitespace-nowrap">{tx.category_name ?? 'Khác'}</span>
                </td>
                <td className={`py-2.5 px-3 font-mono font-semibold whitespace-nowrap ${tx.type === 'thu' ? 'text-emerald-600' : 'text-red-500'}`}>
                  {tx.type === 'thu' ? '+' : ''}{fmtVnd(tx.amount)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {totalPages > 1 && (
        <div className="flex items-center justify-between px-3 py-2.5 border-t border-slate-100">
          <p className="text-[10px] text-slate-400">Trang {page} / {totalPages}</p>
          <div className="flex gap-1.5">
            <button disabled={page <= 1} onClick={() => setPage(p => p - 1)}
              className="px-2.5 py-1 text-[10px] rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-fast">← Trước</button>
            <button disabled={page >= totalPages} onClick={() => setPage(p => p + 1)}
              className="px-2.5 py-1 text-[10px] rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-fast">Sau →</button>
          </div>
        </div>
      )}
    </div>
  );
}

const TX_SOURCE_LABEL: Record<string, string> = { manual: 'Nhập tay', csv_import: 'Import sao kê', ocr: 'OCR hóa đơn', ai_agent: 'AI agent' };

function MiniTransactionDetail({ data }: { data: TransactionDetail }) {
  const isIncome = data.type === 'thu';
  const statusLabel = data.status === 'hoan_thanh' ? 'Hoàn thành' : data.status === 'that_bai' ? 'Thất bại' : 'Chờ xử lý';

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[380px] hover-lift transition-fast">
      <div className="flex items-center justify-between mb-3">
        <span className="px-1.5 py-0.5 rounded-md bg-emerald-50 text-emerald-700 text-[10px] font-mono font-bold">{data.code}</span>
        <span className="text-[10px] text-slate-400">{statusLabel}</span>
      </div>
      <p className="text-sm font-semibold text-slate-900">{data.description}</p>
      <p className={`text-lg font-bold font-mono mt-1 ${isIncome ? 'text-emerald-600' : 'text-slate-900'}`}>
        {isIncome ? '+' : ''}{fmtVnd(data.amount)}
      </p>
      <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Ngày</p>
          <p className="font-semibold text-slate-900">{fmtFullDate(data.tx_date)}</p>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Danh mục</p>
          <p className="font-semibold text-slate-900 truncate">{data.category_name ?? 'Khác'}</p>
        </div>
        {data.payment_method && (
          <div className="rounded-xl bg-slate-50 p-2.5">
            <p className="text-[10px] text-slate-500 font-medium mb-0.5">Phương thức</p>
            <p className="font-semibold text-slate-900 truncate">{data.payment_method}</p>
          </div>
        )}
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Nguồn</p>
          <p className="font-semibold text-slate-900 truncate">{TX_SOURCE_LABEL[data.source] ?? data.source}</p>
        </div>
      </div>
      {data.note && <p className="text-xs text-slate-500 mt-2 italic">Ghi chú: {data.note}</p>}
    </div>
  );
}

// "Khoản chi/thu nào lớn nhất" — two cards side by side (current month highlighted)
// with a % change badge straddling the gap when a previous-month reference is present.
function MiniTopExpenseCompare({ data, onPick }: { data: TopExpenseCompare; onPick: (text: string) => void }) {
  const hasPrevious = data.previous !== null && data.previous_label !== null;
  const pct = data.pct_change;

  const card = (label: string, tx: TransactionListItem, highlight: boolean) => (
    <button
      key={tx.code}
      onClick={() => onPick(`Xem chi tiết giao dịch ${tx.code}`)}
      className={`flex-1 min-w-0 text-left rounded-2xl p-4 transition-fast hover-lift ${
        highlight
          ? 'bg-white border-[1.5px] border-emerald-200 shadow-[0_4px_10px_-2px_rgba(16,185,129,0.15)]'
          : 'bg-white border border-slate-100 shadow-sm hover:bg-slate-50'
      }`}
    >
      <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold whitespace-nowrap ${
        highlight ? 'bg-emerald-600 text-white' : 'bg-slate-100 text-slate-500'
      }`}>{label}</span>
      <p className={`mt-2.5 text-[13px] text-slate-900 truncate ${highlight ? 'font-bold' : 'font-semibold'}`}>{tx.description}</p>
      <span className={`mt-1.5 inline-block px-2 py-0.5 rounded-full text-[10px] whitespace-nowrap ${
        highlight ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-500'
      }`}>{tx.category_name ?? 'Khác'}</span>
      <p className={`mt-3 font-mono font-bold text-red-500 ${highlight ? 'text-xl' : 'text-lg'}`}>{fmtVnd(Math.abs(tx.amount))}</p>
      <p className="mt-1 text-[10px] text-slate-400">{fmtFullDate(tx.tx_date)}</p>
    </button>
  );

  return (
    <div className="mt-2 w-full max-w-[560px]">
      <div className="relative flex items-stretch gap-7">
        {hasPrevious && card(data.previous_label as string, data.previous as TransactionListItem, false)}
        {card(data.current_label, data.current, true)}
        {hasPrevious && pct !== null && pct !== undefined && (
          <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 flex items-center gap-1 rounded-full border-2 border-white bg-red-50 px-2.5 py-1.5 text-[11px] font-bold text-red-600 shadow-sm whitespace-nowrap">
            <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
              {pct >= 0 ? <path d="M12 19V5M5 12l7-7 7 7" /> : <path d="M12 5v14M5 12l7 7 7-7" />}
            </svg>
            {pct >= 0 ? '+' : ''}{pct}%
          </div>
        )}
      </div>
    </div>
  );
}

function MiniSpendingPersonality({ data }: { data: SpendingPersonality }) {
  const pct = (v: number | null) => v !== null ? `${v}%` : '—';
  const showLateNight = data.late_night_pct !== null;

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[380px] hover-lift transition-fast">
      <div className="flex items-center gap-1.5 mb-3">
        <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
        <p className="text-xs font-semibold text-slate-900">Chân dung chi tiêu · {data.period_label}</p>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5 truncate">Danh mục chủ đạo</p>
          <p className="text-sm font-bold text-slate-900 font-mono">{pct(data.top_category_pct)}</p>
          {data.top_category_name && <p className="text-[10px] text-slate-400 truncate mt-0.5">{data.top_category_name}</p>}
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Chi cuối tuần</p>
          <p className="text-sm font-bold text-slate-900 font-mono">{pct(data.weekend_pct)}</p>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Biến động theo tháng</p>
          <p className="text-sm font-bold text-slate-900 font-mono">{pct(data.volatility_pct)}</p>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <p className="text-[10px] text-slate-500 font-medium mb-0.5">Tỉ lệ tiết kiệm</p>
          <p className="text-sm font-bold text-slate-900 font-mono">{pct(data.savings_rate)}</p>
        </div>
        {showLateNight && (
          <div className="rounded-xl bg-slate-50 p-2.5 col-span-2">
            <p className="text-[10px] text-slate-500 font-medium mb-0.5">Chi tiêu muộn về đêm (22h–5h)</p>
            <p className="text-sm font-bold text-slate-900 font-mono">{pct(data.late_night_pct)}</p>
          </div>
        )}
      </div>
      {!showLateNight && (
        <p className="mt-2.5 text-[10px] text-slate-400 leading-4">
          Chưa đủ giao dịch có ghi giờ (chỉ từ sao kê/đồng bộ ngân hàng) để phân tích thói quen theo giờ.
        </p>
      )}
    </div>
  );
}

const parseAmount = (s: string) => Number(s.replace(/\./g, '').replace(/,/g, ''));
const todayIso = () => new Date().toISOString().slice(0, 10);

function MiniOcrConfirm({ result, categories, readOnly }: { result: OcrScanResult; categories: Category[]; readOnly?: boolean }) {
  const router = useRouter();
  const [form, setForm] = useState({
    description: result.description || '',
    tx_date: result.tx_date || todayIso(),
    amount: result.amount ? result.amount.toLocaleString('vi-VN') : '',
    category_id: result.suggested_category_id,
  });
  const [stage, setStage] = useState<'review' | 'saving' | 'done' | 'cancelled'>('review');
  const [error, setError] = useState('');
  const [savedTxId, setSavedTxId] = useState<number | null>(null);
  const category = categories.find(c => c.id === form.category_id);

  // Reloaded from history — there's no server-side record of whether this exact card
  // was already confirmed/rejected before the reload, so it must never come back
  // editable/save-able (double-confirming would create a duplicate transaction).
  // Whatever the user actually did, treat an unresolved card as rejected by default —
  // simpler than tracking real state, and erring toward not saving is the safe default.
  if (readOnly) {
    return (
      <div className="mt-2 flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-2xl p-3 w-full max-w-[360px]">
        <p className="text-sm text-slate-500">Đã từ chối — không lưu giao dịch &quot;{form.description || 'từ hóa đơn này'}&quot;{form.amount ? ` (${fmtVnd(parseAmount(form.amount))})` : ''}.</p>
      </div>
    );
  }

  const handleConfirm = async () => {
    const amount = parseAmount(form.amount);
    if (!form.description.trim() || !amount) { setError('Vui lòng nhập đầy đủ mô tả và số tiền.'); return; }
    setStage('saving');
    setError('');
    try {
      const tx = await confirmOcrScan({ tx_date: form.tx_date, description: form.description.trim(), type: 'chi', amount, category_id: form.category_id });
      setSavedTxId(tx.id);
      setStage('done');
    } catch {
      setError('Không thể lưu giao dịch. Vui lòng thử lại.');
      setStage('review');
    }
  };

  // OCR preview never writes anything on its own (see src/services/ocr.py's docstring)
  // — nothing to undo server-side, this just dismisses the card.
  const handleCancel = () => setStage('cancelled');

  if (stage === 'cancelled') {
    return (
      <div className="mt-2 flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-2xl p-3 w-full max-w-[360px]">
        <p className="text-sm text-slate-500">Đã từ chối — không lưu giao dịch từ hóa đơn này.</p>
      </div>
    );
  }

  if (stage === 'done') {
    return (
      <div className="mt-2 flex items-center gap-2 bg-emerald-50 border border-emerald-200 rounded-2xl p-3 w-full max-w-[360px]">
        <Check className="w-4 h-4 text-emerald-600 flex-shrink-0" />
        <p className="text-sm text-emerald-700 font-medium flex-1">Đã lưu giao dịch &quot;{form.description}&quot; ({fmtVnd(parseAmount(form.amount))}).</p>
        {savedTxId !== null && (
          <button
            onClick={() => {
              stageTransactionHighlight([savedTxId]);
              router.push('/user/transactions');
            }}
            className="text-xs font-semibold text-emerald-700 hover:underline flex-shrink-0 whitespace-nowrap">
            Xem giao dịch →
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[360px] hover-lift transition-fast">
      <p className="text-xs font-semibold text-slate-900 mb-3">Thông tin nhận dạng từ hóa đơn</p>
      <div className="space-y-2">
        <input type="text" value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
          placeholder="Mô tả giao dịch"
          className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
        <div className="grid grid-cols-2 gap-2">
          <VnDateInput value={form.tx_date} onChange={tx_date => setForm(f => ({ ...f, tx_date }))}
            className="w-full px-3 py-2 pr-8 rounded-lg border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
          <input type="text" value={form.amount} onChange={e => setForm(f => ({ ...f, amount: e.target.value }))}
            placeholder="Số tiền"
            className="px-3 py-2 rounded-lg border border-slate-200 text-sm text-right font-mono focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
        </div>
        <select value={form.category_id ?? ''} onChange={e => setForm(f => ({ ...f, category_id: e.target.value ? Number(e.target.value) : null }))}
          className="w-full px-3 py-2 rounded-lg border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
          <option value="">Chọn danh mục</option>
          {categories.map(c => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
        </select>
      </div>
      {error && <p className="text-xs text-red-500 mt-2">{error}</p>}
      <div className="flex gap-2 mt-3">
        <button onClick={handleConfirm} disabled={stage === 'saving'}
          className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60">
          {stage === 'saving' ? 'Đang lưu...' : 'Xác nhận lưu'}
        </button>
        <button onClick={handleCancel} disabled={stage === 'saving'}
          className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast disabled:opacity-60">
          Từ chối
        </button>
      </div>
    </div>
  );
}

function MiniCsvConfirm({ preview, readOnly }: { preview: CsvImportPreview; readOnly?: boolean }) {
  const [stage, setStage] = useState<'review' | 'saving' | 'done'>('review');
  const [error, setError] = useState('');
  const [imported, setImported] = useState(0);
  const [recurringDetected, setRecurringDetected] = useState(0);
  const validRows = preview.rows.filter(r => r.valid);

  // Same reasoning as MiniOcrConfirm's readOnly branch — no server-side record of
  // whether this was already imported before the reload, so never editable again.
  if (readOnly) {
    return (
      <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[360px]">
        <p className="text-xs font-semibold text-slate-900 mb-2">Xem trước file sao kê (đã xem trước đó)</p>
        <p className="text-sm text-slate-600">{preview.valid_count}/{preview.total} dòng hợp lệ.</p>
        <p className="text-xs text-slate-400 mt-3">Tải lại file nếu bạn vẫn muốn import.</p>
      </div>
    );
  }

  const handleConfirm = async () => {
    setStage('saving');
    setError('');
    try {
      const rows: CsvImportConfirmRow[] = validRows.map(r => ({
        tx_date: r.tx_date!, tx_time: r.tx_time, description: r.description!, type: r.type!, amount: r.amount!,
        category_id: r.matched_category_id ?? r.suggested_category_id ?? null,
      }));
      const result = await confirmCsvImport(rows);
      setImported(result.imported);
      setRecurringDetected(result.recurring_detected);
      setStage('done');
    } catch {
      setError('Không thể import file. Vui lòng thử lại.');
      setStage('review');
    }
  };

  if (stage === 'done') {
    return (
      <div className="mt-2 flex flex-col gap-1.5 bg-emerald-50 border border-emerald-200 rounded-2xl p-3 w-full max-w-[360px]">
        <div className="flex items-center gap-2">
          <Check className="w-4 h-4 text-emerald-600 flex-shrink-0" />
          <p className="text-sm text-emerald-700 font-medium">Đã import {imported} giao dịch thành công.</p>
        </div>
        {recurringDetected > 0 && (
          <p className="text-xs text-emerald-700 pl-6">
            Phát hiện {recurringDetected} giao dịch định kỳ mới — xem và xác nhận ở thẻ &quot;Giao dịch định kỳ&quot; trên Tổng quan.
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[360px] hover-lift transition-fast">
      <p className="text-xs font-semibold text-slate-900 mb-3">Xem trước file sao kê</p>
      <div className="grid grid-cols-3 gap-2 mb-3">
        <div className="text-center p-2 rounded-lg bg-slate-50"><p className="text-lg font-bold text-slate-900">{preview.total}</p><p className="text-[10px] text-slate-400">Tổng dòng</p></div>
        <div className="text-center p-2 rounded-lg bg-emerald-50"><p className="text-lg font-bold text-emerald-600">{preview.valid_count}</p><p className="text-[10px] text-slate-400">Hợp lệ</p></div>
        <div className="text-center p-2 rounded-lg bg-red-50"><p className="text-lg font-bold text-red-500">{preview.invalid_count}</p><p className="text-[10px] text-slate-400">Lỗi</p></div>
      </div>
      {validRows.length > 0 && (
        <div className="max-h-40 overflow-y-auto space-y-1 mb-3">
          {validRows.slice(0, 5).map(r => (
            <div key={r.row_number} className="flex justify-between gap-2 text-xs px-2 py-1.5 rounded-lg bg-slate-50">
              <span className="truncate text-slate-600">{r.description}</span>
              <span className="font-mono font-medium text-slate-800 flex-shrink-0">{fmtVnd(Math.abs(r.amount ?? 0))}</span>
            </div>
          ))}
          {validRows.length > 5 && <p className="text-[11px] text-slate-400 text-center pt-1">+ {validRows.length - 5} giao dịch khác</p>}
        </div>
      )}
      {error && <p className="text-xs text-red-500 mb-2">{error}</p>}
      <button onClick={handleConfirm} disabled={stage === 'saving' || validRows.length === 0}
        className="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60">
        {stage === 'saving' ? 'Đang import...' : `Xác nhận import ${validRows.length} giao dịch`}
      </button>
    </div>
  );
}

function SuggestionChips({ suggestions, onPick }: { suggestions: string[]; onPick: (text: string) => void }) {
  return (
    <div className="mt-2 flex flex-wrap gap-2 max-w-[380px]">
      {suggestions.map(s => (
        <button key={s} onClick={() => onPick(s)}
          className="px-3 py-1.5 rounded-full border border-emerald-200 bg-emerald-50 text-xs font-medium text-emerald-700 hover:bg-emerald-100 transition-fast">
          {s}
        </button>
      ))}
    </div>
  );
}

const WEEKDAY_LABELS_VI = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];

function toIsoDate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function MiniDatePicker({ onSelect }: { onSelect: (isoDate: string) => void }) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const [viewDate, setViewDate] = useState(new Date(today.getFullYear(), today.getMonth(), 1));
  const [selected, setSelected] = useState<Date | null>(null);

  const year = viewDate.getFullYear();
  const month = viewDate.getMonth();
  const firstDayOfWeek = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const daysInPrevMonth = new Date(year, month, 0).getDate();

  const cells: { day: number; inMonth: boolean; date: Date }[] = [];
  for (let i = firstDayOfWeek - 1; i >= 0; i--) {
    cells.push({ day: daysInPrevMonth - i, inMonth: false, date: new Date(year, month - 1, daysInPrevMonth - i) });
  }
  for (let d = 1; d <= daysInMonth; d++) {
    cells.push({ day: d, inMonth: true, date: new Date(year, month, d) });
  }
  let trailing = 1;
  while (cells.length % 7 !== 0) {
    cells.push({ day: trailing, inMonth: false, date: new Date(year, month + 1, trailing) });
    trailing++;
  }

  return (
    <div className="mt-2 bg-white border border-slate-100 rounded-2xl shadow-sm p-4 w-full max-w-[300px] hover-lift transition-fast">
      <div className="flex items-center justify-between mb-3">
        <button type="button" onClick={() => setViewDate(new Date(year, month - 1, 1))}
          className="w-7 h-7 rounded-lg hover:bg-slate-50 flex items-center justify-center text-slate-400 hover:text-slate-700 transition-fast">‹</button>
        <span className="text-sm font-semibold text-slate-900">Tháng {month + 1}/{year}</span>
        <button type="button" onClick={() => setViewDate(new Date(year, month + 1, 1))}
          className="w-7 h-7 rounded-lg hover:bg-slate-50 flex items-center justify-center text-slate-400 hover:text-slate-700 transition-fast">›</button>
      </div>
      <div className="grid grid-cols-7 gap-1 mb-1">
        {WEEKDAY_LABELS_VI.map(w => (
          <div key={w} className="text-center text-[10px] font-semibold text-slate-400 py-1">{w}</div>
        ))}
      </div>
      <div className="grid grid-cols-7 gap-1">
        {cells.map((c, i) => {
          const disabled = !c.inMonth || c.date < today;
          const isSelected = selected !== null && c.date.toDateString() === selected.toDateString();
          return (
            <button key={i} type="button" disabled={disabled} onClick={() => setSelected(c.date)}
              className={`h-8 rounded-full text-xs flex items-center justify-center transition-fast ${
                isSelected
                  ? 'bg-emerald-600 text-white font-semibold'
                  : disabled
                    ? 'text-slate-300 cursor-not-allowed'
                    : 'text-slate-700 hover:bg-emerald-50'
              }`}>
              {c.day}
            </button>
          );
        })}
      </div>
      <button type="button" disabled={!selected} onClick={() => selected && onSelect(toIsoDate(selected))}
        className="mt-3 w-full py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-40 disabled:hover:bg-emerald-600">
        Chọn ngày
      </button>
    </div>
  );
}

function MiniChoiceInput({ options, onSelect }: { options: string[]; onSelect: (choice: string) => void }) {
  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {options.map(opt => (
        <button key={opt} type="button" onClick={() => onSelect(opt)}
          className="px-3.5 py-2 rounded-xl border border-slate-200 bg-white text-sm text-slate-700 hover:border-emerald-300 hover:bg-emerald-50 hover:text-emerald-700 transition-fast">
          {opt}
        </button>
      ))}
    </div>
  );
}

function MiniAmountInput({ onSubmit }: { onSubmit: (text: string) => void }) {
  const [value, setValue] = useState('');
  const digits = value.replace(/[^\d]/g, '');
  const amount = digits ? Number(digits) : 0;

  return (
    <div className="mt-2 flex gap-2">
      <input type="text" inputMode="numeric" value={value} onChange={e => setValue(e.target.value)}
        placeholder="Nhập số tiền (VND)"
        className="flex-1 px-3.5 py-2 rounded-lg border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500 transition-fast" />
      <button type="button" disabled={!amount} onClick={() => onSubmit(`${amount.toLocaleString('vi-VN')}đ`)}
        className="px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-40">
        Gửi
      </button>
    </div>
  );
}

function MiniConfirmInput({ onAnswer }: { onAnswer: (answer: string) => void }) {
  return (
    <div className="mt-2 flex gap-2">
      <button type="button" onClick={() => onAnswer('Đồng ý')}
        className="px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast">
        Đồng ý
      </button>
      <button type="button" onClick={() => onAnswer('Không')}
        className="px-4 py-2 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">
        Không
      </button>
    </div>
  );
}

function MiniUserInput({ req, onAnswer }: { req: UserInputRequest; onAnswer: (text: string) => void }) {
  switch (req.input_type) {
    case 'date':
      return <MiniDatePicker onSelect={iso => onAnswer(`Ngày đã chọn: ${iso}`)} />;
    case 'choice':
      return <MiniChoiceInput options={req.options ?? []} onSelect={onAnswer} />;
    case 'amount':
      return <MiniAmountInput onSubmit={onAnswer} />;
    case 'confirm':
      return <MiniConfirmInput onAnswer={onAnswer} />;
  }
}

interface HITLModalProps {
  proposalIds: number[];
  onClose: () => void;
  onResolved: (results: { id: number; approval: 'approved' | 'rejected'; result_transaction_id: number | null }[]) => void;
}

// Handles both a single proposal and several created from one turn (e.g. "60k xăng,
// 30k trà chanh, 3k gửi xe" makes 3) — per Anh's feedback, several proposals from the
// same message should be one approve/reject action, not one modal per line item.
function HITLModal({ proposalIds, onClose, onResolved }: HITLModalProps) {
  const router = useRouter();
  const [proposals, setProposals] = useState<Proposal[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  // Per-item decisions (a card's own Duyệt/Từ chối) and the bulk "tất cả" row are two
  // separate in-flight trackers so one card being decided doesn't disable the others —
  // only the bulk row (and that one card) locks while it's in flight.
  const [decidingIds, setDecidingIds] = useState<Set<number>>(new Set());
  const [decidingAll, setDecidingAll] = useState(false);

  useEffect(() => {
    setLoading(true);
    setProposals(null);
    setError('');
    Promise.all(proposalIds.map(getProposal))
      .then(fetched => {
        setProposals(fetched);
        // Covers reopening a set already resolved earlier (e.g. after a page reload,
        // where the chat message's local state doesn't know the outcome yet).
        const alreadyResolved = fetched.filter((p): p is Proposal & { approval: 'approved' | 'rejected' } =>
          p.approval === 'approved' || p.approval === 'rejected'
        );
        if (alreadyResolved.length > 0) {
          onResolved(alreadyResolved.map(p => ({ id: p.id, approval: p.approval, result_transaction_id: p.result_transaction_id })));
        }
      })
      .catch(() => setError('Không thể tải đề xuất. Vui lòng thử lại.'))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [proposalIds.join(',')]);

  const pending = (proposals ?? []).filter(p => p.approval === 'pending');

  // Shared by decideOne/decideAll: turns a settled batch into {resolved, anyFailed},
  // re-syncing each failure once in case it was already resolved elsewhere (a prior
  // click that actually succeeded server-side but whose response was lost, a double
  // submit, another tab) instead of leaving that item stuck pending forever.
  const collectResults = async (targets: Proposal[], settled: PromiseSettledResult<Proposal>[]) => {
    const resolved: Proposal[] = [];
    let anyFailed = false;
    for (let i = 0; i < settled.length; i++) {
      const outcome = settled[i];
      if (outcome.status === 'fulfilled') {
        resolved.push(outcome.value);
        continue;
      }
      try {
        const fresh = await getProposal(targets[i].id);
        if (fresh.approval !== 'pending') {
          resolved.push(fresh);
          continue;
        }
      } catch {
        // ignore — falls through to anyFailed below
      }
      anyFailed = true;
    }
    return { resolved, anyFailed };
  };

  const applyResults = (resolved: Proposal[], anyFailed: boolean) => {
    setProposals(prev => (prev ?? []).map(p => resolved.find(r => r.id === p.id) ?? p));
    if (resolved.length > 0) {
      onResolved(resolved.map(p => ({ id: p.id, approval: p.approval as 'approved' | 'rejected', result_transaction_id: p.result_transaction_id })));
    }
    setError(anyFailed ? 'Một số đề xuất chưa xử lý được. Vui lòng thử lại.' : '');
  };

  // One card's own Duyệt/Từ chối — per Anh's feedback, each item decides independently
  // instead of only an all-or-nothing action for the whole set.
  const decideOne = async (proposal: Proposal, approve: boolean) => {
    setDecidingIds(ids => new Set(ids).add(proposal.id));
    const settled = await Promise.allSettled([approve ? approveProposal(proposal.id) : rejectProposal(proposal.id)]);
    const { resolved, anyFailed } = await collectResults([proposal], settled);
    applyResults(resolved, anyFailed);
    setDecidingIds(ids => { const next = new Set(ids); next.delete(proposal.id); return next; });
  };

  // The convenience row above the list, for "just approve/reject everything still
  // pending" instead of clicking each card.
  const decideAll = async (approve: boolean) => {
    setDecidingAll(true);
    const targets = pending;
    const settled = await Promise.allSettled(targets.map(p => (approve ? approveProposal(p.id) : rejectProposal(p.id))));
    const { resolved, anyFailed } = await collectResults(targets, settled);
    applyResults(resolved, anyFailed);
    setDecidingAll(false);
  };

  if (loading) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
        <div className="bg-white rounded-2xl w-full max-w-md border border-slate-100 shadow-xl p-8 text-center text-slate-500 text-sm">
          Đang tải đề xuất...
        </div>
      </div>
    );
  }

  if (error && !proposals) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
        <div className="bg-white rounded-2xl w-full max-w-md border border-slate-100 shadow-xl p-8 text-center">
          <p className="text-red-500 text-sm mb-4">{error}</p>
          <button onClick={onClose} className="px-6 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast">Đóng</button>
        </div>
      </div>
    );
  }

  if (!proposals) return null;

  if (pending.length === 0) {
    const approvedCount = proposals.filter(p => p.approval === 'approved').length;
    const allApproved = approvedCount === proposals.length;
    const allRejected = approvedCount === 0;
    const approvedTxIds = proposals
      .filter((p): p is Proposal & { result_transaction_id: number } => p.approval === 'approved' && p.result_transaction_id !== null)
      .map(p => p.result_transaction_id);
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
        <div className="bg-white rounded-2xl w-full max-w-md border border-slate-100 shadow-xl p-8 text-center">
          <div className={`w-16 h-16 rounded-full flex items-center justify-center mx-auto mb-4 ${allApproved ? 'bg-emerald-50' : allRejected ? 'bg-red-50' : 'bg-amber-50'}`}>
            {allApproved
              ? <svg width="32" height="32" viewBox="0 0 24 24" fill="none"><path d="M20 6L9 17l-5-5" stroke="#10b981" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
              : allRejected
                ? <svg width="32" height="32" viewBox="0 0 24 24" fill="none"><path d="M18 6L6 18M6 6l12 12" stroke="#ef4444" strokeWidth="2.5" strokeLinecap="round"/></svg>
                : <span className="text-lg font-bold text-amber-600">{approvedCount}/{proposals.length}</span>
            }
          </div>
          <h3 className="font-semibold text-xl text-slate-900 mb-2">
            {allApproved ? 'Đã phê duyệt!' : allRejected ? 'Đã từ chối!' : 'Đã xử lý!'}
          </h3>
          <p className="text-sm text-slate-500 mb-6">
            {allApproved
              ? 'Đề xuất đã được áp dụng và lưu vào nhật ký.'
              : allRejected
                ? 'Đề xuất đã bị từ chối. Dữ liệu không thay đổi.'
                : `${approvedCount}/${proposals.length} đề xuất đã được áp dụng, số còn lại đã bị từ chối.`}
          </p>
          <div className="flex gap-3">
            <button onClick={onClose}
              className={`py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast ${approvedTxIds.length > 0 ? 'flex-1' : 'w-full'}`}>
              Đóng
            </button>
            {approvedTxIds.length > 0 && (
              <button onClick={() => { stageTransactionHighlight(approvedTxIds); router.push('/user/transactions'); }}
                className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast">
                Xem giao dịch
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl w-full max-w-md border border-slate-100 shadow-xl max-h-[90vh] flex flex-col">
        <div className="px-6 py-4 border-b border-slate-100 flex-shrink-0">
          <div className="flex items-center gap-2.5">
            <AiAvatar className="w-8 h-8" />
            <h3 className="font-semibold text-slate-900">
              {proposals.length > 1 ? `Xác nhận ${proposals.length} đề xuất của Finmate AI` : 'Xác nhận đề xuất của Finmate AI'}
            </h3>
          </div>
        </div>

        <div className="p-6 space-y-3 overflow-y-auto">
          {pending.length > 1 && (
            <div className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-lg bg-slate-50 border border-dashed border-slate-200">
              <p className="text-xs text-slate-500">{pending.length} đề xuất còn chờ xử lý</p>
              <div className="flex items-center gap-3.5 flex-shrink-0">
                <button onClick={() => decideAll(false)} disabled={decidingAll || decidingIds.size > 0}
                  className="text-xs font-semibold text-slate-500 hover:text-slate-700 disabled:opacity-50 transition-fast">
                  Từ chối tất cả
                </button>
                <button onClick={() => decideAll(true)} disabled={decidingAll || decidingIds.size > 0}
                  className="text-xs font-semibold text-emerald-600 hover:text-emerald-700 disabled:opacity-50 transition-fast">
                  Duyệt tất cả
                </button>
              </div>
            </div>
          )}

          {proposals.map(proposal => {
            const isPending = proposal.approval === 'pending';
            const itemDisabled = decidingAll || decidingIds.has(proposal.id);
            return (
              <div key={proposal.id} className={`p-4 rounded-lg bg-slate-50 border border-slate-100 ${isPending ? '' : 'opacity-60'}`}>
                <p className="text-xs font-mono text-slate-400 uppercase tracking-wide mb-2">Hành động đề xuất</p>
                <p className="text-sm font-semibold text-slate-900 flex items-center gap-1.5 mb-2">
                  <Target className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                  {proposal.action}{proposal.category_name ? `: ${proposal.category_name}` : ''}
                </p>
                {proposal.old_value !== null ? (
                  <div className="grid grid-cols-2 gap-3">
                    <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-center">
                      <p className="text-xs text-slate-400 mb-1">Giá trị hiện tại</p>
                      <p className="font-semibold text-red-500">{proposal.old_value}</p>
                    </div>
                    <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-center">
                      <p className="text-xs text-slate-400 mb-1">Giá trị đề xuất</p>
                      <p className="font-semibold text-emerald-600">{proposal.new_value ?? '—'}</p>
                    </div>
                  </div>
                ) : (
                  // No old_value at all means this proposal creates something new (category/
                  // transaction/goal) rather than changing an existing one — a "current value"
                  // card showing "—" would just be empty space, not useful before/after context.
                  <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-center">
                    <p className="text-xs text-slate-400 mb-1">Giá trị đề xuất</p>
                    <p className="font-semibold text-emerald-600">{proposal.new_value ?? '—'}</p>
                  </div>
                )}

                {isPending ? (
                  <div className="flex gap-2 mt-3">
                    <button onClick={() => decideOne(proposal, false)} disabled={itemDisabled}
                      className="flex-1 py-2 rounded-[10px] border border-slate-200 bg-white text-slate-600 text-xs font-semibold hover:bg-slate-50 transition-fast disabled:opacity-60">
                      Từ chối
                    </button>
                    <button onClick={() => decideOne(proposal, true)} disabled={itemDisabled}
                      className="flex-1 py-2 rounded-[10px] bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60">
                      Phê duyệt
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center gap-3 mt-3">
                    <div className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-[10px] text-xs font-semibold ${
                      proposal.approval === 'approved' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-600'
                    }`}>
                      {proposal.approval === 'approved'
                        ? <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"><path d="M20 6L9 17l-5-5"/></svg>
                        : <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"><path d="M18 6L6 18M6 6l12 12"/></svg>}
                      {proposal.approval === 'approved' ? 'Đã phê duyệt' : 'Đã từ chối'}
                    </div>
                    {proposal.approval === 'approved' && proposal.result_transaction_id !== null && (
                      <button onClick={() => { stageTransactionHighlight([proposal.result_transaction_id!]); router.push('/user/transactions'); }}
                        className="text-xs font-semibold text-emerald-700 hover:underline">
                        Xem giao dịch →
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}

          {error && <p className="text-red-500 text-xs">{error}</p>}

          <div className="flex items-start gap-2 p-3 rounded-lg bg-amber-50 border border-amber-200">
            <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0" />
            <p className="text-xs text-slate-500">Dữ liệu chỉ thay đổi sau khi bạn phê duyệt. Finmate AI không tự động thực hiện thay đổi.</p>
          </div>
        </div>

        <div className="px-6 pb-5 flex-shrink-0">
          <button onClick={onClose} className="w-full py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">
            Đóng
          </button>
        </div>
      </div>
    </div>
  );
}

// Deliberately not a full Markdown parser (no library, no dependency) — just the
// handful of constructs the model actually produces in a chat reply: bold, a heading
// line (### ...), and numbered/bulleted list items. Anything else falls through to a
// plain paragraph line, same as before.
const renderInline = (line: string, keyPrefix: string) =>
  line.split(/\*\*(.*?)\*\*/g).map((part, j) =>
    j % 2 === 1 ? <strong key={`${keyPrefix}-${j}`} className="text-slate-900">{part}</strong> : part
  );

const isTableRow = (line: string) => {
  const t = line.trim();
  return t.startsWith('|') && t.endsWith('|') && t.length > 1;
};

const isTableSeparator = (line: string) =>
  /^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?$/.test(line.trim());

const splitTableRow = (line: string) =>
  line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());

function renderAiText(text: string) {
  const lines = text.split('\n');
  const out: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (isTableRow(line) && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const header = splitTableRow(line);
      const rows: string[][] = [];
      let j = i + 2;
      while (j < lines.length && isTableRow(lines[j])) {
        rows.push(splitTableRow(lines[j]));
        j++;
      }
      out.push(
        <div key={i} className="overflow-x-auto">
          <table className="text-sm border-collapse w-full">
            <thead>
              <tr>
                {header.map((cell, ci) => (
                  <th key={ci} className="text-left font-semibold text-slate-900 border-b border-slate-200 px-2 py-1 whitespace-nowrap">
                    {renderInline(cell, `${i}-h-${ci}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, ri) => (
                <tr key={ri}>
                  {row.map((cell, ci) => (
                    <td key={ci} className="text-slate-500 border-b border-slate-100 px-2 py-1 align-top">
                      {renderInline(cell, `${i}-${ri}-${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      i = j;
      continue;
    }

    if (!line.trim()) {
      out.push(<div key={i} className="h-1" />);
      i++;
      continue;
    }

    const heading = line.match(/^#{1,3}\s+(.*)$/);
    if (heading) {
      out.push(
        <p key={i} className="text-sm font-semibold text-slate-900 mt-2 first:mt-0">
          {renderInline(heading[1], `${i}`)}
        </p>
      );
      i++;
      continue;
    }

    const numbered = line.match(/^(\d+)\.\s+(.*)$/);
    if (numbered) {
      out.push(
        <p key={i} className="text-sm text-slate-500 leading-relaxed flex gap-1.5">
          <span className="text-slate-400 font-medium flex-shrink-0">{numbered[1]}.</span>
          <span>{renderInline(numbered[2], `${i}`)}</span>
        </p>
      );
      i++;
      continue;
    }

    const bullet = line.match(/^[-*]\s+(.*)$/);
    if (bullet) {
      out.push(
        <p key={i} className="text-sm text-slate-500 leading-relaxed flex gap-1.5">
          <span className="text-slate-400 flex-shrink-0">•</span>
          <span>{renderInline(bullet[1], `${i}`)}</span>
        </p>
      );
      i++;
      continue;
    }

    out.push(
      <p key={i} className="text-sm text-slate-500 leading-relaxed">
        {renderInline(line, `${i}`)}
      </p>
    );
    i++;
  }

  return out;
}

const WELCOME_MESSAGE: Message = {
  id: 0,
  role: 'ai',
  text: 'Mình là **Finmate**, trợ lý tài chính của bạn. Mình có thể giúp bạn phân tích chi tiêu, theo dõi ngân sách và gợi ý cách tiết kiệm — cứ hỏi mình bất cứ điều gì nhé.\n\nBạn cũng có thể **nói chuyện trực tiếp** với mình, hoặc **chụp ảnh hóa đơn** để mình tự đọc bằng OCR và điền sẵn giao dịch cho bạn xác nhận.',
};

function messageFromRow(r: ChatMessageOut): Message {
  return {
    id: r.id, role: r.role, text: r.content,
    proposals: r.proposals.length > 0
      ? r.proposals.map(p => ({
          id: p.id,
          status: p.approval === 'approved' || p.approval === 'rejected' ? p.approval : undefined,
          transactionId: p.result_transaction_id ?? undefined,
        }))
      : undefined,
    messageId: r.id, feedback: r.feedback ?? undefined,
    chartData: r.chart_data ?? undefined,
    dashboardData: r.dashboard_data ?? undefined,
    budgetCard: r.budget_card ?? undefined,
    goalSimulation: r.goal_simulation ?? undefined,
    transactionList: r.transaction_list ?? undefined,
    transactionDetail: r.transaction_detail ?? undefined,
    topExpenseCompare: r.top_expense_compare ?? undefined,
    spendingPersonality: r.spending_personality ?? undefined,
    ocrResult: r.ocr_result ?? undefined,
    csvPreview: r.csv_preview ?? undefined,
    imageUrl: r.image_url ?? undefined,
    citations: r.citations.length > 0 ? r.citations : undefined,
    historical: true,
  };
}

// "Hôm nay" / "7 ngày qua" / "Cũ hơn" grouping for the history panel, newest first
// within each group (sessions arrive already sorted by updated_at desc).
function groupSessionsByRecency(sessions: ChatSessionOut[]) {
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const sevenDaysAgo = startOfToday - 6 * 24 * 60 * 60 * 1000;
  const today: ChatSessionOut[] = [];
  const week: ChatSessionOut[] = [];
  const older: ChatSessionOut[] = [];
  for (const s of sessions) {
    const t = new Date(s.updated_at).getTime();
    if (t >= startOfToday) today.push(s);
    else if (t >= sevenDaysAgo) week.push(s);
    else older.push(s);
  }
  return [
    { label: 'Hôm nay', items: today },
    { label: '7 ngày qua', items: week },
    { label: 'Cũ hơn', items: older },
  ].filter(g => g.items.length > 0);
}

function sessionTimeLabel(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const isToday = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
  return isToday
    ? d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
}

export default function AiChat() {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([WELCOME_MESSAGE]);
  // Lazy-initialized from sessionStorage (never during SSR) so an unsent draft survives
  // navigating away to another page and back — the component fully unmounts on route
  // change, which would otherwise silently drop whatever the user was mid-typing.
  const [input, setInput] = useState(() =>
    typeof window === 'undefined' ? '' : sessionStorage.getItem(CHAT_DRAFT_STORAGE_KEY) ?? ''
  );
  const [loading, setLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [allCitations, setAllCitations] = useState<WebCitation[]>([]);
  const [sourcesCollapsed, setSourcesCollapsed] = useState(false);
  const [activeProposalIds, setActiveProposalIds] = useState<number[] | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [userFirstName, setUserFirstName] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  // A plain Date.now() can collide when two local messages are created in the same
  // millisecond (e.g. the user-echo + AI-reply pair below) — React then misreconciles
  // the two `key={msg.id}` list items instead of rendering both. An always-increasing
  // counter guarantees distinct ids regardless of timing.
  const messageIdCounter = useRef(Date.now());
  const nextMessageId = () => ++messageIdCounter.current;
  const [speechSupported, setSpeechSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const lastTranscriptRef = useRef('');
  const [pendingVoiceSend, setPendingVoiceSend] = useState<string | null>(null);
  const [voiceMode, setVoiceMode] = useState(false);
  const [ttsError, setTtsError] = useState(false);
  const currentAudioRef = useRef<HTMLAudioElement | null>(null);
  const { confirm, ConfirmDialog } = useConfirm();

  // "Lịch sử hoạt động" — past conversation threads, and which one is currently open.
  // null = a not-yet-started thread (blank/new chat); the next sendMessage() then
  // either creates one (nothing existed yet) or resumes the most recent one.
  const [historyPanelOpen, setHistoryPanelOpen] = useState(false);
  const [sessions, setSessions] = useState<ChatSessionOut[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [currentSessionId, setCurrentSessionId] = useState<number | null>(null);
  // Bumped by every switch away from the thread currently being viewed (new chat,
  // selecting another thread, clearing/deleting the current one) — sendMessage()
  // checks it before applying a reply, so a slow response from a thread the user has
  // since navigated away from doesn't land in the wrong (now-visible) thread's list.
  const activeThreadToken = useRef(0);

  useEffect(() => {
    sessionStorage.setItem(CHAT_DRAFT_STORAGE_KEY, input);
  }, [input]);

  useEffect(() => {
    listCategories('chi').then(setCategories).catch(() => {});
  }, []);

  useEffect(() => {
    apiGetMe()
      .then(me => setUserFirstName(me.full_name.trim().split(/\s+/).pop() ?? ''))
      .catch(() => {});
  }, []);

  useEffect(() => {
    // Chrome/Edge only — Firefox and Safari don't implement this, so the mic button
    // only ever renders when it will actually work.
    const SpeechRecognitionCtor = (window as WindowWithSpeech).webkitSpeechRecognition
      || (window as WindowWithSpeech).SpeechRecognition;
    if (!SpeechRecognitionCtor) return;

    const recognition = new SpeechRecognitionCtor();
    recognition.lang = 'vi-VN';
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      let transcript = '';
      for (let i = 0; i < event.results.length; i++) transcript += event.results[i][0].transcript;
      lastTranscriptRef.current = transcript;
      setInput(transcript);
    };
    recognition.onerror = () => setListening(false);
    recognition.onend = () => {
      setListening(false);
      // onend fires both on natural silence and on the manual stop button — either way
      // means "done talking", so auto-send instead of leaving the transcript sitting in
      // the input for a separate manual send. Routed through state (picked up by the
      // effect below) rather than called directly, since sendMessage defined further
      // down would otherwise close over this effect's mount-time (stale) state.
      const transcript = lastTranscriptRef.current.trim();
      lastTranscriptRef.current = '';
      if (transcript) setPendingVoiceSend(transcript);
    };

    recognitionRef.current = recognition;
    setSpeechSupported(true);
  }, []);

  const toggleListening = () => {
    const recognition = recognitionRef.current;
    if (!recognition) return;
    if (listening) {
      recognition.stop();
      setListening(false);
      return;
    }
    setInput('');
    setListening(true);
    recognition.start();
  };

  const stopSpeaking = () => {
    const audio = currentAudioRef.current;
    if (!audio) return;
    audio.pause();
    URL.revokeObjectURL(audio.src);
    currentAudioRef.current = null;
  };

  // Synthesized server-side (OpenAI TTS) instead of the browser's Web Speech API —
  // window.speechSynthesis only sounds right when the client OS happens to have a
  // Vietnamese voice installed, which many don't, silently falling back to a
  // foreign-accented default that users found hard to understand.
  const speakText = async (text: string) => {
    const clean = text
      .replace(/```[\s\S]*?```/g, '') // code blocks aren't useful spoken aloud
      .replace(/[*_~`#>]/g, '') // markdown emphasis/heading/quote markers
      .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1') // [text](url) -> text
      .replace(/\n{2,}/g, '. ') // paragraph breaks -> a spoken pause
      .trim();
    if (!clean) return;
    stopSpeaking(); // don't overlap with a still-speaking previous reply
    try {
      const blob = await requestTts(clean);
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      currentAudioRef.current = audio;
      audio.addEventListener('ended', () => { URL.revokeObjectURL(url); if (currentAudioRef.current === audio) currentAudioRef.current = null; });
      await audio.play();
    } catch {
      // Voice playback failing shouldn't block the text reply, which is already shown
      // (or its own error path already fires separately for a chat-send failure) — no
      // fallback to the browser's own TTS, since that's exactly the bad-sounding voice
      // this feature replaces. Still surface *something*, though: silently doing
      // nothing left users unsure whether they'd even clicked the right button.
      setTtsError(true);
      window.setTimeout(() => setTtsError(false), 4000);
    }
  };

  const toggleVoiceMode = () => {
    setVoiceMode(v => {
      const next = !v;
      if (!next) stopSpeaking();
      return next;
    });
  };

  useEffect(() => {
    // Resume the most recently active thread, same "reopen where you left off" feel
    // as before sessions existed — listChatSessions() is already sorted newest first.
    listChatSessions()
      .then(async sessionRows => {
        setSessions(sessionRows);
        const mostRecent = sessionRows[0];
        if (!mostRecent) return;
        setCurrentSessionId(mostRecent.id);
        const rows = await getChatSessionMessages(mostRecent.id);
        if (rows.length > 0) {
          setMessages(rows.map(messageFromRow));
          // Sources panel reflects the most recent cited answer only — same "replace,
          // don't accumulate" rule sendMessage() applies for a live turn.
          const lastCited = [...rows].reverse().find(r => r.citations.length > 0);
          if (lastCited) setAllCitations(lastCited.citations);
        }
      })
      .catch(() => {})
      .finally(() => setHistoryLoading(false));
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading, historyLoading]);

  const markProposalResolved = (proposalId: number, approval: 'approved' | 'rejected', transactionId: number | null) => {
    setMessages(m => m.map(x => x.proposals?.some(p => p.id === proposalId)
      ? { ...x, proposals: x.proposals!.map(p => p.id === proposalId ? { ...p, status: approval, transactionId: transactionId ?? undefined } : p) }
      : x));
  };

  const handleClearHistory = async () => {
    if (!(await confirm('Xóa cuộc trò chuyện này?'))) return;
    if (currentSessionId !== null) {
      try {
        await deleteChatSession(currentSessionId);
      } catch {
        // best-effort — still reset the visible thread even if the request fails
      }
      setSessions(s => s.filter(x => x.id !== currentSessionId));
    }
    activeThreadToken.current++;
    setLoading(false);
    setMessages([WELCOME_MESSAGE]);
    setAllCitations([]);
    setCurrentSessionId(null);
  };

  const refreshSessions = () => {
    setSessionsLoading(true);
    listChatSessions().then(setSessions).catch(() => {}).finally(() => setSessionsLoading(false));
  };

  const toggleHistoryPanel = () => {
    setHistoryPanelOpen(open => {
      if (!open) refreshSessions();
      return !open;
    });
  };

  const handleNewChat = async () => {
    setHistoryPanelOpen(false);
    activeThreadToken.current++;
    setLoading(false);
    setMessages([WELCOME_MESSAGE]);
    setAllCitations([]);
    try {
      // Explicitly minted so the next sendMessage() starts a fresh thread instead of
      // resuming the most recently active one (session_id: null's default).
      const session = await createChatSession();
      setCurrentSessionId(session.id);
    } catch {
      setCurrentSessionId(null);
    }
  };

  const handleSelectSession = async (sessionId: number) => {
    setHistoryPanelOpen(false);
    if (sessionId === currentSessionId) return;
    activeThreadToken.current++;
    setLoading(false);
    setHistoryLoading(true);
    try {
      const rows = await getChatSessionMessages(sessionId);
      setMessages(rows.length > 0 ? rows.map(messageFromRow) : [WELCOME_MESSAGE]);
      const lastCited = [...rows].reverse().find(r => r.citations.length > 0);
      setAllCitations(lastCited ? lastCited.citations : []);
      setCurrentSessionId(sessionId);
    } catch {
      // best-effort — leave the currently open thread as-is
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleDeleteSession = async (e: React.MouseEvent, sessionId: number) => {
    e.stopPropagation(); // don't also trigger handleSelectSession on the row
    if (!(await confirm('Xóa cuộc trò chuyện này?'))) return;
    try {
      await deleteChatSession(sessionId);
    } catch {
      return;
    }
    setSessions(s => s.filter(x => x.id !== sessionId));
    if (sessionId === currentSessionId) {
      activeThreadToken.current++;
      setLoading(false);
      setMessages([WELCOME_MESSAGE]);
      setAllCitations([]);
      setCurrentSessionId(null);
    }
  };

  const handleFeedback = async (msg: Message, value: 'up' | 'down') => {
    if (msg.messageId === undefined) return;
    const previous = msg.feedback;
    const next = previous === value ? undefined : value;
    setMessages(m => m.map(x => x.id === msg.id ? { ...x, feedback: next } : x));
    try {
      await setMessageFeedback(msg.messageId, next ?? null);
    } catch {
      setMessages(m => m.map(x => x.id === msg.id ? { ...x, feedback: previous } : x));
    }
  };

  const sendMessage = async (text: string, chartContext?: ChartData) => {
    if (!text.trim() || loading || historyLoading) return;
    // Snapshot which thread this send belongs to — if the user switches threads
    // (new chat / pick another session) before the reply lands, activeThreadToken
    // has moved on and the reply below is discarded instead of landing in whatever
    // thread happens to be on screen when it finally resolves.
    const myThreadToken = activeThreadToken.current;
    const sentForSessionId = currentSessionId;
    const userMsg: Message = { id: nextMessageId(), role: 'user', text };
    setMessages(m => [...m, userMsg]);
    setInput('');
    setLoading(true);
    try {
      const { session_id, used_fallback_model, response, message_id, proposal_ids, user_input_request, chart_data, dashboard_data, budget_card, goal_simulation, transaction_list, transaction_detail, top_expense_compare, spending_personality, suggested_replies, citations } = await sendChatMessage(text, sentForSessionId, voiceMode, chartContext);
      if (activeThreadToken.current !== myThreadToken) return;
      setCurrentSessionId(session_id);
      const aiMsg: Message = {
        id: nextMessageId(),
        role: 'ai',
        text: response,
        messageId: message_id ?? undefined,
        proposals: proposal_ids.length > 0 ? proposal_ids.map(id => ({ id })) : undefined,
        userInputRequest: user_input_request ?? undefined,
        chartData: chart_data ?? undefined,
        dashboardData: dashboard_data ?? undefined,
        budgetCard: budget_card ?? undefined,
        goalSimulation: goal_simulation ?? undefined,
        transactionList: transaction_list ?? undefined,
        transactionDetail: transaction_detail ?? undefined,
        topExpenseCompare: top_expense_compare ?? undefined,
        spendingPersonality: spending_personality ?? undefined,
        suggestedReplies: suggested_replies.length > 0 ? suggested_replies : undefined,
        citations: citations.length > 0 ? citations : undefined,
        usedFallbackModel: used_fallback_model,
      };
      setMessages(m => [...m, aiMsg]);
      // Sources panel reflects this answer only — replace, don't accumulate across turns.
      setAllCitations(citations);
      if (voiceMode) speakText(response);
    } catch (err) {
      if (activeThreadToken.current !== myThreadToken) return;
      const quotaExceeded = err instanceof ApiError && err.status === 402;
      const errMsg: Message = {
        id: nextMessageId(),
        role: 'ai',
        text: quotaExceeded
          ? `${err.message} Vào trang Cài đặt để xem chi tiết gói của bạn.`
          : 'Xin lỗi, Finmate AI hiện không thể phản hồi. Vui lòng kiểm tra kết nối tới máy chủ và thử lại.',
      };
      setMessages(m => [...m, errMsg]);
      if (voiceMode) speakText(errMsg.text);
    } finally {
      if (activeThreadToken.current === myThreadToken) setLoading(false);
    }
  };

  // Fires after the render that set pendingVoiceSend, so this closes over the current
  // (not stale) sendMessage/loading/historyLoading — see the onend handler above.
  useEffect(() => {
    if (pendingVoiceSend === null) return;
    setPendingVoiceSend(null);
    sendMessage(pendingVoiceSend);
  }, [pendingVoiceSend]);

  const handleFileSelected = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = ''; // allow re-selecting the same file later
    if (!file || loading || historyLoading) return;

    const isStatement = /\.(csv|xlsx|xls|txt)$/i.test(file.name);
    const isImage = file.type.startsWith('image/');
    if (!isStatement && !isImage) {
      setMessages(m => [...m, {
        id: nextMessageId(), role: 'ai',
        text: 'Chỉ hỗ trợ ảnh hóa đơn (JPG/PNG/WEBP) hoặc file sao kê CSV/Excel/TXT (.csv, .xlsx, .txt).',
      }]);
      return;
    }

    setMessages(m => [...m, {
      id: nextMessageId(), role: 'user', text: file.name,
      // Instant local preview via the blob: URL — swapped for the real persisted URL
      // (once uploadChatImage below resolves) only in what's sent to logChatTurn; no
      // need to re-render the live bubble with it, the blob: URL already looks right.
      imageUrl: isImage ? URL.createObjectURL(file) : undefined,
    }]);
    setLoading(true);
    const myThreadToken = activeThreadToken.current;
    try {
      if (isImage) {
        const result = await previewOcrScan(file);
        if (activeThreadToken.current !== myThreadToken) return;
        const aiText = result.is_receipt
          ? 'Mình đã đọc được thông tin từ hóa đơn, bạn kiểm tra lại trước khi lưu nhé:'
          : 'Ảnh này có vẻ không phải là hóa đơn/biên lai thanh toán, mình không nhận dạng được giao dịch nào — bạn thử chụp/tải lại đúng ảnh hóa đơn nhé.';
        setMessages(m => [...m, result.is_receipt ? {
          id: nextMessageId(), role: 'ai', text: aiText, ocrResult: result,
        } : {
          id: nextMessageId(), role: 'ai', text: aiText,
        }]);
        // The extraction above is its own LLM call, outside sendMessage()'s normal
        // POST /chat round-trip — without logging it separately, this exchange (and,
        // if this is the conversation's first message, the session itself) never
        // reaches the database and vanishes the moment the page reloads.
        try {
          // Best-effort persist of the photo itself — a failed upload still logs the
          // turn (imageUrl null), it just won't show the picture again after a reload.
          const imageUrl = await uploadChatImage(file).then(r => r.image_url).catch(() => null);
          const { session_id } = await logChatTurn(file.name, aiText, currentSessionId, result, null, imageUrl);
          if (activeThreadToken.current === myThreadToken) setCurrentSessionId(session_id);
        } catch {
          // best-effort — the review card still works this session, just won't survive a reload
        }
      } else {
        const preview = await previewCsvImport(file);
        if (activeThreadToken.current !== myThreadToken) return;
        const aiText = `Mình đã đọc file, có ${preview.valid_count}/${preview.total} dòng hợp lệ. Bạn xem qua rồi xác nhận nhé:`;
        setMessages(m => [...m, {
          id: nextMessageId(), role: 'ai', text: aiText, csvPreview: preview,
        }]);
        try {
          const { session_id } = await logChatTurn(file.name, aiText, currentSessionId, null, preview);
          if (activeThreadToken.current === myThreadToken) setCurrentSessionId(session_id);
        } catch {
          // best-effort — the review card still works this session, just won't survive a reload
        }
      }
    } catch (err) {
      if (activeThreadToken.current !== myThreadToken) return;
      setMessages(m => [...m, {
        id: nextMessageId(), role: 'ai',
        text: err instanceof Error ? err.message : 'Không thể đọc file. Vui lòng thử lại.',
      }]);
    } finally {
      if (activeThreadToken.current === myThreadToken) setLoading(false);
    }
  };

  return (
    // UserSidebarLayout's page-content wrapper reserves lg:pb-6 under every page (room
    // for the floating BackToTop button) and pb-24 below lg (room for the fixed mobile
    // tab bar). This page manages its own full-height layout internally instead of
    // scrolling as a normal page, so `h-full` here resolves to the wrapper's *content*
    // box (i.e. short by that reserved padding) — leaving the wrapper's own background
    // visible as a gap below this panel's input bar. `height:100%` can't be told to
    // include a parent's padding, so grow past it explicitly (calc + matching negative
    // margin so the extra height doesn't also push anything below this panel) — only at
    // lg, where the reservation is pure BackToTop clearance this page doesn't need;
    // pb-24 below lg stays untouched since the mobile tab bar still needs that room.
    <div className="flex h-full lg:h-[calc(100%+1.5rem)] lg:-mb-6 bg-slate-50 relative overflow-hidden">
    <div className="flex flex-col flex-1 min-w-0">
      <div className="p-3 sm:p-5 border-b border-slate-100 bg-white flex items-center gap-2 sm:gap-3 flex-shrink-0">
        <AiAvatar className="w-9 h-9 sm:w-11 sm:h-11 flex-shrink-0" />
        <div className="flex-1 min-w-0">
          <h2 className="font-bold text-slate-900 text-sm sm:text-base">Finmate AI</h2>
          <p className="text-xs text-slate-500 mt-0.5 hidden sm:flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 flex-shrink-0" />
            <span className="truncate">Sẵn sàng trò chuyện cùng bạn</span>
          </p>
        </div>
        <button onClick={toggleVoiceMode} title={voiceMode ? 'Tắt trò chuyện bằng giọng nói — AI thôi đọc câu trả lời' : 'Bật trò chuyện bằng giọng nói — AI tự đọc câu trả lời thành tiếng'}
          className={`text-xs font-semibold flex items-center gap-1.5 px-2 sm:px-2.5 py-1.5 rounded-lg transition-fast flex-shrink-0 ${voiceMode ? 'text-emerald-700 bg-emerald-50 hover:bg-emerald-100' : 'text-slate-400 hover:text-slate-700 hover:bg-slate-100'}`}>
          {voiceMode ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
          <span className="hidden md:inline">Trò chuyện với AI</span>
        </button>
        <button onClick={toggleHistoryPanel} title="Lịch sử hoạt động"
          className={`text-xs font-semibold flex items-center gap-1.5 px-2 sm:px-2.5 py-1.5 rounded-lg transition-fast flex-shrink-0 ${historyPanelOpen ? 'text-emerald-600 bg-emerald-50' : 'text-slate-400 hover:text-emerald-600 hover:bg-emerald-50'}`}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/></svg>
          <span className="hidden md:inline">Lịch sử</span>
        </button>
        <button onClick={handleClearHistory} title="Xóa cuộc trò chuyện"
          className="text-xs font-semibold text-slate-400 hover:text-red-500 flex items-center gap-1.5 px-2 sm:px-2.5 py-1.5 rounded-lg hover:bg-red-50 transition-fast flex-shrink-0">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="3,6 5,6 21,6"/><path d="M19,6v14a2,2 0 01-2,2H7a2,2 0 01-2-2V6m3,0V4a2,2 0 012-2h4a2,2 0 012,2v2"/></svg>
          <span className="hidden md:inline">Xóa</span>
        </button>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-5 space-y-4">
        {historyLoading && (
          <div className="text-center text-slate-400 text-sm py-8">Đang tải cuộc trò chuyện...</div>
        )}
        {!historyLoading && messages.length === 1 && messages[0].id === 0 && (
          <GreetingCard name={userFirstName} onPick={sendMessage} />
        )}
        {!historyLoading && messages.map(msg => (
          msg.id === 0 && messages.length === 1 ? null :
          <div key={msg.id} className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            {msg.role === 'ai' && (
              <AiAvatar className="w-8 h-8 mt-0.5" />
            )}
            <div className={`max-w-2xl ${msg.role === 'user' ? 'max-w-md' : ''}`}>
              {msg.role === 'ai' && msg.usedFallbackModel && (
                <p className="text-[11px] text-amber-600 mb-1 px-1 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3 flex-shrink-0" />
                  Đang dùng model dự phòng do gián đoạn/vượt ngân sách với model chính — chất lượng trả lời có thể khác thường lệ.
                </p>
              )}
              <div className={`${msg.imageUrl ? 'p-1.5' : 'px-4 py-3'} rounded-2xl ${msg.role === 'user' ? 'bg-emerald-600 text-white rounded-tr-md' : 'bg-white border border-slate-200 shadow-sm rounded-tl-md'}`}>
                {msg.role === 'ai' ? (
                  <div className="space-y-1">{renderAiText(msg.text)}</div>
                ) : msg.imageUrl ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={msg.imageUrl} alt={msg.text} className="block max-w-full max-h-64 rounded-xl object-contain" />
                ) : (
                  <p className="text-sm text-white">{msg.text}</p>
                )}
              </div>
              {msg.role === 'ai' && (
                <div className="flex items-center gap-1 mt-1 px-1">
                  <button onClick={() => speakText(msg.text)} aria-label="Nghe câu trả lời này"
                    title="Nghe câu trả lời này"
                    className="p-1 rounded-md transition-fast text-slate-300 hover:text-emerald-600 hover:bg-emerald-50">
                    <Volume2 className="w-3.5 h-3.5" />
                  </button>
                  {msg.messageId !== undefined && (
                    <>
                      <button onClick={() => handleFeedback(msg, 'up')} aria-label="Câu trả lời hữu ích"
                        className={`p-1 rounded-md transition-fast ${msg.feedback === 'up' ? 'text-emerald-600 bg-emerald-50' : 'text-slate-300 hover:text-emerald-600 hover:bg-emerald-50'}`}>
                        <ThumbsUp className="w-3.5 h-3.5" />
                      </button>
                      <button onClick={() => handleFeedback(msg, 'down')} aria-label="Câu trả lời chưa hữu ích"
                        className={`p-1 rounded-md transition-fast ${msg.feedback === 'down' ? 'text-red-500 bg-red-50' : 'text-slate-300 hover:text-red-500 hover:bg-red-50'}`}>
                        <ThumbsDown className="w-3.5 h-3.5" />
                      </button>
                    </>
                  )}
                </div>
              )}
              {msg.proposals && msg.proposals.length > 0 && (() => {
                const total = msg.proposals!.length;
                const pending = msg.proposals!.filter(p => p.status === undefined).length;
                if (pending > 0) {
                  // One button opens one modal for the WHOLE set, whether it's 1 or several —
                  // per Anh's feedback, several expenses described in one message should be a
                  // single approve/reject action, not one per line item.
                  return (
                    <button onClick={() => setActiveProposalIds(msg.proposals!.map(p => p.id))}
                      className="mt-2 flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition-fast">
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round"><path d="M20 6L9 17l-5-5"/></svg>
                      {total > 1 ? `Xem ${total} đề xuất` : 'Xem đề xuất'}
                    </button>
                  );
                }
                const approvedCount = msg.proposals!.filter(p => p.status === 'approved').length;
                const allApproved = approvedCount === total;
                const allRejected = approvedCount === 0;
                const label = allApproved ? 'Đã phê duyệt' : allRejected ? 'Đã từ chối' : `Đã xử lý — ${approvedCount}/${total} phê duyệt`;
                const approvedTxIds = msg.proposals!.filter(p => p.status === 'approved' && p.transactionId !== undefined).map(p => p.transactionId!);
                return (
                  <div className="mt-2 flex items-center gap-3">
                    <div className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold ${
                      allApproved ? 'bg-emerald-50 text-emerald-700' : allRejected ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-700'
                    }`}>
                      {allApproved
                        ? <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><path d="M20 6L9 17l-5-5"/></svg>
                        : <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><path d="M18 6L6 18M6 6l12 12"/></svg>}
                      {label}
                    </div>
                    {approvedTxIds.length > 0 && (
                      <button onClick={() => { stageTransactionHighlight(approvedTxIds); router.push('/user/transactions'); }}
                        className="text-xs font-semibold text-emerald-700 hover:underline">
                        Xem giao dịch →
                      </button>
                    )}
                  </div>
                );
              })()}
              {msg.userInputRequest !== undefined && !loading && msg.id === messages[messages.length - 1].id && (
                <MiniUserInput req={msg.userInputRequest} onAnswer={sendMessage} />
              )}
              {msg.chartData && <MiniChart chart={msg.chartData} onAnalyze={sendMessage} disabled={loading} />}
              {msg.dashboardData && <MiniDashboard data={msg.dashboardData} />}
              {msg.budgetCard && <MiniBudgetCard card={msg.budgetCard} />}
              {msg.goalSimulation && <MiniGoalSimulation data={msg.goalSimulation} />}
              {msg.transactionList && <MiniTransactionList data={msg.transactionList} onPick={sendMessage} />}
              {msg.transactionDetail && <MiniTransactionDetail data={msg.transactionDetail} />}
              {msg.topExpenseCompare && <MiniTopExpenseCompare data={msg.topExpenseCompare} onPick={sendMessage} />}
              {msg.spendingPersonality && <MiniSpendingPersonality data={msg.spendingPersonality} />}
              {msg.ocrResult && <MiniOcrConfirm result={msg.ocrResult} categories={categories} readOnly={msg.historical} />}
              {msg.csvPreview && <MiniCsvConfirm preview={msg.csvPreview} readOnly={msg.historical} />}
              {msg.role === 'ai' && msg.suggestedReplies && !loading && msg.id === messages[messages.length - 1].id && (
                <SuggestionChips suggestions={msg.suggestedReplies} onPick={sendMessage} />
              )}
            </div>
            {msg.role === 'user' && (
              <div className="w-8 h-8 rounded-lg bg-emerald-100 flex items-center justify-center text-slate-900 text-sm font-bold flex-shrink-0 mt-0.5">N</div>
            )}
          </div>
        ))}
        {loading && (
          <div className="flex justify-start">
            <div className="bg-white border border-slate-200 shadow-sm rounded-2xl rounded-tl-md pl-4 pr-3 py-2 flex items-center gap-2">
              <span className="text-sm text-slate-500">Finmate AI đang suy nghĩ để trả lời câu hỏi của bạn</span>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/searching.png" alt="Finmate đang xử lý" className="w-14 h-[76px] object-contain -my-3.5" />
              <div className="flex gap-1 items-center">
                {[0, 1, 2].map(i => (
                  <span key={i} className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-bounce" style={{ animationDelay: `${i * 0.15}s` }} />
                ))}
              </div>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input — bg-slate-50 (not white) so the actual input box below, which is white
          with just a thin border, has real contrast instead of blending into an
          equally-white bar around it. Also matches the messages panel's own background
          above so the two read as one continuous panel — a soft upward shadow (instead
          of the hard border this replaced) still hints that the input bar sits above/on
          top of the scrolling messages, without reintroducing a visible seam color. */}
      <div className="bg-slate-50 flex-shrink-0 shadow-[0_-6px_12px_-6px_rgba(15,23,42,0.06)] relative z-10">
        {ttsError ? (
          <p className="text-center text-[11px] text-amber-600 pt-2">Không thể phát giọng nói lúc này — bạn vẫn có thể đọc câu trả lời bằng chữ.</p>
        ) : (
          <p className="text-center text-[11px] text-slate-400 pt-2">Finmate hỗ trợ quản lý chi tiêu, không thay thế tư vấn đầu tư.</p>
        )}
        <div className="p-4 flex gap-2.5">
          <input ref={fileInputRef} type="file" accept="image/jpeg,image/png,image/webp,.csv,.xlsx,.xls,.txt" className="hidden" onChange={handleFileSelected} />
          <button onClick={() => fileInputRef.current?.click()} disabled={loading || historyLoading} title="Đính kèm ảnh hóa đơn hoặc file sao kê CSV/Excel/TXT"
            className="w-10 h-10 rounded-full border border-slate-200 text-slate-500 flex items-center justify-center transition-fast hover:bg-slate-50 disabled:opacity-40 flex-shrink-0">
            <Paperclip className="w-4 h-4" />
          </button>
          {/* Separate from the paperclip above: accept + capture="environment" opens the
              phone's camera app directly instead of a generic file/gallery picker — one
              tap to a live shot of a receipt, not 2-3 taps through a picker. capture is
              ignored on desktop, where this just behaves like a normal image picker. */}
          <input ref={cameraInputRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={handleFileSelected} />
          <button onClick={() => cameraInputRef.current?.click()} disabled={loading || historyLoading} title="Chụp ảnh hóa đơn — Finmate tự đọc bằng OCR"
            className="w-10 h-10 rounded-full border border-emerald-200 bg-emerald-50 text-emerald-600 flex items-center justify-center transition-fast hover:bg-emerald-100 disabled:opacity-40 flex-shrink-0">
            <Camera className="w-4 h-4" />
          </button>
          {speechSupported && (
            <button onClick={toggleListening} disabled={loading || historyLoading} title={listening ? 'Đang nghe... bấm để dừng' : 'Nói chuyện với Finmate AI (Chrome gửi âm thanh tới máy chủ Google để nhận dạng)'}
              className={`w-10 h-10 rounded-full border flex items-center justify-center transition-fast disabled:opacity-40 flex-shrink-0 ${listening ? 'border-red-300 bg-red-50 text-red-600 animate-pulse' : 'border-emerald-200 bg-emerald-50 text-emerald-600 hover:bg-emerald-100'}`}>
              <Mic className="w-4 h-4" />
            </button>
          )}
          <input type="text" value={input} onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !e.shiftKey && sendMessage(input)}
            disabled={historyLoading}
            placeholder="Hỏi Finmate AI về tài chính của bạn..."
            className="flex-1 pl-[22px] pr-4 py-2 rounded-lg border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500 transition-fast disabled:opacity-60" />
          <button onClick={() => sendMessage(input)} disabled={!input.trim() || loading || historyLoading}
            className="w-10 h-10 rounded-full bg-emerald-600 text-white flex items-center justify-center transition-fast hover:bg-emerald-700 disabled:opacity-40">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22,2 15,22 11,13 2,9"/></svg>
          </button>
        </div>
      </div>

      {activeProposalIds !== null && (
        <HITLModal
          proposalIds={activeProposalIds}
          onClose={() => setActiveProposalIds(null)}
          onResolved={results => results.forEach(r => markProposalResolved(r.id, r.approval, r.result_transaction_id))}
        />
      )}
      {ConfirmDialog}
    </div>
    {allCitations.length > 0 && (
      <SourcesPanel citations={allCitations} collapsed={sourcesCollapsed} onToggle={() => setSourcesCollapsed(v => !v)} />
    )}

    {historyPanelOpen && (
      <div onClick={() => setHistoryPanelOpen(false)} className="absolute inset-0 bg-slate-900/30 z-30 transition-fast" />
    )}
    <div className={`absolute top-0 right-0 h-full w-80 bg-white border-l border-slate-200 shadow-2xl z-40 flex flex-col transition-transform duration-200 ${
      historyPanelOpen ? 'translate-x-0' : 'translate-x-full'
    }`}>
      <div className="px-4 py-4 border-b border-slate-100 flex items-center justify-between flex-shrink-0">
        <span className="text-sm font-bold text-slate-900">Lịch sử hoạt động</span>
        <button onClick={() => setHistoryPanelOpen(false)} title="Đóng"
          className="w-7 h-7 rounded-lg flex items-center justify-center hover:bg-slate-100 transition-fast hover-lift-sm">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#64748b" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M18 6 6 18M6 6l12 12" /></svg>
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-2.5 py-2">
        {sessionsLoading && <div className="text-center text-slate-400 text-xs py-6">Đang tải...</div>}
        {!sessionsLoading && sessions.length === 0 && (
          <div className="text-center text-slate-400 text-xs py-6">Chưa có cuộc trò chuyện nào.</div>
        )}
        {!sessionsLoading && groupSessionsByRecency(sessions).map(group => (
          <div key={group.label}>
            <div className="px-2 pt-3 pb-1.5 text-[10px] font-bold uppercase tracking-wide text-slate-400">{group.label}</div>
            {group.items.map(s => (
              <button key={s.id} type="button" onClick={() => handleSelectSession(s.id)}
                className={`w-full flex items-center gap-2.5 px-2 py-2.5 rounded-lg text-left transition-fast hover-lift group ${
                  s.id === currentSessionId ? 'bg-emerald-50' : 'hover:bg-slate-50'
                }`}>
                <div className={`w-7 h-7 rounded-lg flex items-center justify-center flex-shrink-0 ${s.id === currentSessionId ? 'bg-emerald-100' : 'bg-slate-100'}`}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke={s.id === currentSessionId ? '#059669' : '#64748b'} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                  </svg>
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] font-semibold text-slate-800 truncate">{s.title}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">{sessionTimeLabel(s.updated_at)}</div>
                </div>
                <span onClick={e => handleDeleteSession(e, s.id)} title="Xóa cuộc trò chuyện"
                  className="opacity-0 group-hover:opacity-100 flex-shrink-0 w-6 h-6 rounded-md flex items-center justify-center hover:bg-red-50 transition-fast hover-lift-sm">
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="3,6 5,6 21,6" /><path d="M19,6v14a2,2 0 01-2,2H7a2,2 0 01-2-2V6m3,0V4a2,2 0 012-2h4a2,2 0 012,2v2" /></svg>
                </span>
              </button>
            ))}
          </div>
        ))}
      </div>

      <div className="p-3 border-t border-slate-100 flex-shrink-0">
        <button type="button" onClick={handleNewChat}
          className="w-full flex items-center justify-center gap-1.5 py-2.5 rounded-lg bg-emerald-50 text-emerald-600 text-[13px] font-bold hover:bg-emerald-100 transition-fast">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M12 5v14M5 12h14" /></svg>
          Trò chuyện mới
        </button>
      </div>
    </div>
    </div>
  );
}
