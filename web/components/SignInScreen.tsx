"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { signInUrl } from "@/lib/api";
import { SIGN_IN_PROBLEM_LABELS, SIGN_IN_PROBLEM_PARAM, type SignInProblem } from "@/lib/constants";
import { routes } from "@/lib/routes";

export function SignInScreen() {
  const pathname = usePathname();
  return (
    <main className="flex min-h-svh">
      <Empty>
        <EmptyHeader>
          <EmptyTitle className="text-2xl font-semibold tracking-tight">Recoup</EmptyTitle>
          <EmptyDescription>Case agents that get your money back, and ask before they send anything.</EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Suspense>
            <ProblemNotice />
          </Suspense>
          {/* A plain link: signing in leaves the app. */}
          <a href={signInUrl(pathname)} className={buttonVariants({ size: "lg" })}>
            Sign in
          </a>
          <Link href={routes.privacy} className="text-sm text-muted-foreground underline-offset-4 hover:underline">
            What happens to your data
          </Link>
        </EmptyContent>
      </Empty>
    </main>
  );
}

function ProblemNotice() {
  const problem = useSearchParams().get(SIGN_IN_PROBLEM_PARAM);
  if (!problem) return null;
  return (
    <Alert>
      <AlertDescription>{SIGN_IN_PROBLEM_LABELS[problem as SignInProblem] ?? SIGN_IN_PROBLEM_LABELS.failed}</AlertDescription>
    </Alert>
  );
}
