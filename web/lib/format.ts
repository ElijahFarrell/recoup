// Formatting for money, dates and times, in the browser's locale and time zone.

const DAY_MS = 24 * 60 * 60 * 1000;

const wholeDollars = new Intl.NumberFormat(undefined, { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const dollarsAndCents = new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" });
const relativeTime = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
const monthDay = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });
const monthDayYear = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" });
const monthDayUtc = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", timeZone: "UTC" });
const clockTime = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });
const fullDateTime = new Intl.DateTimeFormat(undefined, { dateStyle: "full", timeStyle: "short" });

export function formatMoney(dollars: number): string {
  return Number.isInteger(dollars) ? wholeDollars.format(dollars) : dollarsAndCents.format(dollars);
}

function startOfDay(timestamp: number): number {
  const date = new Date(timestamp);
  date.setHours(0, 0, 0, 0);
  return date.getTime();
}

function calendarDaysBetween(from: number, to: number): number {
  return Math.round((startOfDay(to) - startOfDay(from)) / DAY_MS);
}

// "Dec 27", or "Dec 27, 2027" outside the current year.
export function formatDate(isoTimestamp: string, now: number): string {
  const date = new Date(isoTimestamp);
  const sameYear = date.getFullYear() === new Date(now).getFullYear();
  return (sameYear ? monthDay : monthDayYear).format(date);
}

// Allowances renew at midnight UTC. In the reader's own time zone, "Jan 1" could read "Dec 31".
export function formatRenewalDate(isoTimestamp: string): string {
  return monthDayUtc.format(new Date(isoTimestamp));
}

// Day headings in the timeline: "Today", "Yesterday", then dates.
export function formatDayHeading(isoTimestamp: string, now: number): string {
  const daysAgo = calendarDaysBetween(new Date(isoTimestamp).getTime(), now);
  if (daysAgo <= 1 && daysAgo >= 0) return capitalize(relativeTime.format(-daysAgo, "day"));
  return formatDate(isoTimestamp, now);
}

export function formatClockTime(isoTimestamp: string): string {
  return clockTime.format(new Date(isoTimestamp));
}

export function formatFullDateTime(isoTimestamp: string): string {
  return fullDateTime.format(new Date(isoTimestamp));
}

// "just now", "5 minutes ago", "yesterday", "3 days ago", then a date.
export function formatTimeAgo(isoTimestamp: string, now: number): string {
  const secondsAgo = Math.max(0, (now - new Date(isoTimestamp).getTime()) / 1000);
  if (secondsAgo < 45) return relativeTime.format(0, "second");
  if (secondsAgo < 3600) return relativeTime.format(-Math.round(secondsAgo / 60), "minute");
  if (secondsAgo < 6 * 3600) return relativeTime.format(-Math.round(secondsAgo / 3600), "hour");
  const daysAgo = calendarDaysBetween(new Date(isoTimestamp).getTime(), now);
  if (daysAgo === 0) return `today at ${formatClockTime(isoTimestamp)}`;
  if (daysAgo < 7) return relativeTime.format(-daysAgo, "day");
  return formatDate(isoTimestamp, now);
}

// "tomorrow", "in 10 days", "today".
export function formatDaysUntil(isoTimestamp: string, now: number): string {
  return relativeTime.format(calendarDaysBetween(now, new Date(isoTimestamp).getTime()), "day");
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
