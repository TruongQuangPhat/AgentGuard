// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from "vitest";

import { FeaturedScenario } from "@/components/lab/featured-scenario";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { SCENARIO_ITEMS } from "@/lib/testing/scenarios";
import { cleanup, flush, render } from "@/lib/testing/render";
import type { LabApi } from "@/lib/lab-api";
import type { SessionInfo } from "@/lib/types";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

async function renderFeatured(labApi: LabApi) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <FeaturedScenario labApi={labApi} startApi={{ createRun: vi.fn() }} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

afterEach(cleanup);

describe("FeaturedScenario", () => {
  it("shows only the recommended S2 card, runnable at once, and links to the Lab", async () => {
    const { container } = await renderFeatured({ listScenarios: async () => SCENARIO_ITEMS });
    const cards = container.querySelectorAll("[data-testid^='scenario-card-']");
    expect(cards).toHaveLength(1);
    expect(cards[0].getAttribute("data-testid")).toBe("scenario-card-S2");
    expect(cards[0].textContent).toContain("Chạy khi TẮT AgentGuard");
    expect(cards[0].textContent).toContain("Chạy khi BẬT AgentGuard");
    expect(container.querySelector('a[href="/lab"]')?.textContent).toContain("Xem cả 6 kịch bản");
    expect(container.textContent).not.toContain("Bản thử");
  });

  it("offers a retry when the scenarios cannot be loaded", async () => {
    const { container } = await renderFeatured({
      listScenarios: async () => {
        throw new ApiError(0, "NETWORK", "Không kết nối được máy chủ AgentGuard.");
      },
    });
    expect(container.textContent).toContain("Không kết nối được máy chủ AgentGuard.");
    expect(container.querySelector('a[href="/lab"]')).not.toBeNull();
  });
});
