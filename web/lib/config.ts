const LOCAL_API_URL = "http://127.0.0.1:8000";

// Where the browser finds the ReCoup API. Deployed, it's /api on the same site. Locally, the API
// must allow this app's origin (CORS_ORIGINS).
export const API_URL = process.env.NEXT_PUBLIC_RECOUP_API_URL ?? LOCAL_API_URL;
export const IS_API_LOCAL = API_URL === LOCAL_API_URL;

// Developer affordances (simulating an inbound email) show in development, or when asked for.
export const DEV_TOOLS_ENABLED =
  process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_RECOUP_DEV_TOOLS === "1";
