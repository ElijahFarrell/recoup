import { NewCaseIntro } from "./NewCaseIntro";
import { PageHeader } from "./PageHeader";

export function NewCaseScreen() {
  return (
    <>
      <PageHeader title="New case" />
      <NewCaseIntro title="What happened?" />
    </>
  );
}
