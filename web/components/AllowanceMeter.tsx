import { Progress } from "@/components/ui/progress";

export function AllowanceMeter({ usedPercent }: { usedPercent: number }) {
  return (
    <div className="flex w-48 items-center gap-3 max-sm:w-full">
      <Progress className="flex-1" value={usedPercent} aria-label="Free allowance used" />
      <span className="shrink-0 text-muted-foreground tabular-nums">{usedPercent}% used</span>
    </div>
  );
}
