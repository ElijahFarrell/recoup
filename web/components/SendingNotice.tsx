import Link from "next/link";
import { useConnectors } from "@/hooks/useConnectors";
import { SettingsSection } from "@/lib/constants";
import { routes } from "@/lib/routes";

// Approving only sends a real email from a connected Gmail, so say when it wouldn't.
export function SendingNotice() {
  const { isAvailable, hasGmail } = useConnectors();
  if (isAvailable === false) {
    return <p className="text-sm text-muted-foreground">Test mode: approving records this email but doesn&apos;t really send it.</p>;
  }
  if (hasGmail === false) {
    return (
      <p className="text-sm text-destructive">
        This can&apos;t be sent yet.{" "}
        <Link href={routes.settings(SettingsSection.Connectors)} className="underline underline-offset-4">
          Connect Gmail
        </Link>{" "}
        first.
      </p>
    );
  }
  return null;
}
