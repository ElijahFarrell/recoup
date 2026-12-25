import type { Metadata } from "next";
import { Archivo, IBM_Plex_Mono } from "next/font/google";
import { LandingPage } from "@/components/landing/LandingPage";

const posterFont = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font-archivo" });
const receiptFont = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "600"], variable: "--font-plex-mono" });

export const metadata: Metadata = { title: "Recoup: get your money back" };

// What people see at / before they sign in (next.config.ts sends them here).
export default function WelcomePage() {
  return (
    <div className={`${posterFont.variable} ${receiptFont.variable}`}>
      <LandingPage />
    </div>
  );
}
