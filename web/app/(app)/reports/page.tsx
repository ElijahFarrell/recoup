import type { Metadata } from "next";
import { ReportList } from "@/components/ReportList";

export const metadata: Metadata = { title: "Feedback – Recoup" };

export default function ReportsPage() {
  return <ReportList />;
}
