"use client";

import { ExternalLinkIcon, RotateCwIcon, XIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { useLiveView } from "@/hooks/useAgentBrowser";
import { useIsTabAway } from "@/hooks/useIsTabAway";
import { useReconnect } from "@/hooks/useReconnect";
import { ApiError } from "@/lib/api";

type BrowserPanelProps = {
  caseId: string;
  // The step you're on the page for. If the browser closed in the meantime, it opens again there.
  stepId?: string;
  onHide: () => void;
};

// The agent's browser next to the chat, live. You can watch it work, and use the page yourself.
export function BrowserPanel(props: BrowserPanelProps) {
  // A browser someone is watching never goes to sleep, and awake it uses up credit.
  const isTabAway = useIsTabAway();
  return (
    <aside
      aria-label="The agent's browser"
      className="flex shrink-0 flex-col border-b bg-muted/30 lg:w-1/2 lg:border-b-0 lg:border-l xl:w-[55%]"
    >
      {!isTabAway && <LiveView {...props} />}
    </aside>
  );
}

function LiveView({ caseId, stepId, onHide }: BrowserPanelProps) {
  const { url, error, isLoading, reload } = useLiveView(caseId, stepId);
  const frame = useReconnect(reload);

  return (
    <>
      <div className="flex h-10 shrink-0 items-center gap-1 px-3 text-sm">
        <h2 className="mr-auto truncate font-medium">{stepId ? "Your turn on this page" : "Your agent's browser"}</h2>
        <Button variant="ghost" size="icon-sm" onClick={reload} aria-label="Reconnect" title="Reconnect">
          <RotateCwIcon />
        </Button>
        {url && (
          <Button
            variant="ghost"
            size="icon-sm"
            nativeButton={false}
            render={<a href={url} target="_blank" rel="noreferrer" />}
            aria-label="Open full size in a new tab"
            title="Open full size in a new tab"
          >
            <ExternalLinkIcon />
          </Button>
        )}
        <Button variant="ghost" size="icon-sm" onClick={onHide} aria-label="Hide the browser" title="Hide the browser">
          <XIcon />
        </Button>
      </div>
      <div className="flex aspect-[8/5] w-full items-center justify-center border-y bg-muted text-sm text-muted-foreground max-lg:max-h-[40svh]">
        {url && !isLoading ? (
          <iframe
            ref={frame}
            src={url}
            title="The agent's browser"
            allow="autoplay; clipboard-read; clipboard-write"
            className="size-full"
          />
        ) : isLoading ? (
          <p role="status" className="flex items-center gap-2">
            <Spinner /> Opening the page…
          </p>
        ) : (
          <p role="alert" className="max-w-sm px-4 text-center text-balance">
            {error instanceof ApiError && error.isNotFound ? "The page isn't open any more." : "Couldn't connect to the browser. Try reconnecting."}
          </p>
        )}
      </div>
    </>
  );
}
