import type { Metadata } from "next";
import { LandingPage } from "@/components/landing/LandingPage";

export const metadata: Metadata = { title: "Recoup: get your money back" };

// What people see at / before they sign in (next.config.ts sends them here).
export default function WelcomePage() {
  return <LandingPage />;
}
