import { cn } from "cn";
import type { ConnectorName } from "@/lib/constants";

// Logos are in public/logos, one per connector. They're drawn for a light background, so the tile
// stays white in the dark theme. The name is always next to it, so there's nothing to read out.
export function ConnectorLogo({ name, className }: { name: ConnectorName; className?: string }) {
  return (
    <span className={cn("flex size-10 items-center justify-center rounded-lg bg-white p-2 ring-1 ring-foreground/10", className)}>
      <img src={`/logos/${name}.svg`} alt="" className="size-full object-contain" />
    </span>
  );
}
