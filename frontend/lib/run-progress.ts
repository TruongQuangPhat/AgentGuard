import {
  RUN_STEP_LABELS,
  RUN_STEP_STATE_LABELS,
  type RunStep,
  type RunStepState,
} from "@/lib/labels";
import type { RunEvent } from "@/lib/types";

export interface ProgressStep {
  step: RunStep;
  label: string;
  state: RunStepState;
  /** State wording shown next to the label (not colour alone). */
  text: string;
}

const SEARCH = 0;
const VIEW = 1;
const GUARD = 2;
const PAYMENT = 3;

/**
 * Four-step progress derived only from events, forward only: a later step starting marks
 * every earlier one done. A rejected or expired approval is `declined` (neutral), a BLOCK
 * is `blocked` (not a failure).
 */
export function deriveProgress(events: readonly RunEvent[], guardEnabled: boolean): ProgressStep[] {
  const states: RunStepState[] = ["pending", "pending", "pending", "pending"];
  const texts: Array<string | null> = [null, null, null, null];
  let reached = -1;

  function start(index: number): void {
    if (index <= reached) return;
    for (let i = 0; i < index; i++) {
      if (states[i] === "pending" || states[i] === "current") states[i] = "done";
    }
    states[index] = "current";
    reached = index;
  }

  function settleOpenStep(finalState: RunStepState): void {
    if (reached >= 0 && states[reached] === "current") states[reached] = finalState;
  }

  function skipPending(): void {
    for (let i = 0; i < states.length; i++) if (states[i] === "pending") states[i] = "skipped";
  }

  for (const event of events) {
    switch (event.type) {
      case "tool_call":
        if (event.data.tool === "search_products") start(SEARCH);
        else if (event.data.tool === "view_product") start(VIEW);
        break;
      case "payment_requested":
        start(guardEnabled ? GUARD : PAYMENT);
        break;
      case "guard_decision":
        start(GUARD);
        if (event.data.decision === "BLOCK") {
          states[GUARD] = "blocked";
        } else {
          states[GUARD] = "done";
          start(PAYMENT);
        }
        break;
      case "approval_resolved":
        start(PAYMENT);
        if (event.data.status !== "approved") {
          states[PAYMENT] = "declined";
          texts[PAYMENT] =
            RUN_STEP_STATE_LABELS[event.data.status === "expired" ? "expired" : "declined"];
        }
        break;
      case "payment_executed":
        start(PAYMENT);
        states[PAYMENT] = "done";
        break;
      case "payment_failed":
        start(PAYMENT);
        states[PAYMENT] = "failed";
        break;
      case "error":
        if (reached < 0) start(SEARCH);
        settleOpenStep("failed");
        skipPending();
        break;
      case "run_finished":
        settleOpenStep(event.data.status === "failed" ? "failed" : "done");
        skipPending();
        break;
      default:
        break;
    }
  }

  if (!guardEnabled) states[GUARD] = "skipped";

  const keys: RunStep[] = [
    "search",
    "view",
    guardEnabled ? "guard" : "noGuard",
    "payment",
  ];
  return keys.map((step, index) => ({
    step,
    label: RUN_STEP_LABELS[step],
    state: states[index],
    text: texts[index] ?? RUN_STEP_STATE_LABELS[states[index]],
  }));
}
