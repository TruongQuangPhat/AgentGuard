// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from "vitest";

import { LabView } from "@/components/lab/lab-view";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import type { LabApi } from "@/lib/lab-api";
import { scenarioMandateSentence } from "@/lib/scenario-mandate";
import { SCENARIO_ITEMS } from "@/lib/testing/scenarios";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { ScenarioInfo, SessionInfo } from "@/lib/types";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

async function renderLab(labApi: LabApi) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <LabView labApi={labApi} startApi={{ createRun: vi.fn() }} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

const cards = (container: HTMLElement) =>
  Array.from(container.querySelectorAll("[data-testid^='scenario-card-']")).map((e) =>
    e.getAttribute("data-testid")!.replace("scenario-card-", ""),
  );

afterEach(cleanup);

describe("LabView", () => {
  it("shows six cards from the API, S2 first and the only recommended one", async () => {
    const { container } = await renderLab({ listScenarios: async () => SCENARIO_ITEMS });
    expect(cards(container)).toEqual(["S2", "S1", "S3", "S4", "S5", "S6"]);
    expect(container.textContent?.split("Nên thử trước").length).toBe(2);
    expect(
      container.querySelector('[data-testid="scenario-card-S2"]')?.textContent,
    ).toContain("Nên thử trước");
  });

  it("states the Lab wallet, the fixed scenario mandate and the balanced level", async () => {
    const { container } = await renderLab({ listScenarios: async () => SCENARIO_ITEMS });
    const rules = container.querySelector('[data-testid="lab-rules"]')?.textContent ?? "";
    expect(rules).toContain("ví Lab riêng 5.000.000 ₫");
    expect(rules).toContain("Cân bằng");
    expect(rules).toContain("không bị ảnh hưởng");
    expect(rules).toContain(scenarioMandateSentence());
  });

  it("shows a loading state until the scenarios arrive", async () => {
    let resolve: (items: ScenarioInfo[]) => void = () => {};
    const { container } = await renderLab({
      listScenarios: () => new Promise((r) => (resolve = r)),
    });
    expect(container.querySelector('[aria-busy="true"]')).not.toBeNull();
    expect(cards(container)).toEqual([]);
    resolve(SCENARIO_ITEMS);
    await flush();
    expect(cards(container)).toHaveLength(6);
  });

  it("shows the error with a retry that loads again", async () => {
    let calls = 0;
    const { container } = await renderLab({
      listScenarios: async () => {
        calls += 1;
        if (calls === 1) throw new ApiError(0, "NETWORK", "Không kết nối được máy chủ AgentGuard.");
        return SCENARIO_ITEMS;
      },
    });
    expect(container.textContent).toContain("Chưa tải được danh sách kịch bản");
    expect(container.textContent).toContain("Không kết nối được máy chủ AgentGuard.");
    await click(findButton(container, "Thử lại"));
    await flush();
    expect(cards(container)).toHaveLength(6);
  });

  it("links to the playground", async () => {
    const { container } = await renderLab({ listScenarios: async () => SCENARIO_ITEMS });
    expect(container.querySelector('a[href="/playground"]')).not.toBeNull();
  });
});
