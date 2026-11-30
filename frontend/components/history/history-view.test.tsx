// @vitest-environment jsdom

import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { HistoryApi } from "@/components/history/history-api";
import { HistoryView } from "@/components/history/history-view";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { ApprovalResult, PaymentIntentSummary, SessionInfo } from "@/lib/types";

vi.mock("next/link", () => ({
  default: ({ href, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props} />
  ),
}));

const INTENT_ID = "0b8e9f0e-0000-4000-8000-0000000000dd";
const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const TOKEN = "tok_secret.payload.signature";
const NOW = new Date("2026-11-27T03:06:00Z").getTime();

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

function intent(overrides: Partial<PaymentIntentSummary> = {}): PaymentIntentSummary {
  return {
    intent_id: INTENT_ID,
    created_at: "2026-11-27T03:00:00Z",
    expires_at: "2026-11-27T03:10:00Z",
    amount: 450_000,
    decision: "ASK",
    status: "pending_approval",
    merchant_name: "Nhà Bếp Xanh",
    merchant_slug: "nhabep-xanh",
    payee_account: "000222333444",
    payee_name: "CONG TY TNHH NHA BEP XANH",
    protection_level: "balanced",
    reasons: ["Số tiền 450.000 ₫ vượt ngưỡng hỏi lại."],
    risk_score: 0,
    rule_violation_codes: [],
    run_id: null,
    scenario_id: null,
    items: [],
    ...overrides,
  };
}

function approved(token: string | null): ApprovalResult {
  return {
    intent_id: INTENT_ID,
    status: "approved",
    payment_token: token,
    token_expires_at: token ? "2026-11-27T03:11:00Z" : null,
  };
}

async function renderView(api: HistoryApi) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <HistoryView api={api} now={() => NOW} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

async function approveFirst(container: HTMLElement) {
  await click(findButton(container, "Đồng ý"));
  const dialog = document.querySelector('[role="alertdialog"]')!;
  await click(findButton(dialog, "Đồng ý thanh toán"));
  await flush();
}

afterEach(() => {
  cleanup();
  localStorage.clear();
  sessionStorage.clear();
});

describe("HistoryView", () => {
  it("shows an API intent's token once with a copy button and keeps it out of storage", async () => {
    const list = vi
      .fn<HistoryApi["list"]>()
      .mockResolvedValueOnce([intent()])
      .mockResolvedValue([]);
    const resolve = vi.fn<HistoryApi["resolve"]>(async () => approved(TOKEN));
    const { container } = await renderView({ list, resolve });

    expect(list).toHaveBeenCalledWith("pending_approval");
    expect(container.textContent).toContain("còn 4 phút");
    await approveFirst(container);

    expect(resolve).toHaveBeenCalledWith(INTENT_ID, true);
    expect(list).toHaveBeenCalledTimes(2);
    const block = container.querySelector('[data-testid="payment-token"]');
    expect(block?.textContent).toContain(TOKEN);
    expect(block?.textContent).toContain("Sao chép");
    expect(block?.textContent).toContain("POST /wallet/execute");
    expect(JSON.stringify({ ...localStorage })).not.toContain(TOKEN);
    expect(JSON.stringify({ ...sessionStorage })).not.toContain(TOKEN);
  });

  it("shows no token block for an agent-run intent and says the agent continues", async () => {
    const list = vi
      .fn<HistoryApi["list"]>()
      .mockResolvedValueOnce([intent({ run_id: RUN_ID })])
      .mockResolvedValue([]);
    const resolve = vi.fn<HistoryApi["resolve"]>(async () => approved(null));
    const { container } = await renderView({ list, resolve });

    expect(container.querySelector(`a[href="/run/${RUN_ID}"]`)).not.toBeNull();
    await approveFirst(container);

    expect(container.querySelector('[data-testid="payment-token"]')).toBeNull();
    expect(container.textContent).toContain("agent sẽ tiếp tục");
  });

  it("shows the server message and reloads when the intent is no longer pending", async () => {
    const message = "Khoản thanh toán này không còn ở trạng thái chờ duyệt.";
    const list = vi
      .fn<HistoryApi["list"]>()
      .mockResolvedValueOnce([intent()])
      .mockResolvedValue([]);
    const resolve = vi.fn<HistoryApi["resolve"]>(async () => {
      throw new ApiError(409, "INVALID_STATE", message);
    });
    const { container } = await renderView({ list, resolve });

    await approveFirst(container);

    expect(container.textContent).toContain(message);
    expect(list).toHaveBeenCalledTimes(2);
    expect(container.textContent).toContain("Không có khoản nào chờ bạn duyệt.");
  });

  it("shows the server message and reloads when the intent no longer exists", async () => {
    const message = "Không tìm thấy khoản thanh toán này.";
    const list = vi
      .fn<HistoryApi["list"]>()
      .mockResolvedValueOnce([intent()])
      .mockResolvedValue([]);
    const resolve = vi.fn<HistoryApi["resolve"]>(async () => {
      throw new ApiError(404, "NOT_FOUND", message);
    });
    const { container } = await renderView({ list, resolve });

    await approveFirst(container);

    expect(container.textContent).toContain(message);
    expect(list).toHaveBeenCalledTimes(2);
    expect(container.textContent).toContain("Không có khoản nào chờ bạn duyệt.");
  });

  it("offers the scenario link when nothing is pending", async () => {
    const list = vi.fn<HistoryApi["list"]>(async () => []);
    const { container } = await renderView({ list, resolve: vi.fn() });

    expect(container.textContent).toContain("Không có khoản nào chờ bạn duyệt.");
    const link = container.querySelector('a[href="/#kich-ban"]');
    expect(link?.textContent).toContain("Chạy thử kịch bản “Mua hàng hợp lệ nhưng vượt ngưỡng hỏi”");
  });

  it("loads every intent when the 'Tất cả' tab opens and offers retry on failure", async () => {
    const list = vi
      .fn<HistoryApi["list"]>()
      .mockResolvedValueOnce([])
      .mockRejectedValueOnce(new ApiError(0, "NETWORK", "Không kết nối được máy chủ AgentGuard."))
      .mockResolvedValue([intent({ status: "executed", decision: "ALLOW", scenario_id: "S1" })]);
    const { container } = await renderView({ list, resolve: vi.fn() });

    const allTab = Array.from(container.querySelectorAll('[role="tab"]')).find((tab) =>
      tab.textContent?.includes("Tất cả"),
    );
    await click(allTab ?? null);
    await flush();
    expect(list).toHaveBeenLastCalledWith(undefined);
    expect(container.textContent).toContain("Không kết nối được máy chủ AgentGuard.");

    await click(findButton(container, "Thử lại"));
    await flush();
    expect(container.textContent).toContain("Đã thanh toán");
    expect(container.textContent).toContain("Lượt chạy thử");
    expect(container.textContent).toContain("Cho phép");
  });
});
