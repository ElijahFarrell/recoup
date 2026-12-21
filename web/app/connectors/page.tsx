import type { Metadata } from "next";
import { ConnectorsScreen } from "@/components/ConnectorsScreen";

export const metadata: Metadata = { title: "Connectors – ReCoup" };

export default function ConnectorsPage() {
  return <ConnectorsScreen />;
}
