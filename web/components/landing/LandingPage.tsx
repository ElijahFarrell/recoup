import Link from "next/link";
import { signInUrl } from "@/lib/api";
import { routes } from "@/lib/routes";
import { CaseCalendar } from "./CaseCalendar";
import { EmailExample } from "./EmailExample";
import { ReceiptDemo } from "./ReceiptDemo";
import { StartForm } from "./StartForm";

const QUESTIONS = [
  {
    question: "Will I always get my money back?",
    answer:
      "No. Some charges turn out to be fair, and some companies say no. Recoup tells you honestly when a charge looks right, or when it's a long shot.",
  },
  {
    question: "What can it see?",
    answer:
      "Only what you share or connect. If you connect your email, it looks for the bills and replies that matter to your case. You can disconnect at any time.",
  },
  {
    question: "What do I have to do?",
    answer:
      "Say what happened, in your own words. Then OK the emails. If a company wants a form or a phone call, you get the exact steps and what to say.",
  },
];

const SECTION = "scroll-mt-16 px-5 py-16 sm:px-[5vw] sm:py-24";
const HEADING = "poster-type text-[clamp(2.6rem,5.4vw,5.25rem)] leading-[0.94]";

export function LandingPage() {
  return (
    <main className="bg-receipt font-poster text-lg text-ink scheme-light">
      <nav className="sticky top-0 z-20 flex h-16 items-center gap-7 bg-carbon px-5 font-medium text-white sm:px-[5vw]">
        <span className="mr-auto text-2xl font-extrabold">Recoup</span>
        <a href="#how" className="max-md:hidden">
          How it works
        </a>
        <a href="#control" className="max-md:hidden">
          You&apos;re in charge
        </a>
        <a href={signInUrl(routes.home)}>Sign in</a>
      </nav>
      <div className="torn-edge relative bg-carbon pb-18 text-white">
        <ReceiptDemo>
          <h1 className="poster-type mt-3 text-[clamp(3.3rem,7.6vw,7.6rem)] leading-[0.9] lg:mt-[6vh]">Get your money back. We&apos;ll do the chasing.</h1>
          <p className="my-7 max-w-[46ch] text-xl text-pretty text-carbon-pale">
            Tell Recoup what went wrong. It writes to the company, follows up for as long as it takes, and checks with you before
            anything is sent.
          </p>
          <a href="#start" className="inline-flex h-14 items-center rounded-sm bg-white px-6 font-semibold text-carbon">
            Get my money back
          </a>
        </ReceiptDemo>
      </div>

      <section id="how" className={SECTION}>
        <h2 className={HEADING}>It takes 24 days. You&apos;re needed for two.</h2>
        <p className="mt-5 max-w-[52ch] text-xl text-pretty text-ink-soft">
          Companies count on you giving up. Recoup doesn&apos;t get busy, and it doesn&apos;t forget. It&apos;s always working on getting
          your money back, even in the weeks you don&apos;t think about it.
        </p>
        <CaseCalendar />
      </section>

      <section id="control" className={`${SECTION} grid items-center gap-10 bg-carbon-pale lg:grid-cols-2 lg:gap-[6vw]`}>
        <div>
          <h2 className={HEADING}>Nothing goes out until you say OK.</h2>
          <p className="mt-5 max-w-[52ch] text-xl text-pretty">
            You read every email first. Change a word, ask for a softer tone, or say no. It&apos;s your name at the bottom, so it&apos;s
            your call.
          </p>
        </div>
        <EmailExample />
      </section>

      <section className={`${SECTION} grid gap-8 lg:grid-cols-3 lg:gap-[4vw]`}>
        {QUESTIONS.map(({ question, answer }) => (
          <div key={question}>
            <h3 className="mb-2.5 text-2xl leading-tight font-bold text-balance">{question}</h3>
            <p className="text-pretty text-ink-soft">{answer}</p>
          </div>
        ))}
      </section>

      <section id="start" className={`${SECTION} bg-carbon text-white`}>
        <h2 className={HEADING}>What do they owe you?</h2>
        <StartForm />
        <footer className="mt-14 flex flex-wrap justify-between gap-x-7 gap-y-2 text-base text-carbon-pale">
          <p>Receipts and dates on this page are examples.</p>
          <Link href={routes.privacy} className="underline underline-offset-4">
            Your privacy, medical bills included
          </Link>
        </footer>
      </section>
    </main>
  );
}
