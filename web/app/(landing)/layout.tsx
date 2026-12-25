import { Archivo, IBM_Plex_Mono } from "next/font/google";

const posterFont = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font-archivo" });
const receiptFont = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "600"], variable: "--font-plex-mono" });

export default function LandingLayout({ children }: { children: React.ReactNode }) {
  return <div className={`${posterFont.variable} ${receiptFont.variable}`}>{children}</div>;
}
