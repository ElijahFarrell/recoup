// Text with the given words highlighted. `words` are lowercase.
export function MarkedText({ text, words }: { text: string; words: string[] }) {
  if (words.length === 0) return <>{text}</>;
  const anyWord = words.map((word) => word.replace(/[.*+?^${}()|[\]\\-]/g, "\\$&")).join("|");
  // Splitting on a group keeps the matches, at every odd place.
  // Whole words only: "lakeside" inside billing@lakeside.example isn't one.
  const parts = text.split(new RegExp(`(?<![\\p{L}\\d@.+-])(${anyWord})(?![\\p{L}\\d@+-]|\\.[\\p{L}\\d])`, "giu"));
  return (
    <>
      {parts.map((part, index) =>
        index % 2 === 1 ? (
          <mark key={index} className="rounded-sm bg-amber-200/60 px-0.5 text-inherit dark:bg-amber-400/25">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  );
}
