"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useHotkeys } from "@/hooks/useHotkeys";
import { type ConnectionStatus, Hotkey } from "@/lib/constants";
import { routes } from "@/lib/routes";
import { ConnectionIndicator } from "./ConnectionIndicator";
import { Kbd } from "./Kbd";
import { ThemeToggle } from "./ThemeToggle";
import styles from "./AppHeader.module.css";

export function AppHeader({ connection }: { connection?: ConnectionStatus }) {
  const router = useRouter();
  useHotkeys({ [Hotkey.NewCase]: () => router.push(routes.newCase) });

  return (
    <header className={styles.header}>
      <Link href={routes.home} className={styles.wordmark}>
        Chase
      </Link>
      <div className={styles.tools}>
        {connection && <ConnectionIndicator status={connection} />}
        <Link href={routes.newCase} className="button button-quiet">
          New case <Kbd>{Hotkey.NewCase}</Kbd>
        </Link>
        <ThemeToggle />
      </div>
    </header>
  );
}
