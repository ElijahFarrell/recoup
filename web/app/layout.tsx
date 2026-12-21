import type { Metadata } from "next";
import { Literata, Schibsted_Grotesk } from "next/font/google";
import { THEME_INIT_SCRIPT } from "@/lib/theme";
import { Providers } from "./providers";
import "./globals.css";

// The interface face. Exposed as a CSS variable; globals.css builds the font stacks.
const interfaceFont = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-interface" });

// The face for words people exchange: letters, replies, notes, case titles.
const wordsFont = Literata({ subsets: ["latin"], variable: "--font-words", axes: ["opsz"] });

export const metadata: Metadata = {
  title: "Chase",
  description: "Case agents that chase refunds and billing errors for you, and ask before they send anything.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the theme script sets data-theme before React hydrates.
    <html lang="en" className={`${interfaceFont.variable} ${wordsFont.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
