import type { Metadata } from "next";
import Link from "next/link";
import { PageMessage } from "@/components/PageMessage";
import { buttonVariants } from "@/components/ui/button";
import { routes } from "@/lib/routes";

export const metadata: Metadata = { title: "Page not found · Recoup" };

export default function NotFound() {
  return (
    <PageMessage title="There's nothing here" description="The link may be old or mistyped. Your cases are all on the home page.">
      <Link href={routes.home} className={buttonVariants()}>
        Go to the home page
      </Link>
    </PageMessage>
  );
}
