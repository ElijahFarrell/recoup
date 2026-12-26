// A web address, without the punctuation of the sentence around it. A bracket only counts as part of it in a pair.
const PAIRED_BRACKETS = "\\([^\\s<>\"()]*\\)";
const WEB_ADDRESS = new RegExp(`(https?://(?:${PAIRED_BRACKETS}|[^\\s<>"()])*(?:${PAIRED_BRACKETS}|[^\\s<>"().,;:!?\\]}'’”*_]))`, "gi");

// Text with its web addresses as links. The whole address stays visible, so you see where a link goes.
export function LinkedText({ text }: { text: string }) {
  // Splitting on a group keeps the matches, at every odd place.
  return text.split(WEB_ADDRESS).map((part, index) =>
    index % 2 === 1 ? (
      <a key={index} href={part} target="_blank" rel="noreferrer" className="wrap-anywhere underline underline-offset-4 hover:no-underline">
        {part}
      </a>
    ) : (
      part
    ),
  );
}
