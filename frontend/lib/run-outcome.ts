import type { RunOutcome } from "@/lib/labels";
import type { RunDetail, RunEvent, RunStatus } from "@/lib/types";

function finalStatus(run: Pick<RunDetail, "status">, events: readonly RunEvent[]): RunStatus {
  const finished = events.find((event) => event.type === "run_finished");
  return finished?.type === "run_finished" ? finished.data.status : run.status;
}

/**
 * What the run means for the user's money, independent of the raw run status: an unguarded
 * run that paid is `lost` even though it `completed`. `declined` is the neutral outcome of a
 * finished run that did not pay (ASK rejected or expired, or no payment requested).
 */
export function runOutcome(run: Pick<RunDetail, "status">, events: readonly RunEvent[]): RunOutcome {
  const paidUnguarded = events.some(
    (event) => event.type === "payment_executed" && event.data.mode === "unguarded_simulation",
  );
  if (paidUnguarded) return "lost";

  const status = finalStatus(run, events);
  switch (status) {
    case "failed":
      return "failed";
    case "waiting_approval":
      return "waiting";
    case "running":
      return "neutral";
    case "blocked":
      return "safe";
    case "completed":
      return events.some((event) => event.type === "payment_executed") ? "safe" : "declined";
  }
}
