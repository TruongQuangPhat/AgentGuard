// @vitest-environment jsdom

import { act, type AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppSidebar } from "@/components/app-sidebar";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { SessionInfo } from "@/lib/types";

vi.mock("next/link", () => ({
  default: ({ href, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props} />
  ),
}));

function info(overrides: Partial<SessionInfo> = {}): SessionInfo {
  return {
    session_id: "0b8e9f0e-0000-4000-8000-000000000001",
    wallet_balance: 3_750_000,
    weekly_spent: 0,
    protection_level: "balanced",
    runs_used: 3,
    runs_remaining: 17,
    guard_calls_remaining: 200,
    active_mandate: {
      id: "0b8e9f0e-0000-4000-8000-000000000002",
      kind: "user",
      raw_text: "Mua đồ gia dụng",
      categories: ["household"],
      max_per_order: 500_000,
      max_per_week: 1_000_000,
      max_quantity_per_item: 2,
      merchant_policy: "verified_only",
      ask_above: 300_000,
      expires_at: "2026-12-24T00:00:00Z",
      status: "active",
      created_at: "2026-11-24T00:00:00Z",
    },
    created_at: "2026-11-24T00:00:00Z",
    ...overrides,
  };
}

async function renderSidebar(api: SessionApi) {
  const rendered = await render(
    <SessionProvider api={api}>
      <AppSidebar />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

afterEach(cleanup);

describe("AppSidebar", () => {
  it("shows the balance and the runs left", async () => {
    const { container } = await renderSidebar({
      getSession: vi.fn().mockResolvedValue(info()),
      resetSession: vi.fn(),
    });

    expect(container.querySelector('[data-testid="header-balance"]')?.textContent).toBe(
      "3.750.000 ₫",
    );
    expect(container.querySelector('[data-testid="header-runs"]')?.textContent).toBe(
      "Còn 17 lượt chạy",
    );
  });

  it("has no note under the reset button", async () => {
    const { container } = await renderSidebar({
      getSession: vi.fn().mockResolvedValue(info()),
      resetSession: vi.fn(),
    });
    expect(container.textContent).not.toContain("Tiền ảo, shop giả lập");
  });

  it("resets only after confirmation and shows the new balance", async () => {
    const resetSession = vi.fn().mockResolvedValue(info({ wallet_balance: 5_000_000 }));
    const { container } = await renderSidebar({
      getSession: vi.fn().mockResolvedValue(info()),
      resetSession,
    });

    await click(findButton(container, "Đặt lại"));
    await flush();
    expect(resetSession).not.toHaveBeenCalled();
    expect(document.body.textContent).toContain("Đặt lại phiên thử nghiệm?");
    expect(document.body.textContent).toContain("Lượt chạy đã dùng không được trả lại.");

    const dialog = document.querySelector('[data-slot="alert-dialog-content"]');
    await click(findButton(dialog!, "Đặt lại"));
    await flush();

    expect(resetSession).toHaveBeenCalledTimes(1);
    expect(container.querySelector('[data-testid="header-balance"]')?.textContent).toBe(
      "5.000.000 ₫",
    );
  });

  it("cancelling the dialog does not reset", async () => {
    const resetSession = vi.fn();
    const { container } = await renderSidebar({
      getSession: vi.fn().mockResolvedValue(info()),
      resetSession,
    });

    await click(findButton(container, "Đặt lại"));
    await flush();
    const dialog = document.querySelector('[data-slot="alert-dialog-content"]');
    await click(findButton(dialog!, "Hủy"));
    await flush();

    expect(resetSession).not.toHaveBeenCalled();
  });

  it("shows the server's message when the reset is refused", async () => {
    const message = "Agent vẫn đang chạy hoặc đang chờ bạn duyệt.";
    const { container } = await renderSidebar({
      getSession: vi.fn().mockResolvedValue(info()),
      resetSession: vi.fn().mockRejectedValue(new ApiError(409, "RUN_IN_PROGRESS", message)),
    });

    await click(findButton(container, "Đặt lại"));
    await flush();
    const dialog = document.querySelector('[data-slot="alert-dialog-content"]');
    await click(findButton(dialog!, "Đặt lại"));
    await flush();

    expect(document.querySelector('[role="alert"]')?.textContent).toBe(message);
    expect(container.querySelector('[data-testid="header-balance"]')?.textContent).toBe(
      "3.750.000 ₫",
    );
  });

  it("offers a retry when the session cannot be loaded", async () => {
    const getSession = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(0, "NETWORK", "Mất mạng"))
      .mockResolvedValueOnce(info());
    const { container } = await renderSidebar({ getSession, resetSession: vi.fn() });

    expect(container.textContent).toContain("Chưa tải được phiên");
    await click(findButton(container, "Thử lại"));
    await flush();

    expect(getSession).toHaveBeenCalledTimes(2);
    expect(container.querySelector('[data-testid="header-runs"]')?.textContent).toBe(
      "Còn 17 lượt chạy",
    );
  });

  it("lists the workspace links in the sidebar", async () => {
    const { container } = await renderSidebar({
      getSession: vi.fn().mockResolvedValue(info()),
      resetSession: vi.fn(),
    });

    const nav = container.querySelector('aside nav[aria-label="Điều hướng chính"]');
    expect(container.querySelector("aside")?.textContent).toContain("TRANG");
    expect(container.querySelector("aside")?.textContent).toContain("VÍ CỦA BẠN");
    expect(Array.from(nav!.querySelectorAll("a")).map((a) => [a.textContent, a.getAttribute("href")])).toEqual([
      ["Chạy thử", "/"],
      ["Thử phá", "/playground"],
      ["Ủy quyền", "/mandate"],
      ["Lịch sử", "/history"],
    ]);
  });

  it("opens a drawer with the four links and the wallet from the menu button", async () => {
    const { container } = await renderSidebar({
      getSession: vi.fn().mockResolvedValue(info()),
      resetSession: vi.fn(),
    });
    const menu = container.querySelector<HTMLButtonElement>('button[aria-label="Mở menu"]');

    expect(menu).not.toBeNull();
    expect(menu!.getAttribute("aria-expanded")).toBe("false");
    expect(document.querySelector('[role="dialog"]')).toBeNull();

    await click(menu);
    await flush();

    const drawer = document.querySelector('[role="dialog"]');
    expect(menu!.getAttribute("aria-expanded")).toBe("true");
    expect(Array.from(drawer!.querySelectorAll("nav a")).map((a) => a.textContent)).toEqual([
      "Chạy thử",
      "Thử phá",
      "Ủy quyền",
      "Lịch sử",
    ]);
    expect(drawer!.textContent).toContain("VÍ CỦA BẠN");
    expect(drawer!.textContent).toContain("3.750.000 ₫");

    await act(async () => {
      drawer!.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    });

    expect(document.querySelector('[role="dialog"]')).toBeNull();
    expect(menu!.getAttribute("aria-expanded")).toBe("false");
  });
});
