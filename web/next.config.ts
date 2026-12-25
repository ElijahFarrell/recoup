import type { NextConfig } from "next";
import { SIGN_IN_PROBLEM_PARAM } from "./lib/constants";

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

// Set by login_api.py. Only its presence counts here; the API is what checks it.
const SESSION_COOKIE = "recoup_session";

// Before you've signed in, / is the landing page. Choosing it here means neither page has to load
// first to find out. Without WorkOS there's no login, and everyone is in.
const LANDING_REWRITE = {
  source: "/",
  destination: "/welcome",
  missing: [
    { type: "cookie" as const, key: SESSION_COOKIE },
    { type: "query" as const, key: SIGN_IN_PROBLEM_PARAM }, // the sign-in screen explains those
  ],
};

const nextConfig: NextConfig = {
  // Compressing would hold back the live event stream when it passes through here. Vercel
  // compresses pages itself.
  compress: false,
  // Only on your own machine: on Vercel, vercel.json sends /api to the API before Next.js sees it.
  rewrites: async () => ({
    beforeFiles: process.env.WORKOS_CLIENT_ID ? [LANDING_REWRITE] : [],
    afterFiles: process.env.VERCEL ? [] : [{ source: "/api/:path*", destination: `${LOCAL_API_URL}/:path*` }],
    fallback: [],
  }),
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
