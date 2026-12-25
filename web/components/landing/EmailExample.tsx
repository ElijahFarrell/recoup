"use client";

import { useState } from "react";
import { Stamp } from "./Stamp";

const FIRM = "My account shows two charges of $186 for one cleaning on November 3. My insurer's statement lists it once.";
const FRIENDLY =
  "I think there's a small mix-up on my account. It shows two charges of $186 for one cleaning on November 3, and my insurer's statement lists it once.";

const BUTTON = "h-14 cursor-pointer rounded-sm px-6 font-semibold";

// A pretend approval: read the email, change its tone, send it.
export function EmailExample() {
  const [isFriendly, setIsFriendly] = useState(false);
  const [isSent, setIsSent] = useState(false);
  return (
    <div className="rounded-sm bg-receipt p-5 sm:p-7">
      <dl className="mb-4 grid grid-cols-[4.5rem_1fr] gap-x-2 border-b-2 border-dashed border-ink/30 pb-4">
        <dt className="text-ink-soft">To</dt>
        <dd>Lakeside Dental, billing</dd>
        <dt className="text-ink-soft">Subject</dt>
        <dd>Charged twice on November 3</dd>
      </dl>
      <div className="flex flex-col gap-3">
        <p>Hello,</p>
        <p aria-live="polite">{isFriendly ? FRIENDLY : FIRM}</p>
        <p>Please refund the second charge and send me a corrected statement.</p>
        <p>
          Thank you,
          <br />
          Sam Rivera
        </p>
      </div>
      <div className="mt-6 flex min-h-14 flex-wrap items-center gap-2.5">
        {isSent ? (
          <Stamp>SENT</Stamp>
        ) : (
          <>
            <button type="button" className={`${BUTTON} bg-carbon text-white`} onClick={() => setIsSent(true)}>
              Looks good, send it
            </button>
            <button type="button" className={`${BUTTON} ring-2 ring-ink/30 ring-inset`} onClick={() => setIsFriendly(!isFriendly)}>
              {isFriendly ? "Make it firmer" : "Make it friendlier"}
            </button>
          </>
        )}
      </div>
    </div>
  );
}
