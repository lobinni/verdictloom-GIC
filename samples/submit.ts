// The only submission layer the UI needs for Verdict Loom.
// Rule: the browser holds no business logic. It builds calldata for the
// Intelligent Contract, quotes the fee, sends the transaction and reads state back.
import { createAccount, createClient, isSuccessful } from "genlayer-js";
import { studionet } from "genlayer-js/chains";
import type { GenLayerClient } from "genlayer-js/types";

export const CONTRACT_ADDRESS = "0xb522EaADb05f973ff77B87f0bB8dF1d687b0137C" as const;

const account = createAccount();

/** Read client: no wallet required, `readContract` is free. */
export const readClient: GenLayerClient<any> = createClient({ chain: studionet });

/** Write client: signs through an EIP-1193 provider on the same chain object. */
export const writeClient: GenLayerClient<any> = createClient({
  chain: studionet,
  account: account.address,
  provider: (globalThis as any).ethereum,
});

export type MethodName =
  | "open_case"
  | "assess"
  | "activate"
  | "verdict"
  | "get_case"
  | "get_attempt";

export interface Submission {
  address: string;
  functionName: MethodName;
  args: unknown[];
}

/** Step 1 — build the payload. No signature, nothing sent. */
export function buildCall(functionName: MethodName, args: unknown[]): Submission {
  return { address: CONTRACT_ADDRESS, functionName, args };
}

/** Step 2 — quote the fee against that exact payload. */
export async function quote(client: GenLayerClient<any>, call: Submission) {
  return client.estimateTransactionFeesForWrite({
    address: call.address,
    functionName: call.functionName,
    args: call.args as never,
  });
}

/**
 * Step 3 — send exactly one Intelligent Contract call.
 * Failures before a txId (wallet rejection, balance, invalid input) are separated
 * from failures after a txId: the latter must never be blindly resubmitted.
 */
export async function submit(call: Submission): Promise<{ txId: string }> {
  try {
    const estimate = await quote(writeClient, call);
    const txId = await writeClient.writeContract({
      address: call.address,
      functionName: call.functionName,
      args: call.args as never,
      fees: { distribution: estimate.distribution, feeValue: estimate.feeValue },
    });
    return { txId };
  } catch (error) {
    // No txId was returned: safe to re-quote and retry after fixing the input.
    throw error;
  }
}

/** Step 4 — wait for the decision, then verify the execution result. */
export async function settle(txId: string) {
  const decided = await readClient.waitForDecision({ hash: txId });
  const finalized = await readClient.waitForFinalization({ hash: txId });
  if (!isSuccessful(finalized)) {
    // ACCEPTED / FINALIZED never proves the contract returned successfully.
    throw new Error(`Write failed: ${finalized.statusName} / ${finalized.txExecutionResultName}`);
  }
  return { decided, finalized };
}

/** Step 5 — read the certificate. Read-only, no fee, no model call. */
export async function readCase(caseId: number) {
  return readClient.readContract({
    address: CONTRACT_ADDRESS,
    functionName: "get_case",
    args: [caseId],
  });
}

export async function readVerdict(caseId: number, certificateHash: string, optionKey: string) {
  return readClient.readContract({
    address: CONTRACT_ADDRESS,
    functionName: "verdict",
    args: [caseId, certificateHash, optionKey],
  });
}
