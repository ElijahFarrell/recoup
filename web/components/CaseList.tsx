import Link from "next/link";
import type { CaseDigest } from "@/lib/caseDigest";
import { AGENT_STATUS_LABELS } from "@/lib/constants";
import { formatMoney, formatTimeAgo } from "@/lib/format";
import { routes } from "@/lib/routes";
import { summarizeEntry } from "@/lib/timeline";
import { NextStep } from "./NextStep";
import { StatusMark } from "./StatusMark";
import styles from "./CaseList.module.css";

type CaseListProps = { openDigests: CaseDigest[]; finishedDigests: CaseDigest[]; now: number };

export function CaseList({ openDigests, finishedDigests, now }: CaseListProps) {
  return (
    <section aria-labelledby="cases-heading">
      <h2 id="cases-heading" className={styles.heading}>
        Cases
      </h2>
      {openDigests.length > 0 ? (
        <ul className={styles.list}>
          {openDigests.map((digest) => (
            <CaseRow key={digest.chaseCase.id} digest={digest} now={now} />
          ))}
        </ul>
      ) : (
        <p className={styles.empty}>No open cases. Won and closed ones are below.</p>
      )}

      {finishedDigests.length > 0 && (
        <details className={styles.finished}>
          <summary>
            Won and closed <span className="tabular">{finishedDigests.length}</span>
          </summary>
          <ul className={styles.list}>
            {finishedDigests.map((digest) => (
              <CaseRow key={digest.chaseCase.id} digest={digest} now={now} />
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function CaseRow({ digest, now }: { digest: CaseDigest; now: number }) {
  const latestEntry = digest.timeline.at(-1);
  return (
    <li>
      <Link href={routes.case(digest.chaseCase.id)} className={styles.row}>
        <span className={styles.title}>{digest.chaseCase.title}</span>
        {digest.amountAtStake !== null && <span className={styles.amount}>{formatMoney(digest.amountAtStake)}</span>}
        <span className={styles.meta}>
          <span className={styles.status}>
            <StatusMark status={digest.agentStatus} />
            {AGENT_STATUS_LABELS[digest.agentStatus]}
          </span>
          {latestEntry && (
            <>
              <span className={styles.latest}>{summarizeEntry(latestEntry)}</span>
              <time dateTime={latestEntry.at} className={styles.ago}>
                {formatTimeAgo(latestEntry.at, now)}
              </time>
            </>
          )}
        </span>
        <span className={styles.next}>
          <NextStep digest={digest} now={now} />
        </span>
      </Link>
    </li>
  );
}
