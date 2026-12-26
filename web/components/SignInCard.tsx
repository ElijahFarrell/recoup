import { TriangleAlertIcon } from "lucide-react";
import Link from "next/link";
import { useId } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { useSignInStep } from "@/hooks/useSignInStep";
import type { PendingStep, SignIn } from "@/lib/caseDigest";
import { LoginAsk, SITE_SOURCE_WARNINGS } from "@/lib/constants";
import { routes } from "@/lib/routes";

type SignInCardProps = { step: PendingStep; signIn: SignIn; caseTitle?: string; onUseBrowser: () => void };

// Your password goes from here into the website and nowhere else. The site's name is the browser's
// real address, not what the agent calls it.
export function SignInCard({ step, signIn: { site, asksFor, siteFrom }, caseTitle, onUseBrowser }: SignInCardProps) {
  const { submit, isBusy, problem } = useSignInStep(step);
  const isCode = asksFor === LoginAsk.Code;

  return (
    <form onSubmit={submit}>
      <Card size="sm">
        <CardHeader>
          <CardTitle className="wrap-anywhere">
            {isCode ? "Enter the code from" : "Sign in to"} {site}
          </CardTitle>
          <CardDescription>
            {caseTitle ? (
              <Link href={routes.case(step.caseId)} className="underline-offset-4 hover:underline">
                {caseTitle}
              </Link>
            ) : (
              step.instructions
            )}
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 text-sm">
          {siteFrom && (
            <Alert>
              <TriangleAlertIcon />
              <AlertDescription>{SITE_SOURCE_WARNINGS[siteFrom]}</AlertDescription>
            </Alert>
          )}
          {asksFor === LoginAsk.Login && <Field label="Email or username" name="username" isDisabled={isBusy} autoComplete="username" />}
          {isCode ? (
            <Field label="Code" name="code" isDisabled={isBusy} isSecret inputMode="numeric" autoComplete="one-time-code" />
          ) : (
            <Field label="Password" name="password" isDisabled={isBusy} isSecret type="password" autoComplete="current-password" />
          )}
          <p className="text-xs text-muted-foreground">
            Used once, then forgotten. Your agent never sees it.
            {!isCode && " If your browser offers to save it, say no, or it will fill it in here for other sites too."}
          </p>
          {problem && (
            <p role="alert" className="text-destructive">
              {problem}
            </p>
          )}
        </CardContent>
        <CardFooter className="justify-end gap-2">
          {caseTitle ? (
            <Button variant="ghost" nativeButton={false} render={<Link href={routes.case(step.caseId)} />}>
              Use the browser myself
            </Button>
          ) : (
            <Button type="button" variant="ghost" disabled={isBusy} onClick={onUseBrowser}>
              Use the browser myself
            </Button>
          )}
          <Button type="submit" disabled={isBusy}>
            {isBusy && <Spinner />}
            {isCode ? "Send code" : isBusy ? "Signing in" : "Sign in"}
          </Button>
        </CardFooter>
      </Card>
    </form>
  );
}

type FieldProps = Pick<React.ComponentProps<"input">, "name" | "type" | "inputMode" | "autoComplete"> & {
  label: string;
  isDisabled: boolean;
  isSecret?: boolean;
};

function Field({ label, isDisabled, isSecret, ...input }: FieldProps) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        required
        readOnly={isDisabled}
        data-secret={isSecret || undefined}
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        {...input}
      />
    </div>
  );
}
