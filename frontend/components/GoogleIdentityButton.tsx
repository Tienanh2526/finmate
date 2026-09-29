"use client";

import { useEffect, useRef, useState } from "react";

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize(options: { client_id: string; callback: (response: { credential: string }) => void }): void;
          renderButton(element: HTMLElement, options: Record<string, string | number>): void;
        };
      };
    };
  }
}

interface GoogleIdentityButtonProps {
  onCredential: (credential: string) => void;
  disabled?: boolean;
  text?: "signup_with" | "signin_with" | "continue_with";
}

export default function GoogleIdentityButton({ onCredential, disabled = false, text = "continue_with" }: GoogleIdentityButtonProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const callbackRef = useRef(onCredential);
  const [error, setError] = useState("");
  callbackRef.current = onCredential;

  useEffect(() => {
    const clientId = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID;
    if (!clientId) { setError("Google OAuth chưa được cấu hình ở frontend."); return; }

    const render = () => {
      if (!window.google || !containerRef.current) return;
      containerRef.current.innerHTML = "";
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: response => callbackRef.current(response.credential),
      });
      window.google.accounts.id.renderButton(containerRef.current, {
        type: "standard", theme: "outline", size: "large", text,
        shape: "rectangular", logo_alignment: "left", width: containerRef.current.offsetWidth || 400,
      });
    };

    const existing = document.querySelector<HTMLScriptElement>('script[src="https://accounts.google.com/gsi/client"]');
    if (existing) {
      if (window.google) render(); else existing.addEventListener("load", render, { once: true });
      return;
    }
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = render;
    script.onerror = () => setError("Không thể tải Google Sign-In.");
    document.head.appendChild(script);
  }, [text]);

  return (
    <div className={`flex w-full flex-col items-center ${disabled ? "pointer-events-none opacity-60" : ""}`}>
      <div
        ref={containerRef}
        className="min-h-11 w-full max-w-[400px] overflow-hidden rounded-lg"
      />
      {error && <p className="mt-2 text-xs text-red-500">{error}</p>}
    </div>
  );
}
