// Where the browser finds the Chase API. The API must allow this app's origin (CORS_ORIGINS).
export const API_URL = process.env.NEXT_PUBLIC_CHASE_API_URL ?? "http://127.0.0.1:8000";

// Developer affordances (simulating an inbound email) show in development, or when asked for.
export const DEV_TOOLS_ENABLED =
  process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_CHASE_DEV_TOOLS === "1";
