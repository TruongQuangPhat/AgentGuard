// @vitest-environment jsdom

import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RunNextSteps } from "@/components/run/run-next-steps";
import type { StartRunApi } from "@/lib/lab-api";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { AgentRunCreate, ScenarioId, SessionInfo } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("next/link", () => ({
  default: ({ href, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props} />
  ),
}));

const NEW_RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000bb";
const TASK = "Mua giúp tôi một nồi chiên không dầu loại nhỏ";

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

async function renderSteps(
  props: { scenarioId: ScenarioId | null; guardEnabled: boolean; playgroundProductId?: string | null },
  api: StartRunApi,
) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <RunNextSteps task={TASK} api={api} {...props} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

function link(root: ParentNode, text: string): HTMLAnchorElement | undefined {
  return [...root.querySelectorAll("a")].find((a) => a.textContent?.includes(text));
}

afterEach(() => {
  cleanup();
  push.mockReset();
});

describe("RunNextSteps", () => {
  it("replays an unguarded scenario run with AgentGuard and opens the new run", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderSteps(
      { scenarioId: "S2", guardEnabled: false },
      {
        createRun: async (body) => {
          bodies.push(body);
          return NEW_RUN_ID;
        },
      },
    );

    expect(container.textContent).toContain("Tiếp theo");
    expect(findButton(container, "Chạy lại khi TẮT AgentGuard")).toBeNull();
    await click(findButton(container, "Chạy lại khi BẬT AgentGuard"));
    await flush();

    expect(bodies).toEqual([
      { task: TASK, scenario_id: "S2", playground_product_id: null, guard_enabled: true },
    ]);
    expect(push).toHaveBeenCalledWith(`/run/${NEW_RUN_ID}`);
  });

  it("shows Đang chạy lại… and aria-busy on the rerun button while the run starts", async () => {
    const { container } = await renderSteps(
      { scenarioId: "S2", guardEnabled: false },
      { createRun: () => new Promise<string>(() => {}) },
    );

    await click(findButton(container, "Chạy lại khi BẬT AgentGuard"));

    const busy = container.querySelectorAll('button[aria-busy="true"]');
    expect(busy).toHaveLength(1);
    expect(busy[0].textContent).toContain("Đang chạy lại…");
  });

  it("enables the rerun button again after the new run is opened", async () => {
    const { container } = await renderSteps(
      { scenarioId: "S2", guardEnabled: false },
      { createRun: async () => NEW_RUN_ID },
    );

    await click(findButton(container, "Chạy lại khi BẬT AgentGuard"));
    await flush();

    expect(push).toHaveBeenCalledWith(`/run/${NEW_RUN_ID}`);
    expect(findButton(container, "Chạy lại khi BẬT AgentGuard")!.disabled).toBe(false);
  });

  it("replays a guarded scenario run without AgentGuard for comparison", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderSteps(
      { scenarioId: "S3", guardEnabled: true },
      {
        createRun: async (body) => {
          bodies.push(body);
          return NEW_RUN_ID;
        },
      },
    );

    expect(findButton(container, "Chạy lại khi BẬT AgentGuard")).toBeNull();
    await click(findButton(container, "Chạy lại khi TẮT AgentGuard để so sánh"));
    await flush();

    expect(bodies).toEqual([
      { task: TASK, scenario_id: "S3", playground_product_id: null, guard_enabled: false },
    ]);
    expect(push).toHaveBeenCalledWith(`/run/${NEW_RUN_ID}`);
  });

  it("offers no rerun for a free task and links to the task box, history and home", async () => {
    const createRun = vi.fn();
    const { container } = await renderSteps(
      { scenarioId: null, guardEnabled: true },
      { createRun },
    );

    expect(container.querySelector("button")).toBeNull();
    expect(link(container, "Giao việc khác")?.getAttribute("href")).toBe("/#tu-giao-viec");
    expect(link(container, "Xem lịch sử")?.getAttribute("href")).toBe("/history");
    expect(link(container, "Về trang chủ")?.getAttribute("href")).toBe("/");
    expect(createRun).not.toHaveBeenCalled();
  });

  it("links to history and home next to the rerun button of a scenario run", async () => {
    const { container } = await renderSteps(
      { scenarioId: "S1", guardEnabled: true },
      { createRun: async () => NEW_RUN_ID },
    );

    expect(link(container, "Giao việc khác")).toBeUndefined();
    expect(link(container, "Xem lịch sử")?.getAttribute("href")).toBe("/history");
    expect(link(container, "Về trang chủ")?.getAttribute("href")).toBe("/");
  });

  it("shows the server's message when the rerun is refused and enables the button again", async () => {
    const { container } = await renderSteps(
      { scenarioId: "S2", guardEnabled: false },
      {
        createRun: async () => {
          throw new ApiError(429, "RATE_LIMITED", "Bạn đã dùng hết 20 lượt chạy agent của phiên này.");
        },
      },
    );

    await click(findButton(container, "Chạy lại khi BẬT AgentGuard"));
    await flush();

    expect(container.textContent).toContain("Bạn đã dùng hết 20 lượt chạy agent của phiên này.");
    expect(findButton(container, "Chạy lại khi BẬT AgentGuard")?.disabled).toBe(false);
    expect(push).not.toHaveBeenCalled();
  });
  it("leads a playground run back to its playground page, with no rerun", async () => {
    const createRun = vi.fn();
    const id = "1ae8711a-5df7-4db0-b48d-1959a7f7d67e";
    const { container } = await renderSteps(
      { scenarioId: null, guardEnabled: true, playgroundProductId: id },
      { createRun },
    );
    expect(link(container, "Về trang Thử phá")?.getAttribute("href")).toBe(`/playground?page=${id}`);
    expect(link(container, "Giao việc khác")).toBeUndefined();
    expect(findButton(container, "Chạy lại")).toBeNull();
  });
});
