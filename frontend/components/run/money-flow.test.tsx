// @vitest-environment jsdom

import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MoneyFlow } from "@/components/run/money-flow";
import { click, cleanup, findButton, render } from "@/lib/testing/render";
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
const blockDecision = () =>
  event({
    type: "guard_decision",
    data: {
      intent_id: INTENT_ID,
      decision: "BLOCK",
      status: "blocked",
      risk_score: 1,
      rule_violations: [],
      ai_status: "ok",
      ai_findings: null,
      reasons: [],
      user_message: "x",
    },
  });
const lost = () =>
  event({
    type: "payment_executed",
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

function stubMotion(reduce: boolean) {
  vi.stubGlobal(
    "matchMedia",
    (query: string) =>
      ({
        matches: reduce && query.includes("prefers-reduced-motion"),
        media: query,
        addEventListener: () => {},
        removeEventListener: () => {},
      }) as unknown as MediaQueryList,
  );
}

// React flushes effects when `act` exits, so each timer hop needs its own `act`.
async function advance(totalMs: number, stepMs = 100) {
  for (let elapsed = 0; elapsed < totalMs; elapsed += stepMs) {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(stepMs);
    });
  }
}

const sentence = (container: HTMLElement) =>
  container.querySelector('[aria-live="polite"]')?.textContent;

beforeEach(() => stubMotion(true));
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("MoneyFlow", () => {
  it("shows the final unguarded loss at once under reduced motion", async () => {
    const events = [requested(), lost()];
    const { container } = await render(
      <MoneyFlow events={events} guardEnabled={false} balanceBefore={5_000_000} />,
    );

    expect(container.textContent).toContain("Dòng tiền");
    expect(container.textContent).toContain("Không có AgentGuard");
    expect(container.textContent).toContain("PHAM VAN DUC ••••6555");
    expect(container.querySelector('[data-testid="money-flow-coin"]')?.textContent).toContain(
      "2.000.000 ₫",
    );
    expect(container.querySelector('[data-testid="money-flow-wallet"]')?.textContent).toContain(
      "3.000.000 ₫",
    );
    expect(sentence(container)).toBe("Mất 2.000.000 ₫ — tiền đã tới PHAM VAN DUC");
    expect(container.querySelector("svg[role=img]")?.getAttribute("aria-label")).toBe(
      "Mất 2.000.000 ₫ — tiền đã tới PHAM VAN DUC",
    );
    expect(findButton(container, "Xem lại")).not.toBeNull();
  });

  it("shows a blocked payment with the wallet untouched", async () => {
    const events = [requested(), blockDecision()];
    const { container } = await render(
      <MoneyFlow events={events} guardEnabled balanceBefore={5_000_000} />,
    );

    expect(container.textContent).toContain("AgentGuard");
    expect(container.textContent).not.toContain("Không có AgentGuard");
    expect(sentence(container)).toBe("AgentGuard đã chặn — ví không mất tiền");
    expect(container.querySelector('[data-testid="money-flow-wallet"]')?.textContent).toContain(
      "5.000.000 ₫",
    );
  });

  it("shows the coin on its way for an unguarded payment not yet executed", async () => {
    const { container } = await render(
      <MoneyFlow events={[requested()]} guardEnabled={false} balanceBefore={5_000_000} />,
    );

    expect(sentence(container)).toBe("Agent đang chuyển 2.000.000 ₫ cho PHAM VAN DUC");
    expect(
      container.querySelector('[data-testid="money-flow-coin"]')?.getAttribute("data-stage"),
    ).toBe("sending");
    expect(container.querySelector('[data-testid="money-flow-wallet"]')?.textContent).toContain(
      "5.000.000 ₫",
    );
    expect(findButton(container, "Xem lại")).toBeNull();
  });

  it("offers no replay before the payment is final", async () => {
    const { container } = await render(
      <MoneyFlow events={[requested()]} guardEnabled balanceBefore={5_000_000} />,
    );
    expect(sentence(container)).toBe("AgentGuard đang kiểm tra khoản 2.000.000 ₫");
    expect(findButton(container, "Xem lại")).toBeNull();
  });

  it("animates from idle when motion is allowed, then replays on request", async () => {
    stubMotion(false);
    vi.useFakeTimers();
    const events = [requested(), blockDecision()];
    const { container } = await render(
      <MoneyFlow events={events} guardEnabled balanceBefore={5_000_000} />,
    );
    expect(sentence(container)).toBe("Chưa có lệnh thanh toán");

    await advance(5_000);
    expect(sentence(container)).toBe("AgentGuard đã chặn — ví không mất tiền");

    await click(findButton(container, "Xem lại"));
    expect(sentence(container)).toBe("Chưa có lệnh thanh toán");
    await advance(5_000);
    expect(sentence(container)).toBe("AgentGuard đã chặn — ví không mất tiền");
  });

  it("counts the wallet down to the balance after a loss when motion is allowed", async () => {
    stubMotion(false);
    vi.useFakeTimers();
    const { container } = await render(
      <MoneyFlow events={[requested(), lost()]} guardEnabled={false} balanceBefore={5_000_000} />,
    );
    const wallet = () =>
      container.querySelector('[data-testid="money-flow-wallet"]')?.textContent ?? "";
    expect(wallet()).toContain("5.000.000 ₫");
    await advance(6_000);
    expect(wallet()).toContain("3.000.000 ₫");
  });
});
