"use client";

import Link from "next/link";
import { useCaseAgent } from "@/hooks/useCaseAgent";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useNow } from "@/hooks/useNow";
import type { CaseDigest } from "@/lib/caseDigest";
import { DEV_TOOLS_ENABLED } from "@/lib/config";
import { AGENT_STATUS_LABELS, AgentStatus } from "@/lib/constants";
import { formatMoney } from "@/lib/format";
import { routes } from "@/lib/routes";
import { ApiUnreachable } from "./ApiUnreachable";
import { AppHeader } from "./AppHeader";
import { ApprovalQueue } from "./ApprovalQueue";
import { Composer } from "./Composer";
import { NextStep } from "./NextStep";
import { SimulateEmailDialog } from "./SimulateEmailDialog";
import { StatusMark } from "./StatusMark";
import { Timeline } from "./Timeline";
import styles from "./CaseScreen.module.css";

export function CaseScreen({ caseId }: { caseId: string }) {
  const { digest, connection, isMissing, isUnreachable } = useCaseAgent(caseId);
  const now = useNow();
  useDocumentTitle(digest?.chaseCase.title);

  return (
    <div className="page">
      <AppHeader connection={connection} />
      <main>
        <Link href={routes.home} className={styles.back}>
          All cases
        </Link>
        {isMissing ? (
          <p className={styles.quiet}>There&apos;s no case with the id {caseId}. It may belong to someone else, or the link is wrong.</p>
        ) : isUnreachable ? (
          <ApiUnreachable />
        ) : !digest ? (
          <p className={styles.quiet}>Loading the case…</p>
        ) : (
          <>
            <CaseHeader digest={digest} now={now} />
            <ApprovalQueue pendingApprovals={digest.pendingApprovals} approvalOutcomes={digest.approvalOutcomes} now={now} />
            <Timeline entries={digest.timeline} now={now} />
            <Composer caseId={caseId} />
            {DEV_TOOLS_ENABLED && <SimulateEmailDialog caseId={caseId} lastEmailSent={digest.lastEmailSent} />}
          </>
        )}
      </main>
    </div>
  );
}

function CaseHeader({ digest, now }: { digest: CaseDigest; now: number }) {
  const isWon = digest.agentStatus === AgentStatus.Won;
  return (
    <header className={styles.header}>
      <h1 className={styles.title}>{digest.chaseCase.title}</h1>
      <p className={styles.standing}>
        <span className={styles.status}>
          <StatusMark status={digest.agentStatus} />
          {AGENT_STATUS_LABELS[digest.agentStatus]}
        </span>
        <span className={styles.next}>
          <NextStep digest={digest} now={now} showDaysUntil />
        </span>
        {digest.amountAtStake !== null && (
          <span className={styles.amount}>
            <strong>{formatMoney(digest.amountAtStake)}</strong> {isWon ? "recovered" : "at stake"}
          </span>
        )}
      </p>
      {digest.summary && <p className={styles.summary}>{digest.summary}</p>}
    </header>
  );
}
