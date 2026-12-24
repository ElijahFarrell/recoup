const HEADING = "## ";
const BULLET = "- ";

// Playbooks only use two kinds of Markdown: `## ` headings and `- ` bullets.
export function PlaybookInstructions({ instructions }: { instructions: string }) {
  const sections = instructions.split(`\n${HEADING}`).map((section) => section.replace(HEADING, "").split("\n"));
  return (
    <div className="flex flex-col gap-6">
      {sections.map(([heading, ...lines]) => (
        <section key={heading} className="flex flex-col gap-2">
          <h3 className="font-medium">{heading}</h3>
          <ul className="flex list-disc flex-col gap-1.5 pl-4 leading-relaxed text-pretty marker:text-muted-foreground/50">
            {lines.filter((line) => line.startsWith(BULLET)).map((line) => (
              <li key={line}>{line.slice(BULLET.length)}</li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
