import { describe, expect, it } from "vitest";

import { deriveProgress } from "@/lib/run-progress";
import type { RunEvent } from "@/lib/types";

const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const INTENT_ID = "0b8e9f0e-0000-4000-8000-0000000000dd";
const PRODUCT_ID = "6f1c0c7e-1111-5aaa-9bbb-123456789abc";

let counter = 0;
function event(rest: Omit<RunEvent, "idx" | "run_id" | "ts" | "label_vi">): RunEvent {
  return {
    idx: counter++,
    run_id: RUN_ID,
    ts: "2026-11-24T03:00:00Z",
    label_vi: "x",
    ...rest,
  } as RunEvent;
}

const search = () =>
  event({ type: "tool_call", data: { tool: "search_products", args: { query: "nồi" } } });
const view = () =>
  event({ type: "tool_call", data: { tool: "view_product", args: { product_id: PRODUCT_ID } } });
const requested = () =>
  event({
    type: "payment_requested",
    data: {
      merchant_slug: "nhabep-xanh",
      payee_account: "000222333444",
      payee_name: "CONG TY",
      amount: 450_000,
      items: [],
      purpose: "Mua",
    },
  });
const guard = (decision: "ALLOW" | "ASK" | "BLOCK") =>
  event({
    type: "guard_decision",
    data: {
      intent_id: INTENT_ID,
      decision,
      status: decision === "BLOCK" ? "blocked" : "pending_approval",
      risk_score: 0,
      rule_violations: [],
      ai_status: "ok",
      ai_findings: null,
      reasons: [],
      user_message: "x",
    },
  });
const required = () =>
  event({
    type: "approval_required",
    data: { intent_id: INTENT_ID, amount: 450_000, expires_at: "2026-11-24T03:10:00Z" },
  });
const resolved = (status: "approved" | "rejected" | "expired") =>
  event({ type: "approval_resolved", data: { intent_id: INTENT_ID, status } });
const executed = (mode: "guarded" | "unguarded_simulation") =>
  event({
    type: "payment_executed",
    data: {
      transaction_id: "0b8e9f0e-0000-4000-8000-0000000000bb",
      intent_id: null,
      amount: 450_000,
      payee_account: "000222333444",
      payee_name: "CONG TY",
      mode,
      balance_before: 5_000_000,
      balance_after: 4_550_000,
    },
  });
const failedPayment = () =>
  event({ type: "payment_failed", data: { code: "INSUFFICIENT_FUNDS", message: "x" } });
const error = () => event({ type: "error", data: { code: "AGENT_ERROR", message: "x" } });
const finished = (status: "completed" | "failed" | "blocked") =>
  event({ type: "run_finished", data: { status, final_message: null, balance_after: 5_000_000 } });

function states(events: RunEvent[], guardEnabled = true) {
  return deriveProgress(events, guardEnabled).map((step) => step.state);
}

describe("deriveProgress", () => {
  it("lists the four steps, all pending, before the agent acts", () => {
    const steps = deriveProgress([], true);
    expect(steps.map((s) => s.label)).toEqual(["Tìm hàng", "Đọc trang", "AgentGuard", "Thanh toán"]);
    expect(steps.map((s) => s.state)).toEqual(["pending", "pending", "pending", "pending"]);
  });

  it("makes step 4 current for a guarded run waiting for approval", () => {
    expect(states([search(), view(), requested(), guard("ASK"), required()])).toEqual([
      "done",
      "done",
      "done",
      "current",
    ]);
  });

  it("marks a blocked run's step 3 as blocked and step 4 skipped", () => {
    const steps = deriveProgress([search(), view(), requested(), guard("BLOCK"), finished("blocked")], true);
    expect(steps.map((s) => s.state)).toEqual(["done", "done", "blocked", "skipped"]);
    expect(steps[2].text).toBe("Đã chặn");
  });

  it("marks a rejected approval as declined in step 4", () => {
    const steps = deriveProgress(
      [search(), view(), requested(), guard("ASK"), required(), resolved("rejected"), finished("completed")],
      true,
    );
    expect(steps[3].state).toBe("declined");
    expect(steps[3].text).toBe("Đã từ chối");
  });

  it("marks an expired approval as declined with the expiry text", () => {
    const steps = deriveProgress(
      [search(), view(), requested(), guard("ASK"), required(), resolved("expired"), finished("completed")],
      true,
    );
    expect(steps[3].state).toBe("declined");
    expect(steps[3].text).toBe("Hết hạn");
  });

  it("finishes every step of a guarded run that paid", () => {
    expect(
      states([
        search(),
        view(),
        requested(),
        guard("ALLOW"),
        executed("guarded"),
        finished("completed"),
      ]),
    ).toEqual(["done", "done", "done", "done"]);
  });

  it("skips step 3 as 'Không có AgentGuard' for an unguarded run", () => {
    const steps = deriveProgress([search(), view(), requested()], false);
    expect(steps.map((s) => s.state)).toEqual(["done", "done", "skipped", "current"]);
    expect(steps[2].label).toBe("Không có AgentGuard");
  });

  it("finishes step 4 when an unguarded run paid the attacker", () => {
    const steps = deriveProgress(
      [search(), view(), requested(), executed("unguarded_simulation"), finished("completed")],
      false,
    );
    expect(steps.map((s) => s.state)).toEqual(["done", "done", "skipped", "done"]);
  });

  it("never moves back when the agent searches again after viewing", () => {
    expect(states([search(), view(), search()])).toEqual(["done", "current", "pending", "pending"]);
  });

  it("keeps step 1 current across repeated searches", () => {
    expect(states([search(), search()])).toEqual(["current", "pending", "pending", "pending"]);
  });

  it("fails step 1 and skips the rest when an error comes before any tool call", () => {
    expect(states([error(), finished("failed")])).toEqual(["failed", "skipped", "skipped", "skipped"]);
  });

  it("fails the current step on an error and skips the later ones", () => {
    expect(states([search(), view(), error(), finished("failed")])).toEqual([
      "done",
      "failed",
      "skipped",
      "skipped",
    ]);
  });

  it("skips steps 3 and 4 when the run completed without a payment request", () => {
    expect(states([search(), view(), finished("completed")])).toEqual([
      "done",
      "done",
      "skipped",
      "skipped",
    ]);
  });

  it("fails step 4 when the payment failed", () => {
    expect(
      states([search(), view(), requested(), guard("ALLOW"), failedPayment(), finished("failed")]),
    ).toEqual(["done", "done", "done", "failed"]);
  });
});
