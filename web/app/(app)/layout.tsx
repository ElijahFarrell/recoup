import { AppSidebar } from "@/components/AppSidebar";
import { SignInGate } from "@/components/SignInGate";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { Providers } from "../providers";

export default function AppLayout({ children, modal }: { children: React.ReactNode; modal: React.ReactNode }) {
  return (
    <Providers>
      <SignInGate>
        <SidebarProvider>
          <AppSidebar />
          <SidebarInset className="h-svh min-w-0">{children}</SidebarInset>
          {modal}
        </SidebarProvider>
      </SignInGate>
    </Providers>
  );
}
