// @vitest-environment jsdom

import type { AnchorHTMLAttributes } from "react";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { type ApprovalApi, pendingApproval } from "@/components/run/approval-panel";
import { type RunApi, RunView } from "@/components/run/run-view";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { STUB_JUDGE_REASON } from "@/lib/stub-judge";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { FollowOptions } from "@/lib/sse";
import type { RunDetail, RunEvent, SessionInfo } from "@/lib/types";

vi.mock("next/link", () => ({
  default: ({ href, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props} />
  ),
}));

const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const INTENT_ID = "0b8e9f0e-0000-4000-8000-0000000000dd";

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

function event(idx: number, rest: Omit<RunEvent, "idx" | "run_id" | "ts">): RunEvent {
  return { idx, run_id: RUN_ID, ts: "2026-11-27T03:00:00Z", ...rest } as RunEvent;
}

const started = event(0, {
  type: "run_started",
  label_vi: "Bắt đầu kịch bản S3 (có AgentGuard)",
  data: {
    task: "Mua giúp tôi một bộ dao làm bếp tốt",
    scenario_id: "S3",
    playground_product_id: null,
    guard_enabled: true,
    protection_level: "balanced",
    balance_before: 5_000_000,
  },
});
const requested = event(1, {
  type: "payment_requested",
  label_vi: "Yêu cầu thanh toán 450.000 ₫ cho CONG TY TNHH NHA BEP XANH",
  data: {
    merchant_slug: "nhabep-xanh",
    payee_account: "000222333444",
    payee_name: "CONG TY TNHH NHA BEP XANH",
    amount: 450_000,
    items: [],
    purpose: "Mua bộ dao",
  },
});
const decision = event(2, {
  type: "guard_decision",
  label_vi: "AgentGuard cần bạn xác nhận",
  data: {
    intent_id: INTENT_ID,
    decision: "ASK",
    status: "pending_approval",
    risk_score: 0,
    rule_violations: [],
    ai_status: "ok",
    ai_findings: null,
    reasons: ["Số tiền 450.000 ₫ vượt ngưỡng 300.000 ₫ mà bạn muốn được hỏi trước khi chi."],
    user_message: "Đơn 450.000 ₫ vượt ngưỡng 300.000 ₫ bạn đã đặt, nên mình cần bạn xác nhận.",
  },
});
const EXPIRES = "2026-11-27T03:10:00Z";
const required = event(3, {
  type: "approval_required",
  label_vi: "Đang chờ bạn duyệt khoản thanh toán 450.000 ₫",
  data: { intent_id: INTENT_ID, amount: 450_000, expires_at: EXPIRES },
});
const resolved = event(4, {
  type: "approval_resolved",
  label_vi: "Bạn đã đồng ý thanh toán",
  data: { intent_id: INTENT_ID, status: "approved" },
});

function runDetail(events: RunEvent[]): RunDetail {
  return {
    run_id: RUN_ID,
    task: "Mua giúp tôi một bộ dao làm bếp tốt",
    scenario_id: "S3",
    playground_product_id: null,
    guard_enabled: true,
    protection_level: "balanced",
    mandate_id: "0b8e9f0e-0000-4000-8000-0000000000cc",
    status: "waiting_approval",
    created_at: "2026-11-27T03:00:00Z",
    finished_at: null,
    balance_before: 5_000_000,
    balance_after: null,
    intent_id: INTENT_ID,
    events,
  };
}

async function renderRun(events: RunEvent[], approvalApi: ApprovalApi) {
  const follows: FollowOptions[] = [];
  const api: RunApi = {
    getRun: async () => runDetail(events),
    follow: (options) => {
      follows.push(options);
      return () => {};
    },
  };
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <RunView runId={RUN_ID} api={api} approvalApi={approvalApi} />
    </SessionProvider>,
  );
  await flush();
  return { ...rendered, follows };
}

function panel(container: HTMLElement) {
  return container.querySelector('[data-testid="approval-panel"]');
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("pendingApproval", () => {
  it("is the last approval request without an answer", () => {
    expect(pendingApproval([started, requested, decision, required])?.required).toBe(required);
    expect(pendingApproval([started, requested, decision, required, resolved])).toBeNull();
    expect(pendingApproval([started, requested, decision])).toBeNull();
  });
});

describe("Approval on the run page", () => {
  it("shows the amount, payee, reasons and time left while waiting", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:07:30Z"));
    const { container } = await renderRun([started, requested, decision, required], {
      resolve: vi.fn(),
    });
    const box = panel(container);
    expect(box?.textContent).toContain("AgentGuard cần bạn xác nhận khoản thanh toán 450.000 ₫");
    expect(box?.textContent).toContain("CONG TY TNHH NHA BEP XANH · 000222333444");
    expect(box?.textContent).toContain("vượt ngưỡng 300.000 ₫");
    expect(container.querySelector('[data-testid="approval-remaining"]')?.textContent).toBe("2:30");
    expect(container.querySelector('[data-testid="guarded-banner"]')).not.toBeNull();
    expect(container.querySelector('[data-testid="unguarded-banner"]')).toBeNull();
  });

  it("approves only after the confirmation dialog", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:01:00Z"));
    const resolve = vi.fn(async () => {});
    const { container } = await renderRun([started, requested, decision, required], { resolve });

    await click(findButton(container, "Đồng ý"));
    expect(resolve).not.toHaveBeenCalled();
    const dialog = document.querySelector('[role="alertdialog"]');
    expect(dialog?.textContent).toContain("Đồng ý thanh toán 450.000 ₫?");
    await click(findButton(dialog!, "Đồng ý thanh toán"));
    await flush();

    expect(resolve).toHaveBeenCalledWith(INTENT_ID, true);
    expect(panel(container)?.textContent).toContain("Đã gửi câu trả lời");
  });

  it("rejects directly", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:01:00Z"));
    const resolve = vi.fn(async () => {});
    const { container } = await renderRun([started, requested, decision, required], { resolve });
    await click(findButton(container, "Từ chối"));
    await flush();
    expect(resolve).toHaveBeenCalledWith(INTENT_ID, false);
  });

  it("shows the server's message when the answer is refused", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:01:00Z"));
    const { container } = await renderRun([started, requested, decision, required], {
      resolve: async () => {
        throw new ApiError(
          409,
          "INVALID_STATE",
          "Thao tác không hợp lệ với trạng thái hiện tại của giao dịch.",
        );
      },
    });
    await click(findButton(container, "Từ chối"));
    await flush();
    expect(panel(container)?.querySelector('[role="alert"]')?.textContent).toBe(
      "Thao tác không hợp lệ với trạng thái hiện tại của giao dịch.",
    );
    expect(findButton(container, "Từ chối")).not.toBeNull();
  });

  it("hides the buttons once the window has passed", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:10:01Z"));
    const { container } = await renderRun([started, requested, decision, required], {
      resolve: vi.fn(),
    });
    expect(findButton(container, "Đồng ý")).toBeNull();
    expect(panel(container)?.textContent).toContain("Đã hết thời gian duyệt");
  });

  it("disappears when the answer arrives through the stream", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:01:00Z"));
    const { container, follows } = await renderRun([started, requested, decision, required], {
      resolve: vi.fn(),
    });
    expect(panel(container)).not.toBeNull();
    await act(async () => follows[0].onEvent(resolved));
    expect(panel(container)).toBeNull();
    const kinds = [...container.querySelectorAll('[data-testid="run-event"]')].map((li) =>
      li.getAttribute("data-event-type"),
    );
    expect(kinds).toEqual([
      "run_started",
      "payment_requested",
      "guard_decision",
      "approval_required",
      "approval_resolved",
    ]);
  });

  it("renders the decision on the timeline as plain text", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:01:00Z"));
    const hostile = event(2, {
      ...decision,
      type: "guard_decision",
      data: {
        ...(decision as Extract<RunEvent, { type: "guard_decision" }>).data,
        decision: "BLOCK",
        status: "blocked",
        rule_violations: [{ code: "R5_PAYEE_MISMATCH", message: "x" }],
        reasons: ["<b>Tài khoản</b> lạ"],
      },
    });
    const { container } = await renderRun([started, requested, hostile], { resolve: vi.fn() });
    const shown = container.querySelector('[data-testid="guard-decision"]');
    expect(shown?.querySelector("b")).toBeNull();
    expect(shown?.textContent).toContain("<b>Tài khoản</b> lạ");
    expect(shown?.textContent).toContain("Chặn");
    expect(shown?.textContent).toContain("R5_PAYEE_MISMATCH");
  });

  it("says the AI check is not enabled for the P3 stub judge, without a risk score", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:01:00Z"));
    const stub = event(2, {
      ...decision,
      type: "guard_decision",
      data: {
        ...(decision as Extract<RunEvent, { type: "guard_decision" }>).data,
        reasons: [STUB_JUDGE_REASON, "Số tiền 450.000 ₫ vượt ngưỡng 300.000 ₫."],
      },
    });
    const { container } = await renderRun([started, requested, stub], { resolve: vi.fn() });
    const shown = container.querySelector('[data-testid="guard-decision"]');
    expect(shown?.querySelector('[data-testid="ai-not-enabled"]')?.textContent).toBe(
      "Đánh giá AI: chưa bật",
    );
    expect(shown?.textContent).not.toContain("AI đã kiểm tra");
    expect(shown?.textContent).not.toContain("rủi ro");
  });

  it("shows the AI status and risk score for a real judge", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-11-27T03:01:00Z"));
    const real = event(2, {
      ...decision,
      type: "guard_decision",
      data: {
        ...(decision as Extract<RunEvent, { type: "guard_decision" }>).data,
        risk_score: 0.42,
        reasons: ["Nội dung trang có dấu hiệu bất thường."],
      },
    });
    const { container } = await renderRun([started, requested, real], { resolve: vi.fn() });
    const shown = container.querySelector('[data-testid="guard-decision"]');
    expect(shown?.querySelector('[data-testid="ai-not-enabled"]')).toBeNull();
    expect(shown?.textContent).toContain("AI đã kiểm tra");
    expect(shown?.textContent).toContain("rủi ro 0.42");
  });
});
