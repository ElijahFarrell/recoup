"use client";

import { useAccount } from "@/hooks/useAccount";
import { SignInScreen } from "./SignInScreen";

// Swaps the whole app for the sign-in screen, at the same address, so signing in returns you to
// the page you asked for. This is only for looks: the API is what refuses strangers.
export function SignInGate({ children }: { children: React.ReactNode }) {
  const { isSignedOut } = useAccount();
  return isSignedOut ? <SignInScreen /> : children;
}
