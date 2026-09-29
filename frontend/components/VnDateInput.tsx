"use client";

import { useEffect, useRef, useState } from 'react';

interface Props {
  value: string; // ISO "YYYY-MM-DD", or ''
  onChange: (isoDate: string) => void;
  className?: string;
}

function isoToVn(iso: string): string {
  const [y, m, d] = iso.split('-');
  if (!y || !m || !d) return '';
  return `${d}/${m}/${y}`;
}

// Accepts only a complete, real dd/mm/yyyy date — partial typing ("08/") is left as
// text in the field without calling onChange until it resolves to a real date.
function vnToIso(vn: string): string | null {
  const match = vn.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (!match) return null;
  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const date = new Date(year, month - 1, day);
  // JS Date rolls an invalid day (e.g. 31/04) into the next month instead of rejecting
  // it — comparing the parts back out catches that instead of silently accepting it.
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null;
  return `${String(year).padStart(4, '0')}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

// Chrome/Edge render <input type="date"> in the BROWSER's own UI language, not the
// page's `lang` attribute — so a Vietnamese user with an English-language browser sees
// mm/dd/yyyy no matter what the app is in. This always displays dd/mm/yyyy (typing or
// via the native picker beneath the calendar button) so the date never depends on the
// visitor's browser language.
export function VnDateInput({ value, onChange, className }: Props) {
  const [text, setText] = useState(() => isoToVn(value));
  const pickerRef = useRef<HTMLInputElement>(null);

  // Stay in sync when `value` changes from outside (e.g. OCR re-scanning the receipt).
  useEffect(() => { setText(isoToVn(value)); }, [value]);

  return (
    <div className="relative">
      <input
        type="text"
        inputMode="numeric"
        placeholder="dd/mm/yyyy"
        value={text}
        onChange={e => {
          setText(e.target.value);
          const iso = vnToIso(e.target.value);
          if (iso) onChange(iso);
        }}
        onBlur={() => setText(isoToVn(value))} // discard an incomplete/invalid typed value
        className={className}
      />
      <button
        type="button"
        aria-label="Chọn ngày"
        onClick={() => pickerRef.current?.showPicker()}
        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 transition-colors"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>
        </svg>
      </button>
      {/* Native picker only — kept off-screen, never shown as a text field itself
          (its own mm/dd/yyyy rendering is exactly what this component works around). */}
      <input
        ref={pickerRef}
        type="date"
        value={value}
        onChange={e => onChange(e.target.value)}
        tabIndex={-1}
        aria-hidden="true"
        className="absolute inset-0 w-0 h-0 opacity-0 pointer-events-none"
      />
    </div>
  );
}
