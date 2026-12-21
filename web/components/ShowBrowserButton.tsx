import { GlobeIcon } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";

// The browser shows next to its case. From the home page this goes there; on the case page it
// brings back a hidden panel, and isn't needed while the panel is open.
export function ShowBrowserButton({ caseId, isOnHome, onShow }: { caseId: string; isOnHome: boolean; onShow?: () => void }) {
  if (!isOnHome && !onShow) return null;
  const label = (
    <>
      <GlobeIcon />
      See the page
    </>
  );
  return isOnHome ? (
    <Button variant="outline" size="sm" className="w-fit" nativeButton={false} render={<Link href={routes.case(caseId)} />}>
      {label}
    </Button>
  ) : (
    <Button variant="outline" size="sm" className="w-fit" onClick={onShow}>
      {label}
    </Button>
  );
}
