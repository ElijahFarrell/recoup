import type { ActionRequest } from "@/lib/api";
import type { PendingApproval } from "@/lib/caseDigest";
import { AgentTool } from "@/lib/constants";
import { isSendEmail } from "@/lib/timeline";
import { FactsUsed } from "./FactsUsed";
import { FromPicker } from "./FromPicker";
import { MarkedText } from "./MarkedText";

type EmailDraftProps = {
  action: ActionRequest;
  draft: Pick<PendingApproval, "fromMemory" | "isAddressFromWeb" | "replySubject" | "fromAddress">;
  // While it waits for you: the accounts it could go out from instead.
  fromOptions?: string[];
  onPickFrom?: (address: string) => void;
};

// What the agent wants to do: an email exactly as it would be sent, a button on a website, or a lookup in your accounts.
export function EmailDraft({ action, draft, fromOptions = [], onPickFrom }: EmailDraftProps) {
  const { fromMemory, isAddressFromWeb, replySubject, fromAddress } = draft;
  const fields = isSendEmail(action)
    ? { To: action.args.to_address, Subject: replySubject ?? action.args.subject }
    : action.name === AgentTool.PressFinalButton
      ? { Button: String(action.args.button), Site: String(action.args.site), Then: String(action.args.what_happens) }
      : Object.fromEntries(
        Object.entries(action.args).map(([field, value]) => [
          field.replaceAll("_", " "),
          typeof value === "string" ? value : JSON.stringify(value),
        ]),
      );

  const remembered = fromMemory.flatMap(({ words }) => words);

  return (
    <div className="w-full overflow-hidden rounded-lg border bg-background text-sm">
      <dl className="flex flex-col gap-1 border-b px-3 py-2">
        {isSendEmail(action) && fromAddress && (
          <div className="flex gap-3">
            <dt className="w-14 shrink-0 text-muted-foreground">From</dt>
            <dd className="min-w-0 flex-1 wrap-break-word">
              {onPickFrom && fromOptions.length > 1 ? (
                <FromPicker address={fromAddress} options={fromOptions} onPick={onPickFrom} />
              ) : (
                fromAddress
              )}
            </dd>
          </div>
        )}
        {Object.entries(fields).map(([label, value]) => (
          <div key={label} className="flex gap-3">
            <dt className="w-14 shrink-0 text-muted-foreground">{label}</dt>
            <dd className="min-w-0 wrap-break-word">
              <MarkedText text={value} words={remembered} />
            </dd>
          </div>
        ))}
      </dl>
      {isSendEmail(action) && (
        <p className="px-3 py-3 leading-relaxed whitespace-pre-wrap wrap-break-word">
          <MarkedText text={action.args.body} words={remembered} />
        </p>
      )}
      {isAddressFromWeb && (
        <p className="border-t bg-muted/30 px-3 py-2">
          Recoup found this address on the web. Check that it&apos;s on the company&apos;s own website before you approve.
        </p>
      )}
      {fromMemory.length > 0 && <FactsUsed factIds={fromMemory.map(({ fact_id }) => fact_id)} />}
    </div>
  );
}
