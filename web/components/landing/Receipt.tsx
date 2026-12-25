import type { ExampleCase } from "@/lib/landing";
import { Stamp } from "./Stamp";

const SECONDS_PER_LINE = 0.38;

export function Receipt({ example }: { example: ExampleCase }) {
  const { company, lines, yourPart, refund } = example;
  const totalsAt = lines.length * SECONDS_PER_LINE;
  return (
    <div className="receipt-paper relative mx-3.5 -mt-2 bg-receipt px-4 pt-7 pb-24 font-receipt text-[0.8rem] text-ink sm:px-6 sm:text-sm">
      <p className="text-center text-xl leading-relaxed font-semibold">Recoup</p>
      <p className="mb-2.5 border-b-2 border-dashed border-ink/30 pb-2.5 text-center text-ink-soft">{company}</p>
      {lines.map(({ date, text, amount }, index) => (
        <p key={index} className="print-line flex justify-between gap-3" style={{ animationDelay: `${index * SECONDS_PER_LINE}s` }}>
          <span className="flex">
            <span className="w-[7ch] shrink-0">{date}</span>
            {text}
          </span>
          <span>{amount}</span>
        </p>
      ))}
      <div className="print-block mt-2.5 border-t-2 border-dashed border-ink/30 pt-2.5 font-semibold" style={{ animationDelay: `${totalsAt}s` }}>
        <p className="flex justify-between">
          <span>Your part</span>
          {yourPart}
        </p>
        <p className="flex justify-between text-lg sm:text-xl">
          <span>BACK TO YOU</span>
          {refund}
        </p>
      </div>
      <div className="print-block absolute right-6 bottom-7" style={{ animationDelay: `${totalsAt + 2 * SECONDS_PER_LINE}s` }}>
        <Stamp>REFUNDED</Stamp>
      </div>
    </div>
  );
}
