"use client";

import { useCallback, useState, type ReactNode } from 'react';

interface ConfirmState {
  message: string;
  confirmLabel: string;
}

export function useConfirm() {
  const [state, setState] = useState<ConfirmState | null>(null);
  const [resolver, setResolver] = useState<((value: boolean) => void) | null>(null);

  const confirm = useCallback((message: string, confirmLabel: string = 'Xóa') => {
    return new Promise<boolean>(resolve => {
      setState({ message, confirmLabel });
      setResolver(() => resolve);
    });
  }, []);

  const handle = (result: boolean) => {
    resolver?.(result);
    setState(null);
    setResolver(null);
  };

  const dialog: ReactNode = state && (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl w-full max-w-sm border border-slate-100 shadow-xl p-6">
        <p className="text-sm text-slate-900 font-medium mb-5">{state.message}</p>
        <div className="flex gap-3">
          <button onClick={() => handle(false)}
            className="flex-1 py-2.5 rounded-xl border border-slate-200 text-sm font-semibold text-slate-600 hover:bg-slate-50 transition-fast">
            Hủy
          </button>
          <button onClick={() => handle(true)}
            className="flex-1 py-2.5 rounded-xl bg-red-600 text-white text-sm font-semibold hover:bg-red-700 transition-fast">
            {state.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );

  return { confirm, ConfirmDialog: dialog };
}
