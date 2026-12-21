import type { Metadata } from "next";
import { NewCaseScreen } from "@/components/NewCaseScreen";

export const metadata: Metadata = { title: "New case – Chase" };

export default function NewCasePage() {
  return <NewCaseScreen />;
}
