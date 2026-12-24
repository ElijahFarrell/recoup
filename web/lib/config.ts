// The API is on the same site, so the login cookie reaches it. Deployed, Vercel routes /api there;
// locally, next.config.ts does.
export const API_URL = "/api";

const IS_DEVELOPMENT = process.env.NODE_ENV !== "production";

// Whoever sees "can't reach ReCoup" here is the one who starts the API.
export const IS_API_LOCAL = IS_DEVELOPMENT;

// Developer affordances (simulating an inbound email) show in development, or when asked for.
export const DEV_TOOLS_ENABLED = IS_DEVELOPMENT || process.env.NEXT_PUBLIC_RECOUP_DEV_TOOLS === "1";
