import type { Metadata } from "next";
import { ReportScreen } from "@/components/ReportScreen";

export const metadata: Metadata = { title: "Feedback – Recoup" };

export default async function ReportPage({ params }: { params: Promise<{ reportId: string }> }) {
  const { reportId } = await params;
  return <ReportScreen reportId={reportId} />;
}
