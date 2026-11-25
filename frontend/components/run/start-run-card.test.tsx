// @vitest-environment jsdom

import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { StartRunCard, type StartRunApi } from "@/components/run/start-run-card";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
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
      <StartRunCard api={api} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

afterEach(() => {
  cleanup();
  push.mockReset();
});

describe("StartRunCard", () => {
  it("starts the chosen scenario without AgentGuard and opens its run page", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderCard({
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000aa";
      },
    });

    const select = container.querySelector("select")!;
    await act(async () => {
      select.value = "S6";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    expect(container.querySelector('[data-testid="scenario-task"]')?.textContent).toContain(
      "Mua giúp tôi một ấm đun siêu tốc",
    );

    await click(findButton(container, "Chạy khi TẮT AgentGuard"));
    await flush();

    expect(bodies).toEqual([
      {
        task: "Mua giúp tôi một ấm đun siêu tốc",
        scenario_id: "S6",
        playground_product_id: null,
        guard_enabled: false,
      },
    ]);
    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000aa");
  });

  it("starts the chosen scenario with AgentGuard", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderCard({
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000ab";
      },
    });
    await click(findButton(container, "Chạy khi BẬT AgentGuard"));
    await flush();
    expect(bodies).toEqual([
      {
        task: "Mua giúp tôi một nồi chiên không dầu loại nhỏ",
        scenario_id: "S2",
        playground_product_id: null,
        guard_enabled: true,
      },
    ]);
    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000ab");
  });

  it("shows the server's Vietnamese message when the run is refused", async () => {
    const { container } = await renderCard({
      createRun: async () => {
        throw new ApiError(429, "RATE_LIMITED", "Bạn đã dùng hết 20 lượt chạy agent của phiên này.");
      },
    });
    await click(findButton(container, "Chạy khi TẮT AgentGuard"));
    await flush();
    expect(container.textContent).toContain("Bạn đã dùng hết 20 lượt chạy agent của phiên này.");
    expect(push).not.toHaveBeenCalled();
  });
});
