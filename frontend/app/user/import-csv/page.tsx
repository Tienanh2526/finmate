"use client";

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { AlertTriangle, Check, CheckCircle2, ClipboardCheck, FileText, Sparkles, Upload, X, XCircle } from 'lucide-react';
import {
  type Category, type CsvImportPreview, type CsvImportRow,
  confirmCsvImport, listCategories, previewCsvImport,
} from '@/lib/api';

type Stage = 'upload' | 'preview' | 'confirming' | 'done';

const fmt = (n: number) => n.toLocaleString('vi-VN') + 'đ';
const formatDate = (iso: string) => {
  const [y, m, d] = iso.split('-');
  return `${d}/${m}/${y}`;
};

const SAMPLE_CSV = 'date,description,type,amount,category,note\n'
  + '01/08/2025,Lương tháng 8,thu,15000000,Lương,\n'
  + '31/07/2025,Bún bò Huế,chi,65000,Ăn uống,\n'
  + '30/07/2025,Shopee,chi,450000,Mua sắm,\n';

function downloadSampleCsv() {
  const blob = new Blob([SAMPLE_CSV], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'mau_giao_dich.csv';
  a.click();
  URL.revokeObjectURL(url);
}

export default function ImportCSV() {
  const router = useRouter();
  const [stage, setStage] = useState<Stage>('upload');
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [showInvalid, setShowInvalid] = useState(false);
  const [fileName, setFileName] = useState('');
  const [preview, setPreview] = useState<CsvImportPreview | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [categoryChoice, setCategoryChoice] = useState<Record<number, number | null>>({});
  const [error, setError] = useState('');
  const [confirming, setConfirming] = useState(false);
  const [importedCount, setImportedCount] = useState(0);
  const [recurringDetected, setRecurringDetected] = useState(0);

  const categoriesById: Record<number, Category> = Object.fromEntries(categories.map(c => [c.id, c]));

  const handleFile = async (file: File) => {
    setError('');
    setFileName(file.name);
    setUploading(true);
    try {
      const [previewResult, cats] = await Promise.all([previewCsvImport(file), listCategories()]);
      setPreview(previewResult);
      setCategories(cats);
      setCategoryChoice(
        Object.fromEntries(
          previewResult.rows.map(r => [r.row_number, r.matched_category_id ?? r.suggested_category_id ?? null])
        )
      );
      setStage('preview');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể xử lý file CSV.');
    } finally {
      setUploading(false);
    }
  };

  const setRowCategory = (rowNumber: number, categoryId: number | null) => {
    setCategoryChoice(prev => ({ ...prev, [rowNumber]: categoryId }));
  };

  const categorySource = (row: CsvImportRow): 'matched' | 'ai' | 'manual' | 'none' => {
    const current = categoryChoice[row.row_number] ?? null;
    if (current === null) return 'none';
    if (row.matched_category_id !== null && current === row.matched_category_id) return 'matched';
    if (row.suggested_category_id !== null && current === row.suggested_category_id) return 'ai';
    return 'manual';
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  };

  const handleFileInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) handleFile(file);
    e.target.value = '';
  };

  const validRows = preview?.rows.filter(r => r.valid) ?? [];
  const invalidRows = preview?.rows.filter(r => !r.valid) ?? [];

  const handleConfirmImport = async () => {
    if (!preview) return;
    setConfirming(true);
    setError('');
    try {
      const rows = validRows.map(r => ({
        tx_date: r.tx_date!,
        tx_time: r.tx_time,
        description: r.description!,
        type: r.type!,
        amount: r.amount!,
        category_id: categoryChoice[r.row_number] ?? null,
        note: r.note,
        merchant: r.suggested_merchant,
      }));
      const result = await confirmCsvImport(rows);
      setImportedCount(result.imported);
      setRecurringDetected(result.recurring_detected);
      setStage('done');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể import giao dịch.');
    } finally {
      setConfirming(false);
    }
  };

  const categoryLabel = (row: CsvImportRow) => {
    if (row.matched_category_id) return categoriesById[row.matched_category_id]?.name ?? row.category_name;
    if (row.category_name) return `"${row.category_name}" (chưa khớp)`;
    return '—';
  };

  const reset = () => {
    setStage('upload');
    setPreview(null);
    setCategoryChoice({});
    setFileName('');
    setError('');
  };

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center gap-3 flex-wrap">
        <button onClick={() => router.push('/user/transactions')} className="w-8 h-8 rounded-lg bg-slate-100 hover:bg-slate-200 flex items-center justify-center transition-fast text-slate-500 hover-lift-sm">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><path d="M19 12H5M12 5l-7 7 7 7"/></svg>
        </button>
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Import sao kê</h2>
          <p className="text-sm text-slate-500 mt-0.5">Nhập hàng loạt giao dịch từ file sao kê (CSV)</p>
        </div>
      </div>

      {/* Steps indicator */}
      <div className="flex items-center gap-2">
        {[{ s: 'upload', l: '1. Tải file' }, { s: 'preview', l: '2. Xem trước' }, { s: 'done', l: '3. Hoàn tất' }].map((step, i) => {
          const stageOrder = { upload: 0, preview: 1, confirming: 2, done: 2 };
          const current = stageOrder[stage];
          const active = current >= i;
          return (
            <div key={step.s} className="flex items-center gap-2">
              <div className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full font-mono text-[10px] uppercase tracking-wider transition-fast ${active ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-400'}`}>
                <span className={`w-4 h-4 rounded-full flex items-center justify-center text-[10px] font-bold ${active ? 'bg-emerald-600 text-white' : 'bg-slate-200 text-slate-400'}`}>{i + 1}</span>
                {step.l}
              </div>
              {i < 2 && <div className={`h-px w-6 ${current > i ? 'bg-emerald-300' : 'bg-slate-200'}`} />}
            </div>
          );
        })}
      </div>

      {error && (
        <div className="px-4 py-3 rounded-xl bg-red-50 border border-red-200 text-red-600 text-sm">{error}</div>
      )}

      {/* STAGE: UPLOAD */}
      {stage === 'upload' && (
        <div className="space-y-4">
          {/* Instructions */}
          <div className="bg-white border border-slate-100 rounded-2xl shadow-sm p-5 hover-lift transition-fast">
            <p className="text-sm font-mono uppercase tracking-wide text-slate-900 mb-3">Yêu cầu định dạng CSV</p>
            <div className="grid grid-cols-2 gap-2">
              {[
                { col: 'date', desc: 'Ngày giao dịch (DD/MM/YYYY)', req: true },
                { col: 'description', desc: 'Nội dung giao dịch', req: true },
                { col: 'type', desc: '"thu" hoặc "chi"', req: true },
                { col: 'amount', desc: 'Số tiền (số nguyên, VND)', req: true },
                { col: 'category', desc: 'Danh mục (tùy chọn)', req: false },
                { col: 'note', desc: 'Ghi chú (tùy chọn)', req: false },
              ].map(c => (
                <div key={c.col} className="flex items-center gap-2">
                  <code className="text-xs bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded-lg font-mono">{c.col}</code>
                  <span className="text-xs text-slate-500">{c.desc}</span>
                  {c.req && <span className="text-red-500 text-xs font-bold">*</span>}
                </div>
              ))}
            </div>
            <button onClick={downloadSampleCsv} className="mt-4 flex items-center gap-2 text-xs font-semibold text-slate-500 border border-slate-200 bg-transparent rounded-xl px-3 py-2 hover:bg-slate-50 transition-fast">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="7,10 12,15 17,10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
              Tải file CSV mẫu
            </button>
          </div>

          {/* Drop zone */}
          {!uploading ? (
            <label
              onDragOver={e => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              className={`block border-2 border-dashed rounded-2xl p-14 text-center cursor-pointer transition-fast ${dragging ? 'border-emerald-400 bg-emerald-50 scale-[1.01]' : 'border-slate-200 bg-slate-50 hover:border-emerald-300 hover:bg-slate-100'}`}>
              <input type="file" accept=".csv,.xlsx,.xls,.txt" onChange={handleFileInput} className="hidden" />
              <Upload className="w-10 h-10 mb-4 mx-auto text-slate-400" />
              <p className="font-semibold text-slate-900 mb-1">Kéo & thả file CSV, Excel hoặc TXT vào đây</p>
              <p className="text-sm text-slate-500 mb-4">hoặc nhấn để chọn file .csv/.xlsx/.txt (tối đa 10MB)</p>
              <span className="px-5 py-2 rounded-xl text-sm font-semibold bg-emerald-600 text-white inline-block">
                Chọn file
              </span>
            </label>
          ) : (
            <div className="bg-white border border-slate-100 rounded-2xl shadow-sm p-8 text-center hover-lift transition-fast">
              <p className="font-semibold text-slate-900 mb-1 flex items-center justify-center gap-1.5"><FileText className="w-4 h-4 text-slate-400" />{fileName}</p>
              <p className="text-xs text-slate-500 mb-4">Đang phân tích và kiểm tra dữ liệu...</p>
              <div className="max-w-sm mx-auto">
                <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                  <div className="h-2 rounded-full bg-emerald-500 animate-pulse" style={{ width: '100%' }} />
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* STAGE: PREVIEW */}
      {stage === 'preview' && preview && (
        <div className="space-y-4">
          {/* Summary */}
          <div className="grid grid-cols-3 gap-3">
            <div className="bg-white rounded-2xl p-4 border border-slate-100 shadow-sm text-center hover-lift transition-fast">
              <p className="text-2xl font-semibold text-slate-900">{preview.total}</p>
              <p className="text-xs text-slate-500 mt-0.5">Tổng dòng</p>
            </div>
            <div className="bg-white rounded-2xl p-4 border border-emerald-300 shadow-sm text-center hover-lift transition-fast">
              <p className="text-2xl font-semibold text-emerald-600">{preview.valid_count}</p>
              <p className="text-xs text-emerald-600 mt-0.5 flex items-center justify-center gap-1"><CheckCircle2 className="w-3 h-3" />Hợp lệ</p>
            </div>
            <div className="bg-white rounded-2xl p-4 border border-red-300 shadow-sm text-center hover-lift transition-fast">
              <p className="text-2xl font-semibold text-red-500">{preview.invalid_count}</p>
              <p className="text-xs text-red-500 mt-0.5 flex items-center justify-center gap-1"><XCircle className="w-3 h-3" />Không hợp lệ</p>
            </div>
          </div>

          {preview.invalid_count > 0 && (
            <div className="bg-red-50 border border-red-300 rounded-2xl p-4 flex items-start gap-3">
              <AlertTriangle className="w-5 h-5 text-red-500 flex-shrink-0" />
              <div className="flex-1">
                <p className="text-sm font-semibold text-slate-900">{preview.invalid_count} giao dịch không hợp lệ sẽ không được import</p>
                <p className="text-xs text-slate-500 mt-0.5">Các dòng được tô đỏ bên dưới. Sửa file CSV và tải lại nếu cần.</p>
              </div>
              <button onClick={() => setShowInvalid(v => !v)} className="text-xs text-slate-500 border border-slate-200 bg-white rounded-xl px-2.5 py-1.5 hover:bg-slate-50 transition-fast flex-shrink-0">
                {showInvalid ? 'Ẩn' : 'Xem lỗi'}
              </button>
            </div>
          )}

          {validRows.some(r => r.suggested_category_id !== null) && (
            <div className="bg-emerald-50 border border-emerald-300 rounded-2xl p-4 flex items-start gap-3">
              <Sparkles className="w-5 h-5 text-emerald-600 flex-shrink-0" />
              <div className="flex-1">
                <p className="text-sm font-semibold text-slate-900">Danh mục được AI gợi ý cho các giao dịch không có danh mục khớp sẵn</p>
                <p className="text-xs text-slate-500 mt-0.5">Kiểm tra và chỉnh lại ở cột &quot;Danh mục&quot; bên dưới nếu AI đoán sai — không có gì được lưu cho tới khi bạn xác nhận import.</p>
              </div>
            </div>
          )}

          {/* Confirm action — up here too, not just after the table, so it's reachable
              without scrolling past a long statement first. */}
          <div className="flex gap-3">
            <button onClick={reset} className="px-5 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Hủy</button>
            <button onClick={() => setStage('confirming')} disabled={preview.valid_count === 0}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-50">
              Xác nhận import <strong>{preview.valid_count}</strong> giao dịch hợp lệ →
            </button>
          </div>

          {/* Table */}
          <div className="bg-white rounded-2xl border border-slate-100 shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
              <span className="text-xs font-mono uppercase tracking-wide text-slate-500">Xem trước dữ liệu</span>
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={showInvalid} onChange={e => setShowInvalid(e.target.checked)} className="accent-emerald-600 w-3.5 h-3.5" />
                <span className="text-xs text-slate-500">Hiển thị dòng lỗi</span>
              </label>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-100 bg-slate-50">
                    {['#', 'Ngày', 'Nội dung', 'Loại', 'Số tiền', 'Danh mục', 'Trạng thái'].map(h => (
                      <th key={h} className="text-left py-2.5 px-3 text-xs font-mono uppercase tracking-wide text-slate-400 whitespace-nowrap">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(showInvalid ? preview.rows : validRows).map(row => (
                    <tr key={row.row_number} className={`border-b border-slate-100 ${!row.valid ? 'bg-red-50' : 'hover:bg-slate-50'} transition-fast`}>
                      <td className="py-2.5 px-3 text-xs text-slate-400">{row.row_number}</td>
                      <td className={`py-2.5 px-3 text-xs font-mono ${!row.tx_date ? 'text-red-500 font-semibold' : 'text-slate-500'}`}>{row.tx_date ? formatDate(row.tx_date) : '—'}</td>
                      <td className={`py-2.5 px-3 text-sm font-medium ${!row.description ? 'text-red-500' : 'text-slate-900'}`}>
                        {row.description || <em className="not-italic text-red-400">Trống</em>}
                        {row.suggested_merchant && (
                          <span className="block text-[10px] font-normal text-violet-600 flex items-center gap-1 mt-0.5">
                            <Sparkles className="w-2.5 h-2.5" />{row.suggested_merchant}
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {row.type ? (
                          <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${row.type === 'thu' ? 'bg-emerald-100 text-emerald-700' : 'bg-red-100 text-red-600'}`}>
                            {row.type === 'thu' ? 'Thu' : 'Chi'}
                          </span>
                        ) : <span className="text-red-400 text-xs">—</span>}
                      </td>
                      <td className={`py-2.5 px-3 text-sm font-mono font-semibold ${row.type === 'thu' ? 'text-emerald-600' : 'text-red-500'}`}>
                        {row.amount ? fmt(row.amount) : <span className="text-red-400">—</span>}
                      </td>
                      <td className="py-2.5 px-3 text-xs text-slate-500">
                        {row.valid ? (
                          <div className="flex flex-col gap-1 min-w-[160px]">
                            <select
                              value={categoryChoice[row.row_number] ?? ''}
                              onChange={e => setRowCategory(row.row_number, e.target.value ? Number(e.target.value) : null)}
                              className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-1.5 py-1 text-slate-900 focus:outline-none focus:border-emerald-500"
                            >
                              <option value="">— Chưa phân loại —</option>
                              {categories.filter(c => c.type === row.type).map(c => (
                                <option key={c.id} value={c.id}>{c.icon} {c.name}</option>
                              ))}
                            </select>
                            {categorySource(row) === 'matched' && (
                              <span className="text-[10px] text-emerald-600 flex items-center gap-1"><Check className="w-2.5 h-2.5" />Khớp chính xác</span>
                            )}
                            {categorySource(row) === 'ai' && (
                              <span className="text-[10px] text-emerald-600 flex items-center gap-1">
                                <Sparkles className="w-2.5 h-2.5" />AI gợi ý ({Math.round((row.suggestion_confidence ?? 0) * 100)}%)
                              </span>
                            )}
                          </div>
                        ) : categoryLabel(row)}
                      </td>
                      <td className="py-2.5 px-3">
                        {row.valid
                          ? <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-medium inline-flex items-center gap-1"><Check className="w-3 h-3" />Hợp lệ</span>
                          : <div>
                              <span className="text-xs px-2 py-0.5 rounded-full bg-red-100 text-red-600 font-medium inline-flex items-center gap-1"><X className="w-3 h-3" />Lỗi</span>
                              <p className="text-xs text-red-500 mt-0.5">{row.error}</p>
                            </div>
                        }
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="flex gap-3">
            <button onClick={reset} className="px-5 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Hủy</button>
            <button onClick={() => setStage('confirming')} disabled={preview.valid_count === 0}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-50">
              Xác nhận import <strong>{preview.valid_count}</strong> giao dịch hợp lệ →
            </button>
          </div>
        </div>
      )}

      {/* STAGE: CONFIRMING */}
      {stage === 'confirming' && preview && (
        <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-8 max-w-lg mx-auto text-center hover-lift transition-fast">
          <div className="w-16 h-16 rounded-full bg-emerald-50 flex items-center justify-center mx-auto mb-4"><ClipboardCheck className="w-7 h-7 text-emerald-600" /></div>
          <h3 className="font-semibold text-xl text-slate-900 mb-2">Xác nhận import?</h3>
          <p className="text-sm text-slate-500 mb-1">
            Sẽ thêm <strong className="text-emerald-600">{preview.valid_count} giao dịch hợp lệ</strong> vào tài khoản.
          </p>
          <p className="text-xs text-slate-400 mb-6">{preview.invalid_count} giao dịch không hợp lệ sẽ bị bỏ qua.</p>
          <div className="flex gap-3">
            <button onClick={() => setStage('preview')} disabled={confirming} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast disabled:opacity-50">Quay lại</button>
            <button onClick={handleConfirmImport} disabled={confirming}
              className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast disabled:opacity-60">
              {confirming ? 'Đang import...' : 'Xác nhận import'}
            </button>
          </div>
        </div>
      )}

      {/* STAGE: DONE */}
      {stage === 'done' && (
        <div className="bg-white rounded-2xl border border-slate-100 shadow-sm p-10 max-w-lg mx-auto text-center hover-lift transition-fast">
          <div className="w-20 h-20 rounded-full bg-emerald-50 flex items-center justify-center mx-auto mb-5">
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none"><path d="M20 6L9 17l-5-5" stroke="var(--color-success)" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
          </div>
          <h3 className="font-semibold text-2xl text-slate-900 mb-2">Import thành công!</h3>
          <p className="text-slate-500 mb-1">Đã thêm <strong className="text-emerald-600">{importedCount} giao dịch</strong> vào tài khoản.</p>
          {preview && preview.invalid_count > 0 && <p className="text-xs text-slate-400 mb-6">{preview.invalid_count} dòng không hợp lệ đã bị bỏ qua.</p>}
          {recurringDetected > 0 && (
            <p className="text-sm text-emerald-700 bg-emerald-50 border border-emerald-100 rounded-xl px-4 py-2.5 mb-6">
              Phát hiện <strong>{recurringDetected} giao dịch định kỳ</strong> mới — xác nhận ở thẻ &quot;Giao dịch định kỳ&quot; trên trang Tổng quan.
            </p>
          )}
          <div className="flex gap-3 justify-center">
            <button onClick={reset} className="px-5 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">Import thêm</button>
            <button onClick={() => router.push(recurringDetected > 0 ? '/user/dashboard' : '/user/transactions')}
              className="px-5 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-fast">
              {recurringDetected > 0 ? 'Xem Tổng quan' : 'Xem giao dịch'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
