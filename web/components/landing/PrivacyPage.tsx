import Link from "next/link";
import { PRIVACY_SECTIONS, PRIVACY_UPDATED, type PrivacySection } from "@/lib/privacy";
import { routes } from "@/lib/routes";

const SOURCE_URL = "https://github.com/ElijahFarrell/recoup";

export function PrivacyPage() {
  return (
    <main className="min-h-svh bg-receipt font-poster text-lg text-ink scheme-light">
      <header className="torn-edge relative bg-carbon px-5 pb-16 text-white sm:px-[5vw]">
        <Link href={routes.home} className="flex h-16 items-center text-2xl font-extrabold">
          Recoup
        </Link>
        <h1 className="poster-type mt-8 text-[clamp(2.6rem,5.4vw,5.25rem)] leading-[0.94]">What happens to your data</h1>
        <p className="mt-4 text-carbon-pale">Updated {PRIVACY_UPDATED}</p>
      </header>
      <div className="flex max-w-[calc(65ch+10vw)] flex-col gap-12 px-5 py-14 sm:px-[5vw]">
        {PRIVACY_SECTIONS.map((section) => (
          <Section key={section.id} section={section} />
        ))}
        <p className="border-t-2 border-dashed border-ink/30 pt-6 text-ink-soft">
          You don&apos;t have to take our word for it:{" "}
          <a href={SOURCE_URL} className="underline underline-offset-4">
            all of Recoup&apos;s code is public
          </a>
          .
        </p>
      </div>
    </main>
  );
}

function Section({ section: { id, title, paragraphs, points } }: { section: PrivacySection }) {
  return (
    <section id={id} className="flex scroll-mt-8 flex-col gap-4">
      <h2 className="text-2xl leading-tight font-bold">{title}</h2>
      {paragraphs.map((paragraph) => (
        <p key={paragraph} className="text-pretty">
          {paragraph}
        </p>
      ))}
      {points && (
        <dl className="flex flex-col gap-3">
          {points.map(({ name, text }) => (
            <div key={name}>
              <dt className="inline font-semibold">{name}: </dt>
              <dd className="inline text-ink-soft">{text}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
