"use client";

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Camera, ChevronRight, Info, Receipt, Sparkles, Upload } from 'lucide-react';
import { type Category, type OcrScanResult, confirmOcrScan, listCategories, previewOcrScan, stageTransactionHighlight } from '@/lib/api';
import { VnDateInput } from '@/components/VnDateInput';

const parseAmount = (s: string) => Number(s.replace(/\./g, '').replace(/,/g, ''));
const formatAmountInput = (n: number) => (n ? n.toLocaleString('vi-VN') : '');
const todayIso = () => {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
};
const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

type Stage = 'upload' | 'scanning' | 'review' | 'confirming' | 'done';

interface ReviewForm {
  description: string;
  tx_date: string;
  amount: string;
  category_id: number | null;
}

export default function Ocr() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const [stage, setStage] = useState<Stage>('upload');
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState('');
  const [categories, setCategories] = useState<Category[]>([]);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [fileMeta, setFileMeta] = useState<{ name: string; sizeMb: string } | null>(null);
  const [scanResult, setScanResult] = useState<OcrScanResult | null>(null);
  const [form, setForm] = useState<ReviewForm>({ description: '', tx_date: todayIso(), amount: '', category_id: null });
  const [saved, setSaved] = useState<{ id: number; description: string; amount: string } | null>(null);

  const parsedTransactionDate = form.tx_date ? new Date(`${form.tx_date}T00:00:00`) : null;
  const today = new Date(`${todayIso()}T00:00:00`);
  const dateDiffDays = parsedTransactionDate
    ? Math.round((parsedTransactionDate.getTime() - today.getTime()) / 86_400_000)
    : 0;
  const unusualDate = Boolean(parsedTransactionDate && (dateDiffDays > 1 || dateDiffDays < -366));

  useEffect(() => {
    listCategories('chi').then(setCategories).catch(() => {});
  }, []);

  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);

  const reset = () => {
    setStage('upload');
    setError('');
    setScanResult(null);
    setSaved(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setFileMeta(null);
  };

  const handleFile = async (file: File) => {
    if (!ACCEPTED_TYPES.includes(file.type)) {
      setError('Vui lòng chọn ảnh định dạng JPG, PNG hoặc WEBP.');
      return;
    }
    setError('');
    setPreviewUrl(URL.createObjectURL(file));
    setFileMeta({ name: file.name, sizeMb: (file.size / (1024 * 1024)).toFixed(1) });
    setStage('scanning');
    try {
      const result = await previewOcrScan(file);
      if (!result.is_receipt) {
        setError('Ảnh này có vẻ không phải là hóa đơn/biên lai thanh toán — vui lòng chụp/tải lên đúng ảnh hóa đơn.');
        setStage('upload');
        if (previewUrl) URL.revokeObjectURL(previewUrl);
        setPreviewUrl(null);
        setFileMeta(null);
        return;
      }
      setScanResult(result);
      setForm({
        description: result.description || '',
        tx_date: result.tx_date || todayIso(),
        amount: result.amount ? formatAmountInput(result.amount) : '',
        category_id: result.suggested_category_id,
      });
      setStage('review');
    } catch {
      setError('Không thể nhận dạng hóa đơn. Vui lòng thử lại hoặc nhập tay.');
      setStage('upload');
    }
  };

  const handleConfirm = async () => {
    const amount = parseAmount(form.amount);
    if (!form.description.trim() || !amount) {
      setError('Vui lòng nhập đầy đủ tên giao dịch và số tiền hợp lệ.');
      return;
    }
    setError('');
    setStage('confirming');
    try {
      const tx = await confirmOcrScan({
        tx_date: form.tx_date,
        description: form.description,
        type: 'chi',
        amount,
        category_id: form.category_id,
      });
      setSaved({ id: tx.id, description: tx.description, amount: Math.abs(tx.amount).toLocaleString('vi-VN') + 'đ' });
      setStage('done');
    } catch {
      setError('Không thể lưu giao dịch. Vui lòng thử lại.');
      setStage('review');
    }
  };

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center gap-2 mb-1">
        <h2 className="text-xl font-semibold text-slate-900">OCR Hóa đơn</h2>
        <span className="font-mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-600">Nâng cao</span>
      </div>
      <p className="text-sm text-slate-500 -mt-3">Chụp hoặc tải lên hóa đơn để Finmate AI tự động nhận dạng giao dịch</p>

      <div className="bg-amber-50 border border-amber-300 rounded-2xl p-4 flex items-start gap-2">
        <Info className="w-4 h-4 text-amber-500 flex-shrink-0" />
        <p className="text-sm text-slate-500">
          <strong className="text-slate-900">Finmate sẽ không tự động lưu giao dịch cho đến khi bạn xác nhận.</strong> Bạn có thể chỉnh sửa thông tin trước khi lưu.
        </p>
      </div>

      {error && (
        <div className="px-4 py-3 rounded-xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      {stage === 'upload' && (
        <>
          <input ref={fileInputRef} type="file" accept="image/jpeg,image/png,image/webp" className="hidden"
            onChange={e => { const file = e.target.files?.[0]; if (file) handleFile(file); e.target.value = ''; }} />
          {/* Separate from fileInputRef above: accept + capture="environment" opens the
              device camera directly instead of the generic photo/file picker — same trick
              already used for the camera button in the ai-chat upload menu. */}
          <input ref={cameraInputRef} type="file" accept="image/*" capture="environment" className="hidden"
            onChange={e => { const file = e.target.files?.[0]; if (file) handleFile(file); e.target.value = ''; }} />

          {/* Mobile: two explicit actions (scan vs. upload) instead of a drag-and-drop
              zone that assumes a mouse. Desktop keeps the drag-and-drop zone below. */}
          <div className="lg:hidden flex flex-col gap-2.5">
            <button onClick={() => cameraInputRef.current?.click()}
              className="flex items-center gap-3 rounded-2xl p-4 text-left bg-gradient-to-br from-emerald-600 to-emerald-500 hover-lift transition-fast">
              <span className="w-11 h-11 rounded-xl bg-white/20 flex items-center justify-center flex-shrink-0">
                <Camera className="w-5 h-5 text-white" />
              </span>
              <span className="flex-1 min-w-0">
                <span className="block font-semibold text-white text-sm">Quét hóa đơn</span>
                <span className="block text-xs text-emerald-50">Mở camera, chụp trực tiếp</span>
              </span>
              <ChevronRight className="w-4 h-4 text-white/70 flex-shrink-0" />
            </button>
            <button onClick={() => fileInputRef.current?.click()}
              className="flex items-center gap-3 rounded-2xl p-4 text-left bg-slate-50 border border-slate-200 hover-lift transition-fast">
              <span className="w-11 h-11 rounded-xl bg-emerald-50 flex items-center justify-center flex-shrink-0">
                <Upload className="w-5 h-5 text-emerald-600" />
              </span>
              <span className="flex-1 min-w-0">
                <span className="block font-semibold text-slate-900 text-sm">Tải ảnh lên</span>
                <span className="block text-xs text-slate-500">Chọn ảnh có sẵn trong máy</span>
              </span>
              <ChevronRight className="w-4 h-4 text-slate-300 flex-shrink-0" />
            </button>
          </div>

          <div
            onDragOver={e => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={e => {
              e.preventDefault();
              setDragging(false);
              const file = e.dataTransfer.files?.[0];
              if (file) handleFile(file);
            }}
            className={`hidden lg:block border-2 border-dashed rounded-2xl p-12 text-center transition-fast cursor-pointer ${dragging ? 'border-emerald-400 bg-emerald-50' : 'border-slate-200 bg-slate-50 hover:border-emerald-300 hover:bg-slate-100'}`}
            onClick={() => fileInputRef.current?.click()}>
            <Camera className="w-10 h-10 mb-4 mx-auto text-slate-400" />
            <p className="font-semibold text-slate-900 mb-1">Kéo & thả hóa đơn vào đây</p>
            <p className="text-sm text-slate-500 mb-4">hoặc nhấn để chọn file (JPG, PNG, WEBP)</p>
            <button className="px-5 py-2 rounded-xl text-sm font-semibold bg-emerald-600 text-white hover:bg-emerald-700 transition-fast">
              Chọn file
            </button>
          </div>
        </>
      )}

      {(stage === 'scanning' || stage === 'review' || stage === 'confirming') && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Receipt preview */}
          <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 hover-lift transition-fast">
            <h3 className="font-semibold text-slate-900 mb-3">Xem trước hóa đơn</h3>
            <div className="bg-slate-50 rounded-2xl border border-slate-100 p-4 text-center min-h-60 flex flex-col items-center justify-center overflow-hidden">
              {previewUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={previewUrl} alt="Hóa đơn đã tải lên" className="max-h-56 max-w-full object-contain rounded-lg" />
              ) : (
                <Receipt className="w-12 h-12 mb-3 text-slate-300" />
              )}
              {fileMeta && (
                <>
                  <p className="text-sm text-slate-500 mt-3">{fileMeta.name}</p>
                  <p className="text-xs text-slate-400 mt-1">{fileMeta.sizeMb} MB</p>
                </>
              )}
            </div>
            <div className="mt-4 flex items-center gap-2">
              <div className="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden">
                <div className={`h-1.5 rounded-full transition-all ${stage === 'scanning' ? 'bg-emerald-400 animate-pulse' : 'bg-emerald-500'}`} style={{ width: stage === 'scanning' ? '60%' : '100%' }} />
              </div>
              <span className="text-xs text-emerald-600 font-semibold flex-shrink-0">
                {stage === 'scanning' ? 'Đang nhận dạng...' : 'Hoàn tất'}
              </span>
            </div>
          </div>

          {/* Extracted data */}
          <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-5 hover-lift transition-fast">
            <div className="flex items-center gap-2 mb-4">
              <h3 className="font-semibold text-slate-900">Thông tin nhận dạng</h3>
              {scanResult && (
                <span className="font-mono text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-600">
                  AI: {Math.round(scanResult.confidence * 100)}%
                </span>
              )}
            </div>

            {stage === 'scanning' ? (
              <div className="py-16 text-center text-slate-400 text-sm">
                <div className="w-8 h-8 mx-auto mb-3 rounded-full border-2 border-emerald-200 border-t-emerald-500 animate-spin" />
                Finmate AI đang đọc hóa đơn...
              </div>
            ) : (
              <>
                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-500 mb-1">Cửa hàng / Merchant</label>
                    <input type="text" value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                      className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-500 mb-1">Ngày giao dịch</label>
                    <VnDateInput value={form.tx_date} onChange={tx_date => setForm(f => ({ ...f, tx_date }))}
                      className={`w-full px-3 py-2.5 pr-9 rounded-lg border bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500 ${unusualDate ? 'border-amber-400' : 'border-slate-200'}`} />
                    {unusualDate && (
                      <p className="mt-1.5 text-xs leading-5 text-amber-600">⚠ Ngày OCR nhận được khá xa ngày hiện tại. Hãy kiểm tra lại ngày in trên hóa đơn trước khi lưu.</p>
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-500 mb-1">Tổng tiền (VND)</label>
                    <input type="text" value={form.amount} onChange={e => setForm(f => ({ ...f, amount: e.target.value }))} placeholder="VD: 95.000"
                      className="w-full px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500" />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-500 mb-1">Danh mục (AI đề xuất)</label>
                    <div className="flex gap-2">
                      <select value={form.category_id ?? ''} onChange={e => setForm(f => ({ ...f, category_id: e.target.value ? Number(e.target.value) : null }))}
                        className="flex-1 px-3 py-2.5 rounded-lg border border-slate-200 bg-white text-slate-900 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500">
                        <option value="">Chưa chọn danh mục</option>
                        {categories.map(c => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
                      </select>
                      {scanResult?.suggested_category_name && (
                        <div className="px-3 py-2 rounded-lg bg-emerald-50 border border-emerald-300 text-xs text-emerald-600 font-semibold flex items-center gap-1 whitespace-nowrap">
                          <Sparkles className="w-3.5 h-3.5" />{Math.round(scanResult.confidence * 100)}%
                        </div>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex gap-3 mt-5">
                  <button onClick={reset} disabled={stage === 'confirming'}
                    className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast disabled:opacity-60">Hủy</button>
                  <button onClick={handleConfirm} disabled={stage === 'confirming'}
                    className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold transition-fast hover:bg-emerald-700 disabled:opacity-60">
                    {stage === 'confirming' ? 'Đang lưu...' : 'Xác nhận lưu'}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {stage === 'done' && saved && (
        <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-8 text-center max-w-sm mx-auto hover-lift transition-fast">
          <div className="w-16 h-16 rounded-full bg-emerald-50 flex items-center justify-center mx-auto mb-4">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none"><path d="M20 6L9 17l-5-5" stroke="var(--color-success)" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
          </div>
          <h3 className="font-semibold text-xl text-slate-900 mb-2">Đã lưu giao dịch!</h3>
          <p className="text-sm text-slate-500 mb-5">Hóa đơn <strong className="text-slate-900">{saved.amount}</strong> tại <strong className="text-slate-900">{saved.description}</strong> đã được thêm vào danh sách giao dịch.</p>
          <div className="flex gap-3 justify-center">
            <button onClick={reset} className="px-5 py-2 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Scan tiếp</button>
            <button onClick={() => {
              stageTransactionHighlight([saved.id]);
              router.push('/user/transactions');
            }} className="px-5 py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast">Xem giao dịch</button>
          </div>
        </div>
      )}
    </div>
  );
}
