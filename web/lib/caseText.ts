// Reading structure out of the user's own words: a case title, and the money at stake.

const TITLE_MAX_LENGTH = 120;
const TITLE_MIN_SENTENCE_LENGTH = 24;

// A new case is one free-text description. Its first sentence (or first line) becomes the
// title; the whole text becomes the agent's first input, so nothing the user wrote is lost.
// With only files and no words, the first file's name has to do until the case is sorted.
export function titleFromDescription(description: string, fallback = ""): string {
  const firstLine = description.trim().split(/\r?\n/)[0]?.trim() || fallback;
  const sentenceEnd = firstLine.search(/[.!?](\s|$)/);
  const firstSentence = sentenceEnd >= TITLE_MIN_SENTENCE_LENGTH ? firstLine.slice(0, sentenceEnd) : firstLine;
  if (firstSentence.length <= TITLE_MAX_LENGTH) return firstSentence;
  const lastSpace = firstSentence.lastIndexOf(" ", TITLE_MAX_LENGTH - 1);
  return `${firstSentence.slice(0, lastSpace > 0 ? lastSpace : TITLE_MAX_LENGTH - 1)}…`;
}

const DOLLAR_AMOUNT = /\$\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?/;

// The first dollar amount the user mentioned, if any. A stand-in until cases carry an amount
// of their own (see BACKEND_REQUESTS.md).
export function firstDollarAmount(text: string | undefined): number | null {
  const match = text ? DOLLAR_AMOUNT.exec(text) : null;
  if (!match) return null;
  return Number(match[1].replaceAll(",", "") + (match[2] ?? ""));
}
