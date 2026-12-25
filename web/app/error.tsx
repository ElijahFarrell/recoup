"use client";

import { useEffect } from "react";
import { PageMessage } from "@/components/PageMessage";
import { Button, buttonVariants } from "@/components/ui/button";
import { routes } from "@/lib/routes";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => console.error(error), [error]);
  return (
    <PageMessage title="This page stopped working" description="Your cases are safe, and Recoup keeps working on them. Trying again usually helps.">
      <Button onClick={retry}>Try again</Button>
      {/* A full load, in case what broke is still in memory. */}
      <a href={routes.home} className={buttonVariants({ variant: "outline" })}>
        Go to the home page
      </a>
    </PageMessage>
  );
}
