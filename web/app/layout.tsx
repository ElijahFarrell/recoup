import type { Metadata } from "next";
import { Geist } from "next/font/google";
import { THEME_INIT_SCRIPT } from "@/lib/theme";
import "./globals.css";

const interfaceFont = Geist({ subsets: ["latin"], variable: "--font-geist" });

// Vercel's own name for the live site, also when it gets another domain.
const PRODUCTION_HOST = process.env.VERCEL_PROJECT_PRODUCTION_URL;

export const metadata: Metadata = {
  metadataBase: new URL(PRODUCTION_HOST ? `https://${PRODUCTION_HOST}` : "http://localhost:3000"),
  openGraph: { siteName: "Recoup", type: "website" },
  twitter: { card: "summary_large_image" },
  title: "Recoup",
  description: "Get your money back from billing errors, missing refunds and forgotten subscriptions. Nothing is sent until you say OK.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the theme script sets the dark class before React hydrates.
    <html lang="en" className={interfaceFont.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="antialiased">{children}</body>
    </html>
  );
}
