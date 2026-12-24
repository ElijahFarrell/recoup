import type { Metadata } from "next";
import { Geist } from "next/font/google";
import { AppSidebar } from "@/components/AppSidebar";
import { SignInGate } from "@/components/SignInGate";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { THEME_INIT_SCRIPT } from "@/lib/theme";
import { Providers } from "./providers";
import "./globals.css";

const interfaceFont = Geist({ subsets: ["latin"], variable: "--font-geist" });

export const metadata: Metadata = {
  title: "ReCoup",
  description: "Case agents that get your money back from billing errors, refunds and forgotten subscriptions, and ask before they send anything.",
};

export default function RootLayout({ children, modal }: { children: React.ReactNode; modal: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the theme script sets the dark class before React hydrates.
    <html lang="en" className={interfaceFont.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="antialiased">
        <Providers>
          <SignInGate>
            <SidebarProvider>
              <AppSidebar />
              <SidebarInset className="h-svh min-w-0">{children}</SidebarInset>
              {modal}
            </SidebarProvider>
          </SignInGate>
        </Providers>
      </body>
    </html>
  );
}
