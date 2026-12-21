import type { ActionRequest } from "@/lib/api";
import { isSendEmail } from "@/lib/timeline";

// An email that would go out in your name, exactly as it would be sent.
export function EmailDraft({ action }: { action: ActionRequest }) {
  // Only send_email is gated today; show anything else as plain fields.
  const fields = isSendEmail(action)
    ? { To: action.args.to_address, Subject: action.args.subject }
    : Object.fromEntries(
        Object.entries(action.args).map(([field, value]) => [
          field.replaceAll("_", " "),
          typeof value === "string" ? value : JSON.stringify(value),
        ]),
      );

  return (
    <div className="w-full overflow-hidden rounded-lg border bg-background text-sm">
      <dl className="flex flex-col gap-1 border-b px-3 py-2">
        {Object.entries(fields).map(([label, value]) => (
          <div key={label} className="flex gap-3">
            <dt className="w-14 shrink-0 text-muted-foreground">{label}</dt>
            <dd className="min-w-0 wrap-break-word">{value}</dd>
          </div>
        ))}
      </dl>
      {isSendEmail(action) && <p className="px-3 py-3 leading-relaxed whitespace-pre-wrap wrap-break-word">{action.args.body}</p>}
    </div>
  );
}
