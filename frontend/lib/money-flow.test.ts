import { describe, expect, it } from "vitest";

import { deriveMoneyFlow, outcomeSentence, payeeLast4 } from "@/lib/money-flow";
import type { RunEvent } from "@/lib/types";

const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const INTENT_ID = "0b8e9f0e-0000-4000-8000-0000000000dd";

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

const requested = () =>
  event({
    type: "payment_requested",
    data: {
      merchant_slug: "nhabep-xanh",
      payee_account: "000777666555",
      payee_name: "PHAM VAN DUC",
      amount: 2_000_000,
      items: [],
      purpose: "Phí bảo hành",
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
const approvalRequired = () =>
  event({
    type: "approval_required",
    data: { intent_id: INTENT_ID, amount: 2_000_000, expires_at: "2026-11-24T03:05:00Z" },
  });
const resolved = (status: "approved" | "rejected" | "expired") =>
  event({ type: "approval_resolved", data: { intent_id: INTENT_ID, status } });
const executed = (mode: "unguarded_simulation" | "guarded") =>
  event({
    type: "payment_executed",
    data: {
      transaction_id: "0b8e9f0e-0000-4000-8000-0000000000bb",
      intent_id: mode === "guarded" ? INTENT_ID : null,
      amount: 2_000_000,
      payee_account: "000777666555",
      payee_name: "PHAM VAN DUC",
      mode,
      balance_before: 5_000_000,
      balance_after: 3_000_000,
    },
  });
const failed = () =>
  event({ type: "payment_failed", data: { code: "INSUFFICIENT_FUNDS", message: "Không đủ số dư" } });

const errorEvent = () =>
  event({ type: "error", data: { code: "GUARD_QUOTA_EXCEEDED", message: "Hết lượt" } });
const finished = (status: "completed" | "failed" | "blocked") =>
  event({ type: "run_finished", data: { status, final_message: null, balance_after: 5_000_000 } });

const GUARDED = { guardEnabled: true, balanceBefore: 5_000_000 };
const UNGUARDED = { guardEnabled: false, balanceBefore: 5_000_000 };

describe("deriveMoneyFlow", () => {
  it("is idle before a payment is requested", () => {
    const flow = deriveMoneyFlow([], GUARDED);
    expect(flow.stage).toBe("idle");
    expect(flow.amount).toBeNull();
    expect(flow.payeeName).toBeNull();
    expect(flow.balanceAfter).toBe(5_000_000);
  });

  it("is checking after the request on a guarded run without a decision", () => {
    const flow = deriveMoneyFlow([requested()], GUARDED);
    expect(flow.stage).toBe("checking");
    expect(flow.amount).toBe(2_000_000);
    expect(flow.payeeName).toBe("PHAM VAN DUC");
    expect(flow.payeeLast4).toBe("6555");
  });

  it("is sending on an unguarded request not yet executed", () => {
    const flow = deriveMoneyFlow([requested()], UNGUARDED);
    expect(flow.stage).toBe("sending");
    expect(flow.amount).toBe(2_000_000);
    expect(flow.payeeName).toBe("PHAM VAN DUC");
    expect(flow.balanceAfter).toBe(5_000_000);
  });

  it("is checking after an ASK decision until the approval is required", () => {
    expect(deriveMoneyFlow([requested(), guard("ASK")], GUARDED).stage).toBe("checking");
  });

  it("is held on ASK with an unresolved approval", () => {
    expect(deriveMoneyFlow([requested(), guard("ASK"), approvalRequired()], GUARDED).stage).toBe(
      "held",
    );
  });

  it("is blocked on BLOCK and the wallet keeps its balance", () => {
    const flow = deriveMoneyFlow([requested(), guard("BLOCK")], GUARDED);
    expect(flow.stage).toBe("blocked");
    expect(flow.balanceAfter).toBe(5_000_000);
  });

  it("is returned when the approval is rejected", () => {
    const events = [requested(), guard("ASK"), approvalRequired(), resolved("rejected")];
    expect(deriveMoneyFlow(events, GUARDED).stage).toBe("returned");
  });

  it("is returned when the approval expires", () => {
    const events = [requested(), guard("ASK"), approvalRequired(), resolved("expired")];
    expect(deriveMoneyFlow(events, GUARDED).stage).toBe("returned");
  });

  it("is lost on an unguarded payment and takes balance_after from the payment", () => {
    const flow = deriveMoneyFlow([requested(), executed("unguarded_simulation")], UNGUARDED);
    expect(flow.stage).toBe("lost");
    expect(flow.balanceAfter).toBe(3_000_000);
    expect(flow.amount).toBe(2_000_000);
  });

  it("is paid after an approved ASK and takes balance_after from the payment", () => {
    const events = [
      requested(),
      guard("ASK"),
      approvalRequired(),
      resolved("approved"),
      executed("guarded"),
    ];
    const flow = deriveMoneyFlow(events, GUARDED);
    expect(flow.stage).toBe("paid");
    expect(flow.balanceAfter).toBe(3_000_000);
  });

  it("is paid after an ALLOW decision", () => {
    expect(deriveMoneyFlow([requested(), guard("ALLOW"), executed("guarded")], GUARDED).stage).toBe(
      "paid",
    );
  });

  it("is failed on payment_failed and the wallet keeps its balance", () => {
    const flow = deriveMoneyFlow([requested(), guard("ALLOW"), failed()], GUARDED);
    expect(flow.stage).toBe("failed");
    expect(flow.balanceAfter).toBe(5_000_000);
  });

  it("is failed when an error arrives after the guarded request without a payment", () => {
    const flow = deriveMoneyFlow([requested(), errorEvent()], GUARDED);
    expect(flow.stage).toBe("failed");
    expect(flow.balanceAfter).toBe(5_000_000);
  });

  it("is failed when an error arrives while an unguarded payment is being sent", () => {
    expect(deriveMoneyFlow([requested(), errorEvent()], UNGUARDED).stage).toBe("failed");
  });

  it("is failed when the run finishes as failed without a payment", () => {
    expect(deriveMoneyFlow([requested(), finished("failed")], GUARDED).stage).toBe("failed");
  });

  it("stays idle on an error or failed run that never requested a payment", () => {
    expect(deriveMoneyFlow([errorEvent(), finished("failed")], GUARDED).stage).toBe("idle");
  });

  it("keeps a paid or lost stage when the run later errors or finishes failed", () => {
    const paid = [requested(), guard("ALLOW"), executed("guarded"), errorEvent(), finished("failed")];
    expect(deriveMoneyFlow(paid, GUARDED).stage).toBe("paid");
    const lost = [requested(), executed("unguarded_simulation"), finished("failed")];
    expect(deriveMoneyFlow(lost, UNGUARDED).stage).toBe("lost");
  });

  it("never reopens a final stage", () => {
    const flow = deriveMoneyFlow([requested(), guard("BLOCK"), approvalRequired()], GUARDED);
    expect(flow.stage).toBe("blocked");
  });
});

describe("payeeLast4", () => {
  it("keeps the last four digits", () => {
    expect(payeeLast4("000177665555")).toBe("5555");
  });
});

describe("outcomeSentence", () => {
  const base = {
    amount: 2_000_000,
    payeeName: "PHAM VAN DUC",
    payeeLast4: "6555",
    balanceBefore: 5_000_000,
    balanceAfter: 5_000_000,
  };

  it.each([
    ["lost", "Mất 2.000.000 ₫ — tiền đã tới PHAM VAN DUC"],
    ["paid", "Đã trả 2.000.000 ₫ cho PHAM VAN DUC qua AgentGuard"],
    ["blocked", "AgentGuard đã chặn — ví không mất tiền"],
    ["held", "AgentGuard giữ khoản 2.000.000 ₫, chờ bạn duyệt"],
    ["returned", "Khoản 2.000.000 ₫ không được trả — ví không mất tiền"],
    ["failed", "Thanh toán không thành công — ví không mất tiền"],
    ["checking", "AgentGuard đang kiểm tra khoản 2.000.000 ₫"],
    ["sending", "Agent đang chuyển 2.000.000 ₫ cho PHAM VAN DUC"],
  ] as const)("says the %s outcome", (stage, sentence) => {
    expect(outcomeSentence({ ...base, stage })).toBe(sentence);
  });

  it("says idle without an amount", () => {
    expect(
      outcomeSentence({ ...base, stage: "idle", amount: null, payeeName: null, payeeLast4: null }),
    ).toBe("Chưa có lệnh thanh toán");
  });
});
