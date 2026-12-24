import type { NextConfig } from "next";

const LOCAL_API_URL = "http://127.0.0.1:8000";

// Inline scripts are allowed because Next.js starts pages with them. Telling them apart needs a
// nonce per request, which would stop pages from being served as static files.
const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:",
  "frame-src https://*.kernel.sh", // the agent's browser
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const nextConfig: NextConfig = {
  // Compressing would hold back the live event stream when it passes through here. Vercel
  // compresses pages itself.
  compress: false,
  // Only on your own machine: on Vercel, vercel.json sends /api to the API before Next.js sees it.
  rewrites: async () => (process.env.VERCEL ? [] : [{ source: "/api/:path*", destination: `${LOCAL_API_URL}/:path*` }]),
  // Not in development, where the dev server needs more than this allows.
  headers: async () =>
    process.env.NODE_ENV === "production"
      ? [
          {
            source: "/(.*)",
            headers: [
              { key: "Content-Security-Policy", value: CONTENT_SECURITY_POLICY },
              { key: "X-Content-Type-Options", value: "nosniff" },
              { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
            ],
          },
        ]
      : [],
};

export default nextConfig;
