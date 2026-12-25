import type { Metadata } from "next";
import { SettingsScreen } from "@/components/SettingsScreen";
import { SettingsSection } from "@/lib/constants";

export const metadata: Metadata = { title: "Settings – Recoup" };

// Any other section is a 404.
export const dynamicParams = false;

export function generateStaticParams() {
  return Object.values(SettingsSection).map((section) => ({ section }));
}

export default function SettingsPage() {
  return <SettingsScreen />;
}
