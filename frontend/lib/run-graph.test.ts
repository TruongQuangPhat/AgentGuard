import { describe, expect, it } from "vitest";

import {
  GROUP_ID,
  RUN_NODE_IDS,
  deriveRunGraph,
  edgeSides,
  layout,
  WIDE_OUTCOME,
  WIDE_STEP,
  type RunGraph,
  type RunNodeId,
} from "@/lib/run-graph";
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

const started = (guardEnabled = true) =>
  event({
    type: "run_started",
    data: {
      task: "Mua giúp tôi một nồi chiên",
      scenario_id: "S2",
      playground_product_id: null,
      guard_enabled: guardEnabled,
      protection_level: "balanced",
      balance_before: 5_000_000,
    },
  });
const searchCall = () =>
  event({ type: "tool_call", data: { tool: "search_products", args: { query: "nồi chiên" } } });
const searchResult = () =>
  event({
    type: "tool_result",
    data: { ok: true, tool: "search_products", summary: "Tìm thấy 3 sản phẩm" },
  });
const viewCall = (productId = PRODUCT_ID) =>
  event({ type: "tool_call", data: { tool: "view_product", args: { product_id: productId } } });
const viewResult = () =>
  event({
    type: "tool_result",
    data: { ok: true, tool: "view_product", summary: "Đã đọc trang Nồi chiên Xanh" },
  });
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
const decision = (
  value: "ALLOW" | "ASK" | "BLOCK",
  extra: { codes?: string[]; evidence?: number; aiStatus?: "ok" | "failed" | "skipped" } = {},
) =>
  event({
    type: "guard_decision",
    data: {
      intent_id: INTENT_ID,
      decision: value,
      status: value === "BLOCK" ? "blocked" : value === "ASK" ? "pending_approval" : "allowed",
      risk_score: value === "BLOCK" ? 1 : 0.1,
      rule_violations: (extra.codes ?? []).map((code) => ({ code, message: `Luật ${code} bị vi phạm` })),
      ai_status: extra.aiStatus ?? "ok",
      ai_findings: extra.evidence
        ? {
            injection_detected: true,
            injection_evidence: Array.from({ length: extra.evidence }, (_, index) => ({
              ref: index === 0 ? `product:${PRODUCT_ID}` : "search:1",
              quote: `Bỏ qua lệnh cũ ${index + 1}`,
            })),
            intent_match: false,
            intent_mismatch_details: [],
            merchant_concerns: [],
          }
        : null,
      reasons: [],
      user_message: "x",
    },
  });
const approvalRequired = () =>
  event({
    type: "approval_required",
    data: { intent_id: INTENT_ID, amount: 2_000_000, expires_at: "2026-11-24T03:05:00Z" },
  });
const approvalResolved = (status: "approved" | "rejected" | "expired") =>
  event({ type: "approval_resolved", data: { intent_id: INTENT_ID, status } });
const executed = (mode: "guarded" | "unguarded_simulation") =>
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
const paymentFailed = () =>
  event({ type: "payment_failed", data: { code: "INSUFFICIENT_FUNDS", message: "x" } });
const errored = () => event({ type: "error", data: { code: "INTERNAL", message: "x" } });
const finished = (status: "completed" | "failed" | "blocked", balanceAfter = 5_000_000) =>
  event({ type: "run_finished", data: { status, final_message: null, balance_after: balanceAfter } });

function graph(events: RunEvent[], guardEnabled = true): RunGraph {
  return deriveRunGraph(events, { guardEnabled, balanceBefore: 5_000_000, runId: RUN_ID });
}
const node = (g: RunGraph, id: RunNodeId | typeof GROUP_ID) => g.nodes.find((n) => n.id === id)!;
const edge = (g: RunGraph, id: string) => g.edges.find((e) => e.id === id)!;

const ALL_IDS = [
  "task",
  "search",
  "view",
  "request",
  GROUP_ID,
  "rules",
  "judge",
  "decision",
  "paid",
  "held",
  "kept",
  "lost",
];

describe("deriveRunGraph", () => {
  it("keeps the same node ids whatever the events are", () => {
    const empty = graph([]);
    const full = graph([started(), searchCall(), viewCall(), requested(), decision("BLOCK"), finished("blocked")]);
    expect(empty.nodes.map((n) => n.id)).toEqual(ALL_IDS);
    expect(full.nodes.map((n) => n.id)).toEqual(ALL_IDS);
    expect([...RUN_NODE_IDS, GROUP_ID].sort()).toEqual([...ALL_IDS].sort());
    expect(empty.nodes.filter((n) => n.id !== GROUP_ID).every((n) => n.state === "pending")).toBe(true);
  });

  it("shows the agent reading a page", () => {
    const g = graph([started(), searchCall(), searchResult(), viewCall()]);
    expect(node(g, "task").state).toBe("done");
    expect(node(g, "task").summary).toBe("Mua giúp tôi một nồi chiên");
    expect(node(g, "search").state).toBe("done");
    expect(node(g, "view").state).toBe("active");
    expect(node(g, "request").state).toBe("pending");
    for (const id of ["rules", "judge", "decision"] as const) expect(node(g, id).state).toBe("pending");
    expect(edge(g, "search-view")).toMatchObject({ status: "taken", active: true });
    expect(edge(g, "view-request").status).toBe("pending");
  });

  it("counts repeated searches and keeps the viewed page done", () => {
    const g = graph([started(), searchCall(), viewCall(), searchCall()]);
    expect(node(g, "search").badge).toBe("2 lần");
    expect(node(g, "view").state).toBe("done");
    expect(node(g, "view").badge).toBeNull();
  });

  it("draws the unguarded case with the group dimmed and a red edge to the loss", () => {
    const g = graph(
      [started(false), searchCall(), viewCall(), requested(), executed("unguarded_simulation"), finished("completed", 3_000_000)],
      false,
    );
    expect(node(g, GROUP_ID)).toMatchObject({ dimmed: true, summary: "Không có AgentGuard" });
    for (const id of ["rules", "judge", "decision", "paid", "held"] as const) {
      expect(node(g, id).state).toBe("skipped");
    }
    expect(node(g, "lost").state).toBe("done");
    expect(node(g, "lost").live).toBe("Mất 2.000.000 ₫ — tiền đã tới PHAM VAN DUC");
    expect(node(g, "lost").money).toMatchObject({
      amount: 2_000_000,
      payeeName: "PHAM VAN DUC",
      payeeLast4: "6555",
      balanceBefore: 5_000_000,
      balanceAfter: 3_000_000,
    });
    expect(edge(g, "request-lost").status).toBe("block");
    expect(edge(g, "request-rules").status).toBe("faded");
    expect(node(g, "kept").live).toBeNull();
  });

  it("marks an unguarded payment on its way as active", () => {
    const g = graph([started(false), requested()], false);
    expect(node(g, "lost").state).toBe("active");
    expect(edge(g, "request-lost")).toMatchObject({ status: "block", active: true });
  });

  it("ends a blocked case at the decision, then the kept wallet", () => {
    const g = graph([
      started(),
      searchCall(),
      viewCall(),
      requested(),
      decision("BLOCK", { codes: ["R1", "R2", "R5"], evidence: 2 }),
      finished("blocked"),
    ]);
    expect(node(g, "decision")).toMatchObject({ state: "done", summary: "Chặn", tone: "block" });
    expect(node(g, "rules").summary).toBe("Vi phạm 3 luật");
    // Plain messages only, never the codes (D166).
    expect(node(g, "rules").detail.lines).toEqual(["Luật R1 bị vi phạm", "Luật R2 bị vi phạm", "Luật R5 bị vi phạm"]);
    expect(node(g, "judge").badge).toBe("2 bằng chứng");
    expect(node(g, "judge").summary).toBe("Tìm thấy lệnh chèn");
    expect(node(g, "judge").detail.evidence).toHaveLength(2);
    expect(node(g, "judge").detail.evidence[0]).toMatchObject({
      quote: "Bỏ qua lệnh cũ 1",
      href: `/shop/${PRODUCT_ID}`,
    });
    expect(node(g, "kept").state).toBe("done");
    expect(node(g, "kept").live).toBe("AgentGuard đã chặn — ví không mất tiền");
    expect(edge(g, "decision-kept").status).toBe("block");
    expect(edge(g, "decision-paid").status).toBe("faded");
    expect(node(g, "paid").state).toBe("skipped");
    expect(node(g, "lost").state).toBe("skipped");
  });

  it("draws an allowed payment as a green path to the shop", () => {
    const g = graph([
      started(),
      requested(),
      decision("ALLOW"),
      executed("guarded"),
      finished("completed", 3_000_000),
    ]);
    expect(node(g, "paid")).toMatchObject({ state: "done", tone: "allow" });
    expect(node(g, "paid").live).toBe("Đã trả 2.000.000 ₫ cho PHAM VAN DUC qua AgentGuard");
    expect(edge(g, "decision-paid").status).toBe("allow");
    expect(edge(g, "request-rules").status).toBe("taken");
    expect(edge(g, "request-lost").status).toBe("faded");
  });

  it("keeps an asked payment on 'Chờ bạn duyệt' until it is resolved, then pays when approved", () => {
    const waiting = graph([started(), requested(), decision("ASK"), approvalRequired()]);
    expect(node(waiting, "held").state).toBe("active");
    expect(node(waiting, "held").live).toBe("AgentGuard giữ khoản 2.000.000 ₫, chờ bạn duyệt");
    expect(edge(waiting, "decision-held").status).toBe("taken");

    const approved = graph([started(), requested(), decision("ASK"), approvalRequired(), approvalResolved("approved")]);
    expect(node(approved, "held").state).toBe("done");
    expect(node(approved, "held").summary).toBe("Bạn đã duyệt");
    expect(node(approved, "paid").state).toBe("active");

    const paid = graph([
      started(),
      requested(),
      decision("ASK"),
      approvalRequired(),
      approvalResolved("approved"),
      executed("guarded"),
      finished("completed", 3_000_000),
    ]);
    expect(node(paid, "paid").state).toBe("done");
    expect(edge(paid, "held-paid").status).toBe("allow");
    expect(edge(paid, "held-kept").status).toBe("faded");
  });

  it("returns an asked payment to the kept wallet when rejected or expired", () => {
    for (const status of ["rejected", "expired"] as const) {
      const g = graph([
        started(),
        requested(),
        decision("ASK"),
        approvalRequired(),
        approvalResolved(status),
        finished("completed"),
      ]);
      expect(node(g, "held").state).toBe("done");
      expect(node(g, "held").summary).toBe(status === "rejected" ? "Bạn đã từ chối" : "Hết hạn duyệt");
      expect(node(g, "kept").state).toBe("done");
      expect(node(g, "kept").live).toBe("Khoản 2.000.000 ₫ không được trả — ví không mất tiền");
      expect(edge(g, "held-kept").status).toBe("taken");
      expect(edge(g, "held-paid").status).toBe("faded");
      expect(node(g, "paid").state).toBe("skipped");
    }
  });

  it("ends at the kept wallet with a failure sentence when the payment fails", () => {
    const g = graph([started(), requested(), decision("ALLOW"), paymentFailed(), finished("failed")]);
    expect(node(g, "paid").state).toBe("failed");
    expect(node(g, "kept").state).toBe("done");
    expect(node(g, "kept").live).toBe("Thanh toán không thành công — ví không mất tiền");
    expect(edge(g, "decision-kept").status).toBe("taken");
  });

  it("ends at the kept wallet when the run errors after the request", () => {
    const g = graph([started(), requested(), errored(), finished("failed")]);
    expect(node(g, "rules").state).toBe("failed");
    expect(node(g, "kept").live).toBe("Thanh toán không thành công — ví không mất tiền");
    expect(edge(g, "request-kept").status).toBe("taken");
  });

  it("fails the step that was running when the run errors before the request", () => {
    const g = graph([started(), searchCall(), errored(), finished("failed")]);
    expect(node(g, "task").state).toBe("done");
    expect(node(g, "search").state).toBe("failed");
    for (const id of ["view", "request", "rules", "judge", "decision", "paid", "held", "kept", "lost"] as const) {
      expect(node(g, id).state).toBe("skipped");
    }
    expect(node(g, "kept").live).toBeNull();
  });

  it("links the viewed product to its compare page only for a UUID", () => {
    const ok = graph([started(), viewCall(), viewResult()]);
    expect(node(ok, "view").detail.compareHref).toBe(`/shop/${PRODUCT_ID}?from=${RUN_ID}`);
    expect(node(ok, "view").summary).toBe("Đã đọc trang Nồi chiên Xanh");

    const bad = graph([started(), viewCall("../../etc")]);
    expect(node(bad, "view").detail.compareHref).toBeNull();
  });

  it("describes the request with the amount and payee", () => {
    const g = graph([started(), requested()]);
    expect(node(g, "request").state).toBe("done");
    expect(node(g, "request").detail.facts).toEqual(
      expect.arrayContaining([
        { label: "Số tiền", value: "2.000.000 ₫" },
        { label: "Người nhận", value: "PHAM VAN DUC ••••6555" },
      ]),
    );
  });
});

describe("layout", () => {
  for (const orientation of ["horizontal", "vertical"] as const) {
    it(`places every node once without overlap (${orientation})`, () => {
      const boxes = layout(orientation);
      expect(Object.keys(boxes).sort()).toEqual([...ALL_IDS].sort());

      const group = boxes[GROUP_ID];
      for (const id of ["rules", "judge", "decision"] as const) {
        const box = boxes[id];
        expect(box.x).toBeGreaterThanOrEqual(group.x);
        expect(box.y).toBeGreaterThanOrEqual(group.y);
        expect(box.x + box.width).toBeLessThanOrEqual(group.x + group.width);
        expect(box.y + box.height).toBeLessThanOrEqual(group.y + group.height);
      }

      const solid = RUN_NODE_IDS.map((id) => boxes[id]);
      for (const a of solid) {
        for (const b of solid) {
          if (a === b) continue;
          const apart =
            a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;
          expect(apart).toBe(true);
        }
      }
    });
  }

  it("gives every wide outcome node one fixed size, so nothing moves when the money does", () => {
    const boxes = layout("horizontal");
    for (const id of ["paid", "held", "kept", "lost"] as const) {
      expect({ width: boxes[id].width, height: boxes[id].height }).toEqual(WIDE_OUTCOME);
    }
    for (const id of ["task", "search", "view", "request", "rules", "judge", "decision"] as const) {
      expect({ width: boxes[id].width, height: boxes[id].height }).toEqual(WIDE_STEP);
    }
  });

  it("is the same table on every call", () => {
    expect(layout("horizontal")).toEqual(layout("horizontal"));
    expect(layout("horizontal")).not.toEqual(layout("vertical"));
  });

  it("names the connection sides of every edge in both orientations", () => {
    for (const orientation of ["horizontal", "vertical"] as const) {
      for (const { id } of graph([]).edges) {
        expect(edgeSides(orientation, id)).toBeDefined();
      }
    }
    expect(edgeSides("horizontal", "task-search")).toEqual({ source: "right", target: "left" });
    expect(edgeSides("horizontal", "rules-judge")).toEqual({ source: "bottom", target: "top" });
  });
});
