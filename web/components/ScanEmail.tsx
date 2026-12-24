import { ScanSearchIcon } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Item, ItemActions, ItemContent, ItemDescription, ItemMedia, ItemTitle } from "@/components/ui/item";
import { Spinner } from "@/components/ui/spinner";
import { useScanEmail } from "@/hooks/useFindings";
import { routes } from "@/lib/routes";

export function ScanEmail() {
  const scan = useScanEmail();
  const found = scan.data?.new_findings;
  return (
    <Item variant="muted">
      <ItemMedia variant="icon">
        <ScanSearchIcon />
      </ItemMedia>
      <ItemContent>
        <ItemTitle>Look for money to get back</ItemTitle>
        <ItemDescription>
          Checks the last 30 days of Gmail for renewals, double charges and missing refunds. It asks before opening a case.
        </ItemDescription>
        <p role="status" className="text-sm empty:hidden">
          {scan.isError && "The scan failed. Try again."}
          {found === 0 && "Nothing new."}
          {found !== undefined && found > 0 && (
            <Link href={routes.home} className="underline underline-offset-4">
              Found {found}. See {found === 1 ? "it" : "them"} on the home page.
            </Link>
          )}
        </p>
      </ItemContent>
      <ItemActions>
        <Button variant="outline" size="sm" disabled={scan.isPending} onClick={() => scan.mutate()}>
          {scan.isPending && <Spinner />}
          {scan.isPending ? "Looking…" : "Scan now"}
        </Button>
      </ItemActions>
    </Item>
  );
}
