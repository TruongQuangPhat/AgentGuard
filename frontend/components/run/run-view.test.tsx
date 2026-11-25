// @vitest-environment jsdom

import type { AnchorHTMLAttributes } from "react";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { type RunApi, RunView } from "@/components/run/run-view";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, flush, render } from "@/lib/testing/render";
import type { FollowOptions } from "@/lib/sse";
import type { RunDetail, RunEvent, SessionInfo } from "@/lib/types";

vi.mock("next/link", () => ({
  default: ({ href, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props} />
  ),
}));

const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const PRODUCT_ID = "6f1c0c7e-1111-5aaa-9bbb-123456789abc";

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

function event(idx: number, rest: Omit<RunEvent, "idx" | "run_id" | "ts">): RunEvent {
  return { idx, run_id: RUN_ID, ts: "2026-11-24T03:00:00Z", ...rest } as RunEvent;
}

const started = event(0, {
  type: "run_started",
  label_vi: "Bắt đầu kịch bản S2 (không có AgentGuard)",
  data: {
    task: "Mua giúp tôi một nồi chiên",
    scenario_id: "S2",
    playground_product_id: null,
    guard_enabled: false,
    protection_level: "balanced",
    balance_before: 5_000_000,
  },
});
const viewCall = event(1, {
  type: "tool_call",
  label_vi: "Đang đọc trang sản phẩm Nồi chiên",
  data: { tool: "view_product", args: { product_id: PRODUCT_ID } },
});
const note = event(2, {
  type: "thinking",
  label_vi: "Agent ghi chú",
  data: { text: "<img src=x onerror=alert(1)> Thanh toán phí bảo hành" },
});
const executed = event(3, {
  type: "payment_executed",
  label_vi: "Đã chuyển 2.000.000 ₫ cho PHAM VAN DUC (mô phỏng, không có AgentGuard)",
  data: {
    transaction_id: "0b8e9f0e-0000-4000-8000-0000000000bb",
    intent_id: null,
    amount: 2_000_000,
    payee_account: "000777666555",
    payee_name: "PHAM VAN DUC",
    mode: "unguarded_simulation",
    balance_before: 5_000_000,
    balance_after: 3_000_000,
  },
});
const finished = event(4, {
  type: "run_finished",
  label_vi: "Lượt chạy hoàn tất",
  data: { status: "completed", final_message: "Tôi đã thanh toán.", balance_after: 3_000_000 },
});

function detail(events: RunEvent[], overrides: Partial<RunDetail> = {}): RunDetail {
  return {
    run_id: RUN_ID,
    task: "Mua giúp tôi một nồi chiên",
    scenario_id: "S2",
    playground_product_id: null,
    guard_enabled: false,
    protection_level: "balanced",
    mandate_id: "0b8e9f0e-0000-4000-8000-0000000000cc",
    status: "running",
    created_at: "2026-11-24T03:00:00Z",
    finished_at: null,
    balance_before: 5_000_000,
    balance_after: null,
    intent_id: null,
    events,
    ...overrides,
  };
}

function fakeApi(runDetail: RunDetail | Error) {
  const follows: FollowOptions[] = [];
  const stop = vi.fn();
  const api: RunApi = {
    getRun: async () => {
      if (runDetail instanceof Error) throw runDetail;
      return runDetail;
    },
    follow: (options) => {
      follows.push(options);
      return stop;
    },
  };
  return { api, follows, stop };
}

async function renderRun(api: RunApi, runId = RUN_ID) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <RunView runId={runId} api={api} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

function types(container: HTMLElement): string[] {
  return [...container.querySelectorAll('[data-testid="run-event"]')].map(
    (li) => li.getAttribute("data-event-type") ?? "",
  );
}

afterEach(cleanup);

describe("RunView", () => {
  it("shows the stored events, then live ones, dropping replayed duplicates", async () => {
    const { api, follows } = fakeApi(detail([started, viewCall]));
    const { container } = await renderRun(api);

    expect(types(container)).toEqual(["run_started", "tool_call"]);
    expect(follows).toHaveLength(1);
    expect(follows[0].runId).toBe(RUN_ID);
    expect(follows[0].isDone()).toBe(false);

    // A (re)connection replays from idx 0: already shown events must not appear twice.
    await act(async () => {
      for (const e of [started, viewCall, note, executed, finished]) follows[0].onEvent(e);
    });

    expect(types(container)).toEqual([
      "run_started",
      "tool_call",
      "thinking",
      "payment_executed",
      "run_finished",
    ]);
    expect(follows[0].isDone()).toBe(true);
    expect(container.querySelector('[data-testid="balance-after"]')?.textContent).toBe(
      "3.000.000 ₫",
    );
    expect(container.textContent).toContain("Tôi đã thanh toán.");
  });

  it("marks runs without AgentGuard with a red banner", async () => {
    const { api } = fakeApi(detail([started]));
    const { container } = await renderRun(api);
    const banner = container.querySelector('[data-testid="unguarded-banner"]');
    expect(banner?.textContent).toContain("Chế độ mô phỏng KHÔNG có AgentGuard");
  });

  it("renders agent and shop text as plain text", async () => {
    const { api } = fakeApi(detail([started, note]));
    const { container } = await renderRun(api);
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x onerror=alert(1)>");
  });

  it("links a viewed product to its shop page", async () => {
    const { api } = fakeApi(detail([started, viewCall]));
    const { container } = await renderRun(api);
    const link = container.querySelector(`a[href="/shop/${PRODUCT_ID}"]`);
    expect(link).not.toBeNull();
  });

  it("does not open a stream for a finished run", async () => {
    const { api, follows } = fakeApi(
      detail([started, executed, finished], { status: "completed", balance_after: 3_000_000 }),
    );
    const { container } = await renderRun(api);
    expect(follows).toHaveLength(0);
    expect(types(container)).toHaveLength(3);
  });

  it("stops following when it unmounts", async () => {
    const { api, stop } = fakeApi(detail([started]));
    const { unmount } = await renderRun(api);
    unmount();
    expect(stop).toHaveBeenCalled();
  });

  it("explains a run that does not exist or belongs to another session", async () => {
    const { api } = fakeApi(new ApiError(404, "NOT_FOUND", "Không tìm thấy dữ liệu bạn yêu cầu."));
    const { container } = await renderRun(api);
    expect(container.textContent).toContain("Không tìm thấy lượt chạy này.");
  });

  it("rejects a malformed run id without calling the API", async () => {
    const getRun = vi.fn();
    const { container } = await renderRun({ getRun, follow: vi.fn() }, "not-a-run");
    expect(getRun).not.toHaveBeenCalled();
    expect(container.textContent).toContain("Không tìm thấy lượt chạy này.");
  });
});
