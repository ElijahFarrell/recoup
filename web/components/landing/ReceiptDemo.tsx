"use client";

import { useState } from "react";
import { EXAMPLE_CASES } from "@/lib/landing";
import { Receipt } from "./Receipt";

// Pick what happened to you, and that case prints next to the headline.
export function ReceiptDemo({ children }: { children: React.ReactNode }) {
  const [picked, setPicked] = useState(EXAMPLE_CASES[0]);
  return (
    <div className="grid items-start gap-8 px-5 sm:px-[5vw] lg:grid-cols-[minmax(0,1.15fr)_minmax(20rem,27rem)] lg:gap-[6vw]">
      <div>
        {children}
        <div role="group" aria-label="What happened to you?" className="mt-11">
          <p className="mb-2.5 text-carbon-pale" aria-hidden>
            What happened to you?
          </p>
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_CASES.map((example) => (
              <button
                key={example.problem}
                type="button"
                aria-pressed={example === picked}
                onClick={() => setPicked(example)}
                className="cursor-pointer rounded-sm bg-carbon-deep px-4 py-2.5 font-medium aria-pressed:bg-carbon-pale aria-pressed:text-carbon-deep"
              >
                {example.problem}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="lg:min-h-[36rem]" aria-live="polite">
        <div className="relative z-10 mt-2 h-4 rounded-lg bg-carbon-slot" />
        {/* A new key prints it again from the top. */}
        <Receipt key={picked.problem} example={picked} />
      </div>
    </div>
  );
}
