import { ApiError, type Fact } from "./api";

export function isWaitingForYes(fact: Fact): boolean {
  return fact.confirmed_at === null;
}

export function isCurrent(fact: Fact): boolean {
  return fact.confirmed_at !== null && fact.ended_at === null;
}

export function memoryErrorMessage(error: Error): string {
  return (error instanceof ApiError && error.detail) || "That didn't save. Try again.";
}
