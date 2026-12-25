import { CaseScreen } from "@/components/CaseScreen";

export default async function CasePage({ params }: { params: Promise<{ caseId: string }> }) {
  const { caseId } = await params;
  // Keyed by case, so moving from one case to another starts with fresh page state.
  return <CaseScreen key={caseId} caseId={caseId} />;
}
