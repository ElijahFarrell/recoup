import { useEffect } from "react";
import type { PendingStep } from "@/lib/caseDigest";
import { type ConnectorName, DECLINED_TO_CONNECT, StepOutcome } from "@/lib/constants";
import { useFinishStep } from "./useCaseMutations";
import { useConnect, useConnectors } from "./useConnectors";

// A step that asks for an account. It answers itself as soon as the account is connected, whether
// that happened from this card or on the connectors page.
export function useConnectStep({ caseId, stepId }: PendingStep, connector: ConnectorName) {
  const { connectors } = useConnectors();
  const openSignIn = useConnect();
  const { mutate: finish, isIdle, isPending, isError } = useFinishStep();
  const isConnected = connectors.some(({ name, connected }) => name === connector && connected);

  useEffect(() => {
    if (isConnected && isIdle) finish({ caseId, stepId, outcome: StepOutcome.Done });
  }, [isConnected, isIdle, finish, caseId, stepId]);

  return {
    connect: () => openSignIn.mutate({ name: connector, caseId }),
    decline: () => finish({ caseId, stepId, outcome: StepOutcome.Stuck, note: DECLINED_TO_CONNECT }),
    isConnected,
    isOpening: openSignIn.isPending || openSignIn.isSuccess,
    isSaving: isPending,
    isError: openSignIn.isError || isError,
  };
}
