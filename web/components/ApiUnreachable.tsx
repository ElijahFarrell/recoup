import { API_URL } from "@/lib/config";
import styles from "./ApiUnreachable.module.css";

export function ApiUnreachable() {
  return (
    <div className={styles.unreachable}>
      <h1>Can&apos;t reach Chase</h1>
      <p>
        Nothing answered at <code>{API_URL}</code>. Start the API with <code>uv run chase serve</code>; this page keeps
        trying and fills in as soon as it&apos;s up.
      </p>
    </div>
  );
}
