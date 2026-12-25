"use client";

import { useLocalDraft } from "@/hooks/useLocalDraft";
import { signInUrl } from "@/lib/api";
import { STORAGE_KEYS } from "@/lib/constants";
import { routes } from "@/lib/routes";

// What you type here is the new case form's own draft, so it's waiting there once you've signed in.
export function StartForm() {
  const [description, setDescription] = useLocalDraft(STORAGE_KEYS.newCaseDraft);
  return (
    <form
      className="mt-9 flex max-w-4xl gap-2.5 max-md:flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        window.location.assign(signInUrl(routes.newCase));
      }}
    >
      <input
        aria-label="What happened"
        placeholder="Starz charged me $69.99 for another year"
        value={description}
        onChange={(event) => setDescription(event.target.value)}
        className="h-16 min-w-0 flex-1 rounded-sm bg-white px-5 text-ink placeholder:text-ink-soft max-md:flex-none"
      />
      <button type="submit" className="h-16 cursor-pointer rounded-sm bg-ink px-7 font-semibold">
        Get my money back
      </button>
    </form>
  );
}
