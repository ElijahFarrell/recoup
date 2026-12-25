import { useConnectors } from "@/hooks/useConnectors";
import { useFindings } from "@/hooks/useFindings";
import { ConnectGmailButton } from "./ConnectGmailButton";
import { Findings } from "./Findings";
import { NewCaseForm } from "./NewCaseForm";
import { ScanEmail } from "./ScanEmail";

// Home before the first case: what Recoup needs from you, in order. Each step works right here.
export function GettingStarted() {
  const { isAvailable, hasGmail } = useConnectors();
  const hasFindings = useFindings().length > 0;

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-10 px-4 py-10 sm:py-16">
      <div className="flex flex-col gap-2">
        <h2 className="text-2xl font-semibold tracking-tight">Let&apos;s get your money back</h2>
        <p className="text-pretty text-muted-foreground">
          A double charge, a refund that never came, a subscription you forgot. Recoup does the writing and the waiting.
        </p>
      </div>
      <ol className="flex flex-col gap-10 [counter-reset:step]">
        {isAvailable && (
          <Step
            title="Connect your Gmail"
            description="That's where the receipt usually is, and where the company answers. Recoup sends from there, once you've said OK."
            action={<ConnectGmailButton />}
          />
        )}
        <Step title="Say what happened" description="In your own words. The company's name and the amount are a good start.">
          <NewCaseForm />
          {hasFindings ? <Findings /> : hasGmail && <ScanEmail />}
        </Step>
        <Step
          title="Read the email and say OK"
          description="Recoup writes to the company and shows you first. Then it watches for the answer, follows up if none comes, and tells you when it needs you."
        />
      </ol>
    </div>
  );
}

type StepProps = { title: string; description: string; action?: React.ReactNode; children?: React.ReactNode };

function Step({ title, description, action, children }: StepProps) {
  return (
    <li className="grid grid-cols-[1.75rem_1fr] gap-x-3 [counter-increment:step] before:flex before:size-7 before:items-center before:justify-center before:rounded-full before:bg-muted before:text-sm before:font-medium before:content-[counter(step)]">
      <div className="flex min-w-0 flex-col gap-4">
        <div className="flex items-start justify-between gap-4 max-sm:flex-col">
          <div className="flex flex-col gap-0.5">
            <h3 className="leading-7 font-medium">{title}</h3>
            <p className="text-sm text-pretty text-muted-foreground">{description}</p>
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
        {children}
      </div>
    </li>
  );
}
