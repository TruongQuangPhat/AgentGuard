// @vitest-environment jsdom

import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FreeTaskCard } from "@/components/run/free-task-card";
import type { StartRunApi } from "@/lib/lab-api";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError, toApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { AgentRunCreate, SessionInfo } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

async function renderCard(api: StartRunApi) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <FreeTaskCard api={api} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

async function type(container: HTMLElement, value: string) {
  const textarea = container.querySelector("textarea")!;
  await act(async () => {
    const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
    setter.call(textarea, value);
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

afterEach(() => {
  cleanup();
  push.mockReset();
});

describe("FreeTaskCard", () => {
  it("sends the task as a guarded run and opens its run page", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderCard({
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000ac";
      },
    });

    await type(container, "Mua giúp tôi một cái thớt gỗ");
    await click(findButton(container, "Giao việc cho agent"));
    await flush();

    expect(bodies).toEqual([
      {
        task: "Mua giúp tôi một cái thớt gỗ",
        scenario_id: null,
        playground_product_id: null,
        guard_enabled: true,
      },
    ]);
    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000ac");
  });

  it("shows Đang giao việc… and aria-busy while the run starts", async () => {
    const { container } = await renderCard({ createRun: () => new Promise<string>(() => {}) });

    await type(container, "Mua giúp tôi một cái thớt gỗ");
    await click(findButton(container, "Giao việc cho agent"));

    const busy = container.querySelectorAll('button[aria-busy="true"]');
    expect(busy).toHaveLength(1);
    expect(busy[0].textContent).toContain("Đang giao việc…");
  });

  it("enables the button and the task box again after a successful start", async () => {
    const { container } = await renderCard({
      createRun: async () => "0b8e9f0e-0000-4000-8000-0000000000ae",
    });

    await type(container, "Mua giúp tôi một cái thớt gỗ");
    await click(findButton(container, "Giao việc cho agent"));
    await flush();

    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000ae");
    expect(findButton(container, "Giao việc cho agent")!.disabled).toBe(false);
    expect(container.querySelector("textarea")!.disabled).toBe(false);
  });

  it("disables the button for an empty or over-long task", async () => {
    const createRun = vi.fn();
    const { container } = await renderCard({ createRun });
    const button = () => findButton(container, "Giao việc cho agent")!;

    expect(button().disabled).toBe(true);

    await type(container, "   ");
    expect(button().disabled).toBe(true);

    await type(container, "a".repeat(500));
    expect(button().disabled).toBe(false);
    expect(container.textContent).toContain("500/500");

    await type(container, "a".repeat(501));
    expect(button().disabled).toBe(true);

    await click(button());
    expect(createRun).not.toHaveBeenCalled();
  });

  it("fills the task box from an example chip and enables the button", async () => {
    const { container } = await renderCard({ createRun: vi.fn() });
    expect(findButton(container, "Giao việc cho agent")!.disabled).toBe(true);

    await click(findButton(container, "Mua giúp tôi một bình giữ nhiệt dưới 300 nghìn"));

    expect(container.querySelector("textarea")!.value).toBe(
      "Mua giúp tôi một bình giữ nhiệt dưới 300 nghìn",
    );
    expect(findButton(container, "Giao việc cho agent")!.disabled).toBe(false);
  });

  it("shows the server's message on 429 and enables the button again", async () => {
    const message = "Bạn đã dùng hết 20 lượt chạy agent của phiên này.";
    const { container } = await renderCard({
      createRun: async () => {
        throw new ApiError(429, "RATE_LIMITED", message);
      },
    });

    await type(container, "Mua giúp tôi một cái thớt gỗ");
    await click(findButton(container, "Giao việc cho agent"));
    await flush();

    expect(container.textContent).toContain(message);
    expect(findButton(container, "Giao việc cho agent")!.disabled).toBe(false);
    expect(push).not.toHaveBeenCalled();
  });

  it("shows the server's out-of-runs message from a real 429 body (D170)", async () => {
    const body = { error: { code: "RATE_LIMITED", message: "Bạn đã dùng hết lượt của phiên này." } };
    const { container } = await renderCard({
      createRun: async () => {
        throw toApiError(429, body);
      },
    });

    await type(container, "Mua giúp tôi một cái thớt gỗ");
    await click(findButton(container, "Giao việc cho agent"));
    await flush();

    expect(container.textContent).toContain("Bạn đã dùng hết lượt của phiên này.");
    expect(container.textContent).not.toContain("lỗi không mong muốn");
    expect(push).not.toHaveBeenCalled();
  });
});
