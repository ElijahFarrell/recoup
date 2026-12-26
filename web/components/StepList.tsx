"use client";

import { CheckIcon, CopyIcon, ExternalLinkIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useCopyText } from "@/hooks/useCopyText";
import { useFinishStep } from "@/hooks/useCaseMutations";
import type { PendingStep } from "@/lib/caseDigest";
import { STEP_OUTCOME_LABELS, StepOutcome } from "@/lib/constants";
import { routes } from "@/lib/routes";
import { ConnectCard } from "./ConnectCard";
import { LinkedText } from "./LinkedText";
import { ShowBrowserButton } from "./ShowBrowserButton";
import { SignInCard } from "./SignInCard";

type StepListProps = {
  steps: PendingStep[];
  // On the home page each step names its case; on a case page that's already obvious.
  caseContexts?: Record<string, { title: string }>;
  // Brings back the browser panel, while it's hidden.
  onShowBrowser?: () => void;
};

// Things only you can do, like a form behind your login. The agent waits to hear how it went.
export function StepList({ steps, caseContexts, onShowBrowser }: StepListProps) {
  // Sign-ins you'd rather do on the page itself.
  const [byHand, setByHand] = useState<string[]>([]);
  if (steps.length === 0) return null;
  return (
    <section className="flex flex-col gap-3" aria-label="Steps for you">
      <h2 className="text-sm font-medium text-muted-foreground">Only you can do {steps.length === 1 ? "this one" : "these"}</h2>
      {steps.map((step) => {
        const caseTitle = caseContexts?.[step.caseId]?.title;
        if (step.connector) return <ConnectCard key={step.stepId} step={step} connector={step.connector} caseTitle={caseTitle} />;
        if (step.signIn && !byHand.includes(step.stepId)) {
          const useBrowser = () => {
            setByHand([...byHand, step.stepId]);
            onShowBrowser?.();
          };
          return <SignInCard key={step.stepId} step={step} signIn={step.signIn} caseTitle={caseTitle} onUseBrowser={useBrowser} />;
        }
        return <StepCard key={step.stepId} step={step} caseTitle={caseTitle} onShowBrowser={onShowBrowser} />;
      })}
    </section>
  );
}

function StepCard({ step, caseTitle, onShowBrowser }: { step: PendingStep; caseTitle?: string; onShowBrowser?: () => void }) {
  const finishStep = useFinishStep();
  const [note, setNote] = useState("");
  const finish = (outcome: StepOutcome) => finishStep.mutate({ caseId: step.caseId, stepId: step.stepId, outcome, note: note.trim() });

  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle>{step.title}</CardTitle>
        <CardDescription>
          {caseTitle && (
            <Link href={routes.case(step.caseId)} className="underline-offset-4 hover:underline">
              {caseTitle}
            </Link>
          )}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        <p className="whitespace-pre-wrap">
          <LinkedText text={step.instructions} />
        </p>
        {step.textToPaste && <TextToPaste text={step.textToPaste} />}
        {step.inBrowser ? (
          <>
            <ShowBrowserButton caseId={step.caseId} isOnHome={caseTitle !== undefined} onShow={onShowBrowser} />
            <p className="text-xs text-muted-foreground">
              Passwords you type go to the site, not to your agent. You stay signed in for next time, until you forget the logins on the
              connectors page.
            </p>
          </>
        ) : (
          step.url && <StepLink url={step.url} />
        )}
        <Input
          aria-label="How did it go?"
          placeholder="Optional: what happened, or a confirmation number"
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
        {finishStep.isError && (
          <p role="alert" className="text-destructive">
            Couldn&apos;t save that. Try again.
          </p>
        )}
      </CardContent>
      <CardFooter className="justify-end gap-2">
        <Button variant="outline" disabled={finishStep.isPending} onClick={() => finish(StepOutcome.Stuck)}>
          {STEP_OUTCOME_LABELS[StepOutcome.Stuck]}
        </Button>
        <Button disabled={finishStep.isPending} onClick={() => finish(StepOutcome.Done)}>
          {STEP_OUTCOME_LABELS[StepOutcome.Done]}
        </Button>
      </CardFooter>
    </Card>
  );
}

// The site's name is spelled out, so a wrong address is easy to spot before clicking.
function StepLink({ url }: { url: string }) {
  return (
    <a href={url} target="_blank" rel="noreferrer" className="flex w-fit items-center gap-1.5 font-medium underline underline-offset-4">
      Open {new URL(url).hostname}
      <ExternalLinkIcon className="size-3.5" />
    </a>
  );
}

function TextToPaste({ text }: { text: string }) {
  const { isCopied, copy } = useCopyText(text);
  return (
    <div className="flex items-start gap-2 rounded-lg border bg-background p-3">
      <p className="min-w-0 flex-1 leading-relaxed whitespace-pre-wrap wrap-break-word">{text}</p>
      <Button variant="ghost" size="icon-sm" onClick={copy} aria-label={isCopied ? "Copied" : "Copy the text"}>
        {isCopied ? <CheckIcon /> : <CopyIcon />}
      </Button>
    </div>
  );
}
