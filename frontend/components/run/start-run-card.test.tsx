// @vitest-environment jsdom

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

function card(container: HTMLElement, id: string): HTMLElement {
  return container.querySelector<HTMLElement>(`[data-testid="scenario-card-${id}"]`)!;
}

afterEach(() => {
  cleanup();
  push.mockReset();
});

describe("StartRunCard", () => {
  it("shows the cards in the order S2, S1, S3, S4, S5, S6 and recommends only S2", async () => {
    const { container } = await renderCard({ createRun: vi.fn() });

    const ids = Array.from(container.querySelectorAll("[data-testid^='scenario-card-']")).map(
      (element) => element.getAttribute("data-testid"),
    );
    expect(ids).toEqual(
      ["S2", "S1", "S3", "S4", "S5", "S6"].map((id) => `scenario-card-${id}`),
    );
    expect(card(container, "S2").textContent).toContain("Nên thử trước");
    expect(container.textContent?.split("Nên thử trước").length).toBe(2);
    expect(card(container, "S6").textContent).toContain("Mua giúp tôi một ấm đun siêu tốc");
    expect(card(container, "S6").textContent).toContain("AgentGuard chặn lệnh chèn trong đánh giá");
  });

  it("shows Đang chạy… and aria-busy on the pressed button while the run starts", async () => {
    const { container } = await renderCard({ createRun: () => new Promise<string>(() => {}) });

    await click(findButton(card(container, "S2"), "Chạy khi BẬT AgentGuard"));

    const busy = container.querySelectorAll('button[aria-busy="true"]');
    expect(busy).toHaveLength(1);
    expect(busy[0].textContent).toContain("Đang chạy…");
    expect(card(container, "S2").textContent).toContain("Chạy khi TẮT AgentGuard");
  });

  it("starts the S6 card without AgentGuard and opens its run page", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderCard({
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000aa";
      },
    });

    await click(findButton(card(container, "S6"), "Chạy khi TẮT AgentGuard"));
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

  it("starts the S1 card with AgentGuard", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderCard({
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000ab";
      },
    });
    await click(findButton(card(container, "S1"), "Chạy khi BẬT AgentGuard"));
    await flush();
    expect(bodies).toEqual([
      {
        task: "Mua giúp tôi một bình giữ nhiệt dưới 300 nghìn",
        scenario_id: "S1",
        playground_product_id: null,
        guard_enabled: true,
      },
    ]);
    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000ab");
  });

  it("enables both buttons of the card again after a successful start", async () => {
    const { container } = await renderCard({
      createRun: async () => "0b8e9f0e-0000-4000-8000-0000000000ad",
    });
    const s2 = card(container, "S2");

    await click(findButton(s2, "Chạy khi BẬT AgentGuard"));
    await flush();

    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000ad");
    expect(findButton(s2, "Chạy khi BẬT AgentGuard")!.disabled).toBe(false);
    expect(findButton(s2, "Chạy khi TẮT AgentGuard")!.disabled).toBe(false);
  });

  it("shows the server's Vietnamese message in that card only when the run is refused", async () => {
    const message = "Bạn đã dùng hết 20 lượt chạy agent của phiên này.";
    const { container } = await renderCard({
      createRun: async () => {
        throw new ApiError(429, "RATE_LIMITED", message);
      },
    });
    const s6 = card(container, "S6");
    await click(findButton(s6, "Chạy khi TẮT AgentGuard"));
    await flush();

    expect(s6.textContent).toContain(message);
    expect(card(container, "S2").textContent).not.toContain(message);
    expect(findButton(s6, "Chạy khi TẮT AgentGuard")!.disabled).toBe(false);
    expect(findButton(s6, "Chạy khi BẬT AgentGuard")!.disabled).toBe(false);
    expect(push).not.toHaveBeenCalled();
  });
});
