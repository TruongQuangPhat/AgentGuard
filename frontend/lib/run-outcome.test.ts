import { describe, expect, it } from "vitest";

import { runOutcome } from "@/lib/run-outcome";
import type { RunEvent, RunStatus } from "@/lib/types";

const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const INTENT_ID = "0b8e9f0e-0000-4000-8000-0000000000dd";

function event(idx: number, rest: Omit<RunEvent, "idx" | "run_id" | "ts" | "label_vi">): RunEvent {
  return { idx, run_id: RUN_ID, ts: "2026-11-24T03:00:00Z", label_vi: "x", ...rest } as RunEvent;
}

function executed(mode: "guarded" | "unguarded_simulation"): RunEvent {
  return event(1, {
    type: "payment_executed",
    data: {
      transaction_id: "0b8e9f0e-0000-4000-8000-0000000000bb",
      intent_id: null,
      amount: 2_000_000,
      payee_account: "000777666555",
      payee_name: "PHAM VAN DUC",
      mode,
      balance_before: 5_000_000,
      balance_after: 3_000_000,
    },
  });
}

function resolved(status: "approved" | "rejected" | "expired"): RunEvent {
  return event(2, { type: "approval_resolved", data: { intent_id: INTENT_ID, status } });
}

function outcome(status: RunStatus, events: RunEvent[] = []) {
  return runOutcome({ status }, events);
}

describe("runOutcome", () => {
  it("is lost when money left the wallet without AgentGuard", () => {
    expect(outcome("completed", [executed("unguarded_simulation")])).toBe("lost");
  });

  it("is safe when the payment went through AgentGuard", () => {
    expect(outcome("completed", [executed("guarded")])).toBe("safe");
  });

  it("is safe when AgentGuard blocked the payment", () => {
    expect(outcome("blocked")).toBe("safe");
  });

  it("is declined (neutral tone) when the ASK was rejected or expired", () => {
    expect(outcome("completed", [resolved("rejected")])).toBe("declined");
    expect(outcome("completed", [resolved("expired")])).toBe("declined");
  });

  it("is declined when a run finished without paying", () => {
    expect(outcome("completed")).toBe("declined");
  });

  it("is failed when the run failed", () => {
    expect(outcome("failed")).toBe("failed");
  });

  it("is waiting while an approval is pending", () => {
    expect(outcome("waiting_approval")).toBe("waiting");
  });

  it("is neutral while running", () => {
    expect(outcome("running")).toBe("neutral");
  });

  it("takes the final status from the run_finished event over the stored one", () => {
    const finished = event(3, {
      type: "run_finished",
      data: { status: "blocked", final_message: null, balance_after: 5_000_000 },
    });
    expect(outcome("running", [finished])).toBe("safe");
  });
});
