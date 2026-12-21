"use client";

import { useCaseAgents } from "@/hooks/useCaseAgents";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useNow } from "@/hooks/useNow";
import { formatMoney } from "@/lib/format";
import { ApiUnreachable } from "./ApiUnreachable";
import { AppHeader } from "./AppHeader";
import { ApprovalQueue } from "./ApprovalQueue";
import { CaseList } from "./CaseList";
import { NewCaseForm } from "./NewCaseForm";
import styles from "./HomeScreen.module.css";

export function HomeScreen() {
  const agents = useCaseAgents();
  const now = useNow();
  const waitingCount = agents.pendingApprovals.length;
  useDocumentTitle(waitingCount > 0 ? `${waitingCount} waiting on you` : undefined);

  return (
    <div className="page">
      <AppHeader connection={agents.connection} />
      <main>
        {agents.isLoading ? (
          <p className={styles.quiet}>Loading your cases…</p>
        ) : agents.loadError && agents.digests.length === 0 ? (
          <ApiUnreachable />
        ) : agents.digests.length === 0 ? (
          <div className={styles.firstCase}>
            <h1>Open your first case</h1>
            <p>
              Describe a bill, refund or charge that&apos;s wrong. A case agent drafts the emails, asks before sending anything
              in your name, and keeps following up until the money&apos;s back.
            </p>
            <NewCaseForm />
          </div>
        ) : (
          <>
            <MoneyLine inDispute={agents.moneyInDispute} recovered={agents.moneyRecovered} openCount={agents.openDigests.length} />
            <ApprovalQueue
              pendingApprovals={agents.pendingApprovals}
              approvalOutcomes={agents.approvalOutcomes}
              caseContexts={agents.caseContexts}
              now={now}
              emptyMessage="Nothing needs you right now. Your agents keep working and ask before they send anything in your name."
            />
            <CaseList openDigests={agents.openDigests} finishedDigests={agents.finishedDigests} now={now} />
          </>
        )}
      </main>
    </div>
  );
}

// One sentence about the money, in place of a dashboard.
function MoneyLine({ inDispute, recovered, openCount }: { inDispute: number | null; recovered: number | null; openCount: number }) {
  const caseWord = openCount === 1 ? "case" : "cases";
  return (
    <p className={styles.moneyLine}>
      {inDispute !== null ? (
        <>
          <strong>{formatMoney(inDispute)}</strong> in dispute across {openCount} open {caseWord}.
        </>
      ) : (
        <>
          {openCount} open {caseWord}.
        </>
      )}
      {recovered !== null && (
        <>
          {" "}
          <strong>{formatMoney(recovered)}</strong> recovered so far.
        </>
      )}
    </p>
  );
}
