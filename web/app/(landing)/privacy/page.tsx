import type { Metadata } from "next";
import { PrivacyPage } from "@/components/landing/PrivacyPage";

export const metadata: Metadata = { title: "Your privacy · Recoup", description: "What Recoup keeps, who else handles it, and how to have it deleted." };

export default function Page() {
  return <PrivacyPage />;
}
