"use client";

import { useEffect, useState, type RefObject } from 'react';

const SHOW_AFTER_PX = 400;

/** Pass `containerRef` for a page that scrolls inside its own div (the user/admin
 * dashboard layouts). Omit it for a page that scrolls the window itself (landing).
 * Pass `liftPx` (extra bottom offset, in px) to clear the toast stack — both sit
 * in the bottom-right corner, and toasts render above this button (z-40 vs z-30),
 * so without this the two can visually overlap while a toast is showing. */
export function BackToTop({ containerRef, liftPx = 0 }: { containerRef?: RefObject<HTMLDivElement | null>; liftPx?: number }) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = containerRef?.current ?? window;
    const getScrollTop = () => containerRef ? (containerRef.current?.scrollTop ?? 0) : window.scrollY;
    const onScroll = () => setVisible(getScrollTop() > SHOW_AFTER_PX);
    el.addEventListener('scroll', onScroll, { passive: true });
    return () => el.removeEventListener('scroll', onScroll);
  }, [containerRef]);

  if (!visible) return null;

  const scrollToTop = () => {
    if (containerRef) containerRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
    else window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <button
      onClick={scrollToTop}
      aria-label="Quay lại đầu trang"
      title="Quay lại đầu trang"
      style={{ ['--lift' as string]: `${liftPx}px`, transition: 'bottom 0.15s ease' }}
      className="back-to-top fixed right-6 z-30 w-11 h-11 rounded-full bg-white border border-slate-200 shadow-lg flex items-center justify-center text-slate-500 hover:text-rhythm-900 hover:border-rhythm-200 hover-lift transition-fast"
    >
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
        <line x1="12" y1="19" x2="12" y2="5" />
        <polyline points="5,12 12,5 19,12" />
      </svg>
    </button>
  );
}
