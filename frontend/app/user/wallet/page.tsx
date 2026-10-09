"use client";

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { AlertTriangle, Banknote, Landmark, Wallet as WalletIcon } from 'lucide-react';
import {
  type BankAccount, type SepayAvailableAccount, type Wallet,
  getWallet, linkBankAccount, listBankAccounts, lookupSepayAccount,
  transferWalletMock, unlinkBankAccount, updateCashAccount,
} from '@/lib/api';
import { useConfirm } from '@/components/ConfirmDialog';

const fmt = (n: number) => n.toLocaleString('vi-VN') + 'đ';
const parseAmount = (s: string) => Number(s.replace(/\./g, '').replace(/,/g, ''));
const BANK_ACCOUNTS_POLL_MS = 30_000;

function LinkBankAccountModal({ onClose, onLinked }: { onClose: () => void; onLinked: (acc: BankAccount) => void }) {
  const [accountNumber, setAccountNumber] = useState('');
  const [searching, setSearching] = useState(false);
  const [searched, setSearched] = useState(false);
  const [found, setFound] = useState<SepayAvailableAccount | null>(null);
  const [error, setError] = useState('');
  const [linking, setLinking] = useState(false);

  const handleSearch = async () => {
    const cleaned = accountNumber.trim();
    if (!cleaned) return;
    setSearching(true);
    setSearched(false);
    setError('');
    try {
      setFound(await lookupSepayAccount(cleaned));
      setSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không tra cứu được tài khoản này.');
    } finally {
      setSearching(false);
    }
  };

  const handleLink = async () => {
    if (!found) return;
    setLinking(true);
    setError('');
    try {
      const linked = await linkBankAccount(found.sepay_bank_account_id);
      onLinked(linked);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể liên kết tài khoản này.');
    } finally {
      setLinking(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl w-full max-w-sm border border-slate-100 shadow-xl p-6">
        <h3 className="font-semibold text-lg text-slate-900 mb-1">Liên kết tài khoản ngân hàng</h3>
        <p className="text-xs text-slate-400 mb-4">Nhập số tài khoản đã thêm vào SePay (my.sepay.vn) để tra cứu và đồng bộ giao dịch tự động vào Finmate.</p>
        {error && <p className="text-red-500 text-xs mb-3">{error}</p>}

        <div className="flex gap-2">
          <input value={accountNumber} onChange={e => { setAccountNumber(e.target.value); setSearched(false); }}
            onKeyDown={e => { if (e.key === 'Enter') handleSearch(); }} placeholder="Số tài khoản ngân hàng"
            className="flex-1 min-w-0 px-3 py-2.5 rounded-xl border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
          <button onClick={handleSearch} disabled={searching || !accountNumber.trim()}
            className="px-4 py-2.5 rounded-xl bg-slate-900 text-white text-sm font-semibold hover:bg-slate-800 transition-fast disabled:opacity-60 flex-shrink-0">
            {searching ? '...' : 'Tra cứu'}
          </button>
        </div>

        {searched && !found && (
          <p className="text-sm text-slate-400 text-center py-4">
            Không tìm thấy tài khoản này — kiểm tra lại số tài khoản, đảm bảo đã thêm vào SePay, hoặc tài khoản đã được liên kết rồi.
          </p>
        )}

        {found && (
          <div className="mt-3 flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl border border-emerald-200 bg-emerald-50/40">
            <div className="min-w-0">
              <p className="text-sm font-medium text-slate-900 truncate">{found.bank_name}</p>
              <p className="text-xs text-slate-500">{found.account_number_masked}</p>
            </div>
            <button onClick={handleLink} disabled={linking}
              className="text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg px-3 py-1.5 whitespace-nowrap disabled:opacity-60 flex-shrink-0">
              {linking ? 'Đang liên kết...' : 'Liên kết'}
            </button>
          </div>
        )}

        <button onClick={onClose} className="w-full mt-4 px-4 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">
          Đóng
        </button>
      </div>
    </div>
  );
}

export default function WalletPage() {
  const router = useRouter();
  const { confirm, ConfirmDialog } = useConfirm();
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [bankAccounts, setBankAccounts] = useState<BankAccount[]>([]);
  const [showLinkBank, setShowLinkBank] = useState(false);

  const [topupAmount, setTopupAmount] = useState('');
  const [topupDirection, setTopupDirection] = useState<'in' | 'out'>('in');
  const [topupNote, setTopupNote] = useState('');
  const [topupBusy, setTopupBusy] = useState(false);

  const [editingCash, setEditingCash] = useState(false);
  const [openingBalanceInput, setOpeningBalanceInput] = useState('');
  const [cashBusy, setCashBusy] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      setWallet(await getWallet());
    } catch {
      setError('Không thể tải dữ liệu ví. Vui lòng kiểm tra kết nối tới máy chủ.');
    } finally {
      setLoading(false);
    }
  };

  const loadBankAccounts = () => {
    listBankAccounts().then(setBankAccounts).catch(() => {});
  };

  useEffect(() => {
    loadData();
    loadBankAccounts();
    // Polling (not WebSocket) so a balance/status change from a real SePay webhook
    // shows up without a manual refresh — same pattern as UserSidebarLayout's notification poll.
    const interval = setInterval(loadBankAccounts, BANK_ACCOUNTS_POLL_MS);
    return () => clearInterval(interval);
  }, []);

  const handleUnlinkBank = async (acc: BankAccount) => {
    if (!(await confirm(`Hủy liên kết "${acc.bank_name} ${acc.account_number_masked}"? Giao dịch đã đồng bộ trước đó vẫn được giữ lại.`))) return;
    try {
      await unlinkBankAccount(acc.id);
      setBankAccounts(accs => accs.filter(a => a.id !== acc.id));
    } catch {
      // best-effort — list stays as-is, user can retry
    }
  };

  const handleTopup = async () => {
    const amount = parseAmount(topupAmount);
    if (!amount || amount <= 0) { setError('Vui lòng nhập số tiền hợp lệ.'); return; }
    setTopupBusy(true);
    setError('');
    try {
      const w = await transferWalletMock(amount, topupDirection, topupNote.trim());
      setWallet(w);
      setTopupAmount('');
      setTopupNote('');
      setNotice(topupDirection === 'in' ? `Đã nạp ${fmt(amount)} vào ví (mock).` : `Đã rút ${fmt(amount)} khỏi ví (mock).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể thực hiện giao dịch mock này.');
    } finally {
      setTopupBusy(false);
    }
  };

  const handleSaveOpeningBalance = async () => {
    const amount = parseAmount(openingBalanceInput);
    if (isNaN(amount) || amount < 0) { setError('Vui lòng nhập số dư ban đầu hợp lệ (≥ 0).'); return; }
    setCashBusy(true);
    setError('');
    try {
      const w = await updateCashAccount(amount);
      setWallet(w);
      setEditingCash(false);
      setNotice('Đã cập nhật số dư tiền mặt ban đầu.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể cập nhật số dư tiền mặt.');
    } finally {
      setCashBusy(false);
    }
  };

  if (loading) {
    return <div className="p-6 text-center text-slate-400 text-sm">Đang tải ví điện tử...</div>;
  }

  return (
    <div className="p-6 space-y-5 max-w-4xl">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Ví điện tử</h2>
        <p className="text-sm text-slate-500">Theo dõi số dư tiền mặt và ngân hàng riêng biệt, liên kết ngân hàng để tự động đồng bộ giao dịch, hoặc nạp/rút tiền mock bên dưới để thử các tính năng khác.</p>
      </div>

      {error && <div className="px-4 py-3 rounded-xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>}
      {notice && <div className="px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-sm">{notice}</div>}

      {/* Balance */}
      <div className="bg-white border border-slate-100 shadow-sm rounded-2xl p-6 flex items-center gap-4 hover-lift transition-fast">
        <div className="w-14 h-14 rounded-full bg-emerald-50 flex items-center justify-center flex-shrink-0">
          <WalletIcon className="w-7 h-7 text-emerald-600" />
        </div>
        <div>
          <p className="text-xs text-slate-500 font-medium mb-0.5">Số dư ví hiện tại</p>
          <p className="text-3xl font-extrabold tracking-tight text-slate-900 font-mono">{fmt(wallet?.balance ?? 0)}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">Gồm tiền mặt + tất cả giao dịch, kể cả giao dịch ngân hàng tự động đồng bộ bên dưới.</p>
          {wallet && wallet.available_balance !== wallet.balance && (
            <p className="text-xs text-slate-600 mt-1.5">
              Số dư khả dụng: <span className="font-semibold font-mono text-slate-900">{fmt(wallet.available_balance)}</span>
              <span className="text-slate-400"> — số dư ví trừ phần còn thiếu của các mục tiêu có hạn</span>
            </p>
          )}
          {wallet && wallet.cash.opening_balance === 0 && wallet.balance !== 0 && (
            <p className="text-[11px] text-amber-600 mt-1.5 flex items-center gap-1">
              <AlertTriangle className="w-3 h-3 flex-shrink-0" />
              Số dư này có thể chưa chính xác nếu bạn từng có tiền trước khi dùng Finmate —{' '}
              <button
                onClick={() => { setOpeningBalanceInput(String(wallet.cash.opening_balance)); setEditingCash(true); }}
                className="underline font-semibold hover:text-amber-700"
              >
                thiết lập số dư ban đầu
              </button>
            </p>
          )}
        </div>
      </div>

      {/* Cash account */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 hover-lift transition-fast">
        <div className="flex items-center justify-between mb-1 gap-2 flex-wrap">
          <div className="flex items-center gap-2">
            <Banknote className="w-4 h-4 text-amber-600" />
            <h3 className="font-semibold text-slate-900">Tiền mặt</h3>
          </div>
          {!editingCash && (
            <button onClick={() => { setOpeningBalanceInput(String(wallet?.cash.opening_balance ?? 0)); setEditingCash(true); }}
              className="px-3 py-1.5 rounded-lg border border-slate-200 text-slate-600 text-xs font-semibold hover:bg-slate-50 transition-fast">
              Sửa số dư ban đầu
            </button>
          )}
        </div>
        <p className="text-xs text-slate-400 mb-4">
          Tiền mặt bạn có sẵn trước khi dùng Finmate — khai báo 1 lần để số dư ở đây khớp với thực tế, không chỉ tính từ giao dịch nhập sau này.
        </p>

        {!editingCash ? (
          <div className="flex items-center gap-3 px-3 py-2.5 rounded-xl border border-slate-100 hover-lift transition-fast">
            <div className="w-9 h-9 rounded-lg flex items-center justify-center text-lg flex-shrink-0 bg-amber-50">💵</div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-slate-900">{fmt(wallet?.cash.balance ?? 0)}</p>
              <p className="text-xs text-slate-500 mt-0.5">Số dư ban đầu: {fmt(wallet?.cash.opening_balance ?? 0)}</p>
            </div>
          </div>
        ) : (
          <div className="flex gap-2">
            <input type="text" value={openingBalanceInput} onChange={e => setOpeningBalanceInput(e.target.value)}
              placeholder="VD: 500.000"
              className="flex-1 min-w-0 px-3 py-2.5 rounded-xl border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
            <button onClick={handleSaveOpeningBalance} disabled={cashBusy}
              className="px-4 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60 flex-shrink-0">
              {cashBusy ? '...' : 'Lưu'}
            </button>
            <button onClick={() => setEditingCash(false)} disabled={cashBusy}
              className="px-4 py-2.5 rounded-xl border border-slate-200 text-slate-600 text-sm font-semibold hover:bg-slate-50 transition-fast flex-shrink-0">
              Hủy
            </button>
          </div>
        )}
      </div>

      {/* Linked bank accounts */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 hover-lift transition-fast">
        <div className="flex items-center justify-between mb-1 gap-2 flex-wrap">
          <div className="flex items-center gap-2">
            <Landmark className="w-4 h-4 text-blue-600" />
            <h3 className="font-semibold text-slate-900">Ngân hàng liên kết</h3>
          </div>
          <button onClick={() => setShowLinkBank(true)}
            className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition-fast">
            + Liên kết tài khoản ngân hàng
          </button>
        </div>
        <p className="text-xs text-slate-400 mb-4">
          Liên kết qua SePay (dữ liệu thật) để giao dịch chuyển khoản của bạn tự động ghi nhận vào Finmate, không cần nhập tay. Nhãn &quot;SePay&quot; sẽ hiện trên các giao dịch được đồng bộ.
        </p>
        {bankAccounts.length === 0 ? (
          <div className="text-center py-6 border border-dashed border-slate-200 rounded-xl">
            <Landmark className="w-6 h-6 text-slate-300 mx-auto mb-2" />
            <p className="text-sm text-slate-500">Chưa liên kết tài khoản ngân hàng nào.</p>
            <p className="text-xs text-slate-400 mt-0.5">Liên kết để giao dịch chuyển khoản thật tự động về đây.</p>
          </div>
        ) : (
          <div className="space-y-2">
            {bankAccounts.map(acc => (
              <div key={acc.id} className="flex items-center gap-3 px-3 py-2.5 rounded-xl border border-slate-100 hover-lift transition-fast">
                <div className="w-9 h-9 rounded-lg flex items-center justify-center text-lg flex-shrink-0 bg-blue-50">🏦</div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-medium text-slate-900 truncate">{acc.bank_name} {acc.account_number_masked}</p>
                    <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full whitespace-nowrap ${
                      acc.connection_status === 'connected' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-600'
                    }`}>
                      {acc.connection_status === 'connected' ? 'Đã liên kết' : 'Mất kết nối'}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {acc.current_balance === null
                      ? 'Chưa có dữ liệu số dư — chờ giao dịch đầu tiên'
                      : acc.balance_source === 'real'
                        ? `Số dư ngân hàng: ${fmt(acc.current_balance)}`
                        : `Số dư ước tính: ${fmt(acc.current_balance)} (ngân hàng không cung cấp số dư thật)`}
                  </p>
                </div>
                <button onClick={() => handleUnlinkBank(acc)} aria-label={`Hủy liên kết ${acc.bank_name}`}
                  className="p-1.5 rounded-lg text-slate-300 hover:text-red-500 hover:bg-red-50 transition-fast hover-lift-sm">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M18 6L6 18M6 6l12 12" /></svg>
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Top up / withdraw */}
      <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 max-w-sm hover-lift transition-fast">
        <div className="flex items-center gap-2 mb-1">
          <h3 className="font-semibold text-slate-900 text-sm">Nạp / Rút tiền (mock)</h3>
          <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 font-semibold uppercase tracking-wide">Mock</span>
        </div>
        <p className="text-xs text-slate-400 mb-3">Mô phỏng tiền vào/ra ví — không liên quan tài khoản ngân hàng đã liên kết ở trên.</p>
        <div className="flex gap-1 p-1 bg-slate-100 rounded-lg mb-3">
          {(['in', 'out'] as const).map(d => (
            <button key={d} onClick={() => setTopupDirection(d)}
              className={`flex-1 py-1.5 rounded-md text-xs font-semibold transition-fast ${topupDirection === d ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}>
              {d === 'in' ? 'Nạp tiền' : 'Rút tiền'}
            </button>
          ))}
        </div>
        <input type="text" value={topupAmount} onChange={e => setTopupAmount(e.target.value)} placeholder="VD: 1.000.000"
          className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
        <input type="text" value={topupNote} onChange={e => setTopupNote(e.target.value)} placeholder="Nội dung chuyển khoản (tùy chọn)"
          className="mt-2 w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 placeholder:text-slate-400 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
        <button onClick={handleTopup} disabled={topupBusy}
          className="mt-3 w-full py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60">
          {topupBusy ? 'Đang xử lý...' : topupDirection === 'in' ? 'Nạp tiền' : 'Rút tiền'}
        </button>
      </div>

      <p className="text-center text-[11.5px] text-slate-400">
        Mọi khoản nạp/rút/giao dịch ngân hàng đồng bộ đều được ghi nhận là giao dịch — <button onClick={() => router.push('/user/transactions')} className="text-emerald-600 hover:underline">xem lịch sử giao dịch</button>
      </p>

      {showLinkBank && (
        <LinkBankAccountModal
          onClose={() => setShowLinkBank(false)}
          onLinked={acc => setBankAccounts(accs => [...accs, acc])}
        />
      )}
      {ConfirmDialog}
    </div>
  );
}
