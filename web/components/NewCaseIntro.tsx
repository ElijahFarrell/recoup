import { NewCaseForm } from "./NewCaseForm";

export function NewCaseIntro({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-6 px-4 pb-24">
      <div className="flex flex-col gap-2 text-center">
        <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
        <p className="text-balance text-muted-foreground">
          A forgotten subscription, a wrong bill, a refund that never came. An agent takes the case, asks before sending
          anything, and follows up until it&apos;s resolved.
        </p>
      </div>
      <NewCaseForm />
      {children}
    </div>
  );
}
