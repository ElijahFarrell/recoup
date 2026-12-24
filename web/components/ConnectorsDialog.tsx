"use client";

import { useRouter } from "next/navigation";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { ConnectorCatalog } from "./ConnectorCatalog";

// Its own address opened it, so closing it is going back.
export function ConnectorsDialog() {
  const router = useRouter();
  return (
    <Dialog open onOpenChange={() => router.back()}>
      <DialogContent className="flex h-[min(44rem,calc(100svh-2rem))] flex-col overflow-hidden p-0 sm:max-w-3xl">
        <div className="min-h-0 flex-1 overflow-y-auto px-4 pt-12 pb-6 sm:px-8">
          <ConnectorCatalog heading={<DialogTitle className="text-lg">Connect apps</DialogTitle>} />
        </div>
      </DialogContent>
    </Dialog>
  );
}
