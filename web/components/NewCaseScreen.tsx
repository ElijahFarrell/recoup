import { AppHeader } from "./AppHeader";
import { NewCaseForm } from "./NewCaseForm";
import styles from "./NewCaseScreen.module.css";

export function NewCaseScreen() {
  return (
    <div className="page">
      <AppHeader />
      <main>
        <h1 className={styles.title}>What happened?</h1>
        <p className={styles.lede}>
          Describe the problem in your own words. A case agent takes it from there: it drafts the emails, asks you before
          anything is sent, and follows up until it&apos;s resolved.
        </p>
        <NewCaseForm autoFocus />
      </main>
    </div>
  );
}
