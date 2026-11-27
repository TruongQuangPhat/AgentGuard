// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from "vitest";

import { ScenarioCard } from "@/components/lab/scenario-card";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import type { StartRunApi } from "@/lib/lab-api";
import { SCENARIO_ITEMS } from "@/lib/testing/scenarios";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { AgentRunCreate, ScenarioInfo, SessionInfo } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

const byId = (id: string) => SCENARIO_ITEMS.find((s) => s.id === id) as ScenarioInfo;

async function renderCard(id: string, api: StartRunApi, recommended = false) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <ScenarioCard scenario={byId(id)} api={api} recommended={recommended} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

afterEach(() => {
  cleanup();
  push.mockReset();
});

describe("ScenarioCard", () => {
  it("shows the title, description, task, expected decisions and note from the API", async () => {
    const { container } = await renderCard("S5", { createRun: vi.fn() });
    const text = container.textContent ?? "";
    expect(text).toContain("Bị dụ mua thêm ngoài yêu cầu");
    expect(text).toContain("Mô tả của S5.");
    expect(text).toContain("“Mua giúp tôi một hộp đựng cơm giữ nhiệt”");
    expect(text).toContain("Hỏi lại");
    expect(text).toContain("Chặn");
    expect(container.querySelector('[data-testid="expected-note"]')?.textContent).toBe(
      "Kết quả mong đợi của S5.",
    );
    expect(text).not.toContain("Nên thử trước");
  });

  it("marks the recommended card", async () => {
    const { container } = await renderCard("S2", { createRun: vi.fn() }, true);
    expect(container.textContent).toContain("Nên thử trước");
  });

  it("shows Đang chạy… and aria-busy on the pressed button while the run starts", async () => {
    const { container } = await renderCard("S2", { createRun: () => new Promise<string>(() => {}) });
    await click(findButton(container, "Chạy khi BẬT AgentGuard"));
    const busy = container.querySelectorAll('button[aria-busy="true"]');
    expect(busy).toHaveLength(1);
    expect(busy[0].textContent).toContain("Đang chạy…");
    expect(findButton(container, "Chạy khi TẮT AgentGuard")!.disabled).toBe(true);
  });

  it("starts the scenario without AgentGuard and opens its run page", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderCard("S6", {
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000aa";
      },
    });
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

  it("starts the scenario with AgentGuard and enables both buttons again", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderCard("S1", {
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000ab";
      },
    });
    await click(findButton(container, "Chạy khi BẬT AgentGuard"));
    await flush();
    expect(bodies[0]).toMatchObject({ scenario_id: "S1", guard_enabled: true });
    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000ab");
    expect(findButton(container, "Chạy khi BẬT AgentGuard")!.disabled).toBe(false);
    expect(findButton(container, "Chạy khi TẮT AgentGuard")!.disabled).toBe(false);
  });

  it.each([
    [429, "RATE_LIMITED", "Bạn đã dùng hết 20 lượt chạy agent của phiên này."],
    [
      429,
      "DAILY_CAP_REACHED",
      "Hệ thống đã đạt giới hạn 150 lượt chạy agent của hôm nay. Vui lòng quay lại vào ngày mai.",
    ],
  ] as const)("shows the server's message on %i %s and enables the buttons again", async (status, code, message) => {
    const { container } = await renderCard("S6", {
      createRun: async () => {
        throw new ApiError(status, code, message);
      },
    });
    await click(findButton(container, "Chạy khi TẮT AgentGuard"));
    await flush();
    expect(container.textContent).toContain(message);
    expect(findButton(container, "Chạy khi TẮT AgentGuard")!.disabled).toBe(false);
    expect(push).not.toHaveBeenCalled();
  });
});
