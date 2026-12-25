const HEADING = /^#+ /;
const BULLET = /^[-*] /;

// The Markdown our playbooks use: headings and bullets. Anything else you write shows as plain text.
export function PlaybookInstructions({ instructions }: { instructions: string }) {
  return (
    <div className="flex flex-col gap-1.5 leading-relaxed text-pretty">
      {instructions.split("\n").map((line, index) => {
        if (!line.trim()) return null;
        if (HEADING.test(line)) {
          return (
            <h3 key={index} className="mt-4 font-medium first:mt-0">
              {line.replace(HEADING, "")}
            </h3>
          );
        }
        if (BULLET.test(line)) {
          return (
            <p key={index} className="ml-4 list-item list-disc marker:text-muted-foreground/50">
              {line.replace(BULLET, "")}
            </p>
          );
        }
        return <p key={index}>{line}</p>;
      })}
    </div>
  );
}
