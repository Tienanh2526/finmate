import type { NextConfig } from "next";

// Backend URL used server-side only, to proxy /api/* — not baked into the client
// bundle (that's what NEXT_PUBLIC_ vars are for). Deliberately separate from
// NEXT_PUBLIC_API_URL: under docker-compose this server-side proxy runs inside the
// frontend container and must reach the backend via its internal service name
// (http://backend:8000), while NEXT_PUBLIC_API_URL stays the host-published
// http://localhost:8000 that the browser needs. Falls back to NEXT_PUBLIC_API_URL
// for plain host dev (`npm run dev`), where both server and browser use localhost.
const BACKEND_URL =
  process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const nextConfig: NextConfig = {
  // Produces a minimal, self-contained server bundle (.next/standalone) so the
  // Docker image doesn't need to ship node_modules or the full build cache.
  output: "standalone",
  // Hides the Next.js dev-mode route indicator (the black "N" badge, bottom-left) —
  // dev-only cosmetic, never shown in production builds regardless of this setting.
  devIndicators: false,
  async rewrites() {
    // Proxy /api/* through this Next.js server instead of the browser calling the
    // backend's own origin directly. Frontend and backend are separate Railway
    // services on different domains, which made the auth cookie a third-party
    // cookie (SameSite=None) — silently blocked by some mobile browsers, breaking
    // login with no visible error. Routing through the frontend's own origin makes
    // the cookie first-party, unaffected by third-party cookie blocking.
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
};

export default nextConfig;
