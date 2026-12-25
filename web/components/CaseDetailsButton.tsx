import { PanelRightIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

// The case's details where there's no room for them next to the chat.
export function CaseDetailsButton({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <Sheet>
      <SheetTrigger render={<Button variant="ghost" size="sm" className={className} />}>
        <PanelRightIcon />
        <span className="max-sm:sr-only">Details</span>
      </SheetTrigger>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>Case details</SheetTitle>
        </SheetHeader>
        <div className="overflow-y-auto px-4 pb-6">{children}</div>
      </SheetContent>
    </Sheet>
  );
}
