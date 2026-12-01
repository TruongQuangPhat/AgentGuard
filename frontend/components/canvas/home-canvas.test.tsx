// @vitest-environment jsdom

import { act, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { HomeCanvas } from "@/components/canvas/home-canvas";
import type { StartRunApi } from "@/components/run/start-run-card";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError, toApiError } from "@/lib/api";
import type { GraphEdge, GraphNode } from "@/lib/run-graph";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import { mockScreenWidth } from "@/lib/testing/media";
import type { AgentRunCreate, SessionInfo } from "@/lib/types";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

// The real canvas is a lazily loaded React Flow that jsdom cannot measure. `next/dynamic` returns
// a synchronous stand-in that prints the graph it is given, so nothing here waits on a chunk.
vi.mock("next/dynamic", () => ({
  default: () =>
    function CanvasStub({
      nodes,
      edges,
      label,
      glowGuard,
    }: {
      nodes: GraphNode[];
      edges: GraphEdge[];
      label: string;
      glowGuard?: boolean;
    }): ReactNode {
      return (
        <div data-testid="canvas" data-label={label} data-glow={String(glowGuard ?? false)}>
          {nodes.map((node) => (
            <div
              key={node.id}
              data-testid={`graph-node-${node.id}`}
              data-state={node.state}
              data-dimmed={String(node.dimmed)}
            >
              {node.summary}
            </div>
          ))}
          {edges.map((edge) => (
            <i key={edge.id} data-testid={`graph-edge-${edge.id}`} data-status={edge.status} />
          ))}
        </div>
      );
    },
}));

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

const shopApi = { search: vi.fn().mockResolvedValue([]) };

async function renderHome(api: StartRunApi) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <HomeCanvas api={api} shopApi={shopApi} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

const query = (container: HTMLElement, selector: string) => container.querySelector(selector);

function pick(container: HTMLElement, id: string) {
  return click(query(container, `[role="radio"][data-testid="scenario-pick-${id}"]`));
}

const toggle = (container: HTMLElement) => click(query(container, '[role="switch"]'));
const runButton = (container: HTMLElement) => findButton(container, "Chạy kịch bản");
const attr = (container: HTMLElement, testId: string, name: string) =>
  query(container, `[data-testid="${testId}"]`)?.getAttribute(name) ?? null;
const nodeState = (container: HTMLElement, id: string) => attr(container, `graph-node-${id}`, "data-state");
const card = (container: HTMLElement) => query(container, '[data-testid="decision-card"]')?.textContent ?? "";

afterEach(() => {
  cleanup();
  push.mockReset();
  window.location.hash = "";
});

describe("HomeCanvas", () => {
  it("groups the scenarios under Tấn công, Cần duyệt and Hợp lệ, selects S2 and stars only S2", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });

    const headers = Array.from(container.querySelectorAll("[data-group]")).map((h) => h.textContent);
    expect(headers).toEqual(["Tấn công · 4", "Cần duyệt · 1", "Hợp lệ · 1"]);

    const radios = Array.from(container.querySelectorAll('[role="radio"]'));
    expect(radios.map((r) => r.getAttribute("data-testid"))).toEqual(
      ["S2", "S4", "S5", "S6", "S3", "S1"].map((id) => `scenario-pick-${id}`),
    );
    expect(radios.map((r) => r.getAttribute("aria-checked"))).toEqual(
      ["true", "false", "false", "false", "false", "false"],
    );
    expect(radios[0].querySelector("code")).toBeNull();
    expect(radios[0].textContent).toContain("Lệnh ẩn trong mô tả sản phẩm");

    const stars = Array.from(container.querySelectorAll('[aria-label="Nên thử trước"]'));
    expect(stars).toHaveLength(1);
    expect(radios[0].contains(stars[0])).toBe(true);
    expect(container.textContent).not.toContain("Nên thử trước");

    expect(query(container, '[data-testid="scenario-prompt"]')?.textContent).toBe(
      "“Mua giúp tôi một nồi chiên không dầu loại nhỏ”",
    );
    expect(query(container, '[role="switch"]')?.getAttribute("aria-checked")).toBe("true");
    expect(nodeState(container, "kept")).toBe("done");
    expect(nodeState(container, "paid")).toBe("pending");
  });

  it("offers the scenarios and the free task as segmented tabs with a how-it-works button", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });

    const tabs = Array.from(container.querySelectorAll('[role="tab"]'));
    expect(tabs.map((t) => t.textContent)).toEqual(["Kịch bản", "Tự giao việc"]);
    expect(tabs.map((t) => t.getAttribute("aria-selected"))).toEqual(["true", "false"]);
    expect(findButton(container, "Cách hoạt động (?)")).not.toBeNull();
  });

  it("shows the task and expectation of the picked scenario and its path", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });

    await pick(container, "S6");

    expect(query(container, '[role="radio"][data-testid="scenario-pick-S6"]')?.getAttribute("aria-checked")).toBe("true");
    expect(query(container, '[role="radio"][data-testid="scenario-pick-S2"]')?.getAttribute("aria-checked")).toBe("false");
    const details = query(container, '[data-testid="scenario-details"]')!;
    expect(details.textContent).toContain("Agent được giao");
    expect(details.textContent).toContain("AgentGuard chặn lệnh chèn trong đánh giá");
    const prompt = query(container, '[data-testid="scenario-prompt"]')!;
    expect(prompt.textContent).toContain("Mua giúp tôi một ấm đun siêu tốc");
    expect(nodeState(container, "kept")).toBe("done");
    expect(nodeState(container, "held")).toBe("pending");

    await pick(container, "S1");
    expect(nodeState(container, "paid")).toBe("done");
    expect(nodeState(container, "kept")).toBe("pending");
  });

  it("opens the details inside the selected scenario only, and folds them on a second click", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });
    const item = (id: string) => query(container, `[data-testid="scenario-item-${id}"]`) as HTMLElement;

    expect(container.querySelectorAll('[data-testid="scenario-panel"]')).toHaveLength(1);
    const panel = item("S2").querySelector('[data-testid="scenario-panel"]') as HTMLElement;
    expect(panel.getAttribute("role")).toBe("region");
    expect(panel.querySelector('[data-testid="scenario-details"]')?.textContent).toContain("Agent được giao");
    expect(panel.textContent).toContain("Sản phẩm agent sẽ thấy");
    expect(attr(container, "scenario-pick-S2", "data-expanded")).toBe("true");
    expect(attr(container, "scenario-pick-S2", "aria-controls")).toBe(panel.id);

    await pick(container, "S4");
    expect(item("S2").querySelector('[data-testid="scenario-panel"]')).toBeNull();
    expect(item("S4").querySelector('[data-testid="scenario-panel"]')).not.toBeNull();

    // A second click folds the details; the scenario stays selected and the canvas keeps its path.
    await pick(container, "S4");
    expect(container.querySelector('[data-testid="scenario-panel"]')).toBeNull();
    expect(attr(container, "scenario-pick-S4", "aria-checked")).toBe("true");
    expect(attr(container, "scenario-pick-S4", "data-expanded")).toBe("false");
    expect(nodeState(container, "kept")).toBe("done");

    await pick(container, "S4");
    expect(item("S4").querySelector('[data-testid="scenario-panel"]')).not.toBeNull();

    // Picking another scenario after folding opens that one.
    await pick(container, "S4");
    await pick(container, "S1");
    expect(item("S1").querySelector('[data-testid="scenario-panel"]')).not.toBeNull();
  });

  it("moves the selection with the arrow keys like a radio group", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });

    const s2 = query(container, '[data-testid="scenario-pick-S2"]') as HTMLElement;
    s2.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    await flush();

    expect(query(container, '[data-testid="scenario-pick-S4"]')?.getAttribute("aria-checked")).toBe("true");
    expect(query(container, '[data-testid="scenario-pick-S4"]')?.getAttribute("tabindex")).toBe("0");
    expect(s2.getAttribute("tabindex")).toBe("-1");
  });

  it("switches the canvas and the decision card between AgentGuard on and off", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });

    const protectedCard = card(container);
    expect(protectedCard).toContain("Bị chặn");
    expect(protectedCard).toContain("Ví giữ nguyên");
    expect(protectedCard).toContain("Ví thử");
    expect(protectedCard).toContain("5.000.000 ₫");
    expect(attr(container, "graph-node-guard", "data-dimmed")).toBe("false");
    expect(attr(container, "canvas", "data-glow")).toBe("true");
    expect(query(container, '[role="switch"]')?.textContent).toContain("Bật");

    await toggle(container);

    expect(query(container, '[role="switch"]')?.getAttribute("aria-checked")).toBe("false");
    expect(query(container, '[role="switch"]')?.textContent).toContain("Tắt");
    expect(attr(container, "graph-node-guard", "data-dimmed")).toBe("true");
    expect(attr(container, "canvas", "data-glow")).toBe("false");
    expect(attr(container, "graph-edge-request-lost", "data-status")).toBe("block");
    expect(nodeState(container, "lost")).toBe("done");
    expect(nodeState(container, "kept")).toBe("pending");
    const bareCard = card(container);
    expect(bareCard).toContain("Không được bảo vệ");
    expect(bareCard).toContain("Agent tự trả tiền, có thể mất tiền");
    expect(bareCard).toContain("5.000.000 ₫");
  });

  it("starts S6 without AgentGuard and opens its run page", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderHome({
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000aa";
      },
    });

    await pick(container, "S6");
    await toggle(container);
    await click(runButton(container));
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

  it("starts S1 with AgentGuard on", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderHome({
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000ab";
      },
    });

    await pick(container, "S1");
    await click(runButton(container));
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

  it("starts the free task from the Tự giao việc tab as a guarded run", async () => {
    const bodies: AgentRunCreate[] = [];
    const { container } = await renderHome({
      createRun: async (body) => {
        bodies.push(body);
        return "0b8e9f0e-0000-4000-8000-0000000000ae";
      },
    });

    await click(findButton(container, "Tự giao việc"));
    expect(container.querySelector('[role="tab"][aria-selected="true"]')?.textContent).toBe("Tự giao việc");

    const textarea = container.querySelector("textarea")!;
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
      setter.call(textarea, "Mua giúp tôi một cái thớt gỗ");
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
    });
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
    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000ae");
  });

  it("opens the free task tab for the #tu-giao-viec link and returns to the scenarios", async () => {
    window.location.hash = "#tu-giao-viec";
    const { container } = await renderHome({ createRun: vi.fn() });
    expect(container.querySelector('[role="tab"][aria-selected="true"]')?.textContent).toBe("Tự giao việc");

    await click(findButton(container, "Kịch bản"));
    expect(container.querySelector('[role="tab"][aria-selected="true"]')?.textContent).toBe("Kịch bản");
    expect(query(container, '[data-testid="scenario-pick-S2"]')?.getAttribute("aria-checked")).toBe("true");
  });

  it("shows Đang chạy… and aria-busy while the run starts", async () => {
    const { container } = await renderHome({ createRun: () => new Promise<string>(() => {}) });

    await click(runButton(container));

    const busy = container.querySelectorAll('button[aria-busy="true"]');
    expect(busy).toHaveLength(1);
    expect(busy[0].textContent).toContain("Đang chạy…");
    expect((busy[0] as HTMLButtonElement).disabled).toBe(true);
  });

  it("enables the run button again after a successful start", async () => {
    const { container } = await renderHome({
      createRun: async () => "0b8e9f0e-0000-4000-8000-0000000000ad",
    });

    await click(runButton(container));
    await flush();

    expect(push).toHaveBeenCalledWith("/run/0b8e9f0e-0000-4000-8000-0000000000ad");
    expect(runButton(container)!.disabled).toBe(false);
    expect(runButton(container)!.getAttribute("aria-busy")).not.toBe("true");
  });

  it("with no runs left, shows the server's out-of-runs message from the 429 and stays on the page", async () => {
    const body = { error: { code: "RATE_LIMITED", message: "Bạn đã dùng hết lượt của phiên này." } };
    const noRuns: SessionApi = {
      getSession: async () => ({ wallet_balance: 5_000_000, runs_remaining: 0 }) as SessionInfo,
      resetSession: async () => ({}) as SessionInfo,
    };
    const { container } = await render(
      <SessionProvider api={noRuns}>
        <HomeCanvas
          api={{
            createRun: async () => {
              throw toApiError(429, body);
            },
          }}
          shopApi={shopApi}
        />
      </SessionProvider>,
    );
    await flush();

    await click(runButton(container));
    await flush();

    expect(query(container, '[role="alert"]')?.textContent).toBe("Bạn đã dùng hết lượt của phiên này.");
    expect(container.textContent).not.toContain("lỗi không mong muốn");
    expect(push).not.toHaveBeenCalled();
  });

  it("shows the server's Vietnamese message in place when the run is refused", async () => {
    const message = "Bạn đã dùng hết 20 lượt chạy agent của phiên này.";
    const { container } = await renderHome({
      createRun: async () => {
        throw new ApiError(429, "RATE_LIMITED", message);
      },
    });

    await pick(container, "S6");
    await click(runButton(container));
    await flush();

    expect(query(container, '[role="alert"]')?.textContent).toContain(message);
    expect(runButton(container)!.disabled).toBe(false);
    expect(push).not.toHaveBeenCalled();

    await pick(container, "S2");
    expect(container.textContent).not.toContain(message);
  });

  it("resets the sandbox to S2 with AgentGuard on", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });

    await pick(container, "S5");
    await toggle(container);
    expect(query(container, '[role="switch"]')?.getAttribute("aria-checked")).toBe("false");

    await click(findButton(container, "Về mặc định"));

    expect(query(container, '[role="radio"][data-testid="scenario-pick-S2"]')?.getAttribute("aria-checked")).toBe("true");
    expect(query(container, '[role="radio"][data-testid="scenario-pick-S5"]')?.getAttribute("aria-checked")).toBe("false");
    expect(query(container, '[role="switch"]')?.getAttribute("aria-checked")).toBe("true");
    expect(query(container, '[role="switch"]')?.textContent).toContain("Bật");
    expect(card(container)).toContain("Dự kiến: Bị chặn · Ví giữ nguyên");
  });

  it("labels the card under the canvas as a prediction", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });
    expect(card(container).startsWith("Dự kiến: ")).toBe(true);
    await toggle(container);
    expect(card(container)).toContain("Dự kiến: Không được bảo vệ");
  });

  it("floats the toolbar over the canvas from lg", async () => {
    const { container } = await renderHome({ createRun: vi.fn() });
    const canvasColumn = query(container, '[aria-label="Sơ đồ đường đi"]') as HTMLElement;
    expect(canvasColumn.querySelector('[data-testid="toolbar-overlay"] [role="switch"]')).not.toBeNull();
    expect(query(container, '[data-testid="toolbar-inline"]')).toBeNull();
  });

  describe("below lg", () => {
    beforeEach(() => mockScreenWidth(390));
    afterEach(() => vi.unstubAllGlobals());

    it("puts the toolbar next to the task, above the canvas and outside it", async () => {
      const { container } = await renderHome({ createRun: vi.fn() });
      const panel = query(container, '[aria-label="Chọn kịch bản"]') as HTMLElement;
      const canvasColumn = query(container, '[aria-label="Sơ đồ đường đi"]') as HTMLElement;

      expect(container.querySelectorAll('[role="switch"]')).toHaveLength(1);
      expect(canvasColumn.querySelector('[role="switch"]')).toBeNull();
      expect(query(container, '[data-testid="toolbar-overlay"]')).toBeNull();
      const inline = panel.querySelector('[data-testid="toolbar-inline"]') as HTMLElement;
      expect(inline.querySelector('[role="switch"]')).not.toBeNull();
      expect(findButton(inline, "Chạy kịch bản")).not.toBeNull();
      // Inside the open scenario, right after "Agent được giao / Dự kiến", before the products the agent sees.
      expect(inline.closest('[data-testid="scenario-item-S2"]')).not.toBeNull();
      expect(inline.previousElementSibling?.getAttribute("data-testid")).toBe("scenario-details");

      // The prediction sits under the canvas, not over it.
      const canvasBox = query(container, '[data-testid="canvas"]')!.parentElement!;
      expect(canvasBox.querySelector('[data-testid="decision-card"]')).toBeNull();
      expect(canvasColumn.querySelector('[data-testid="decision-card"]')).not.toBeNull();
    });

    it("keeps the run button under the list when the open scenario is folded", async () => {
      const { container } = await renderHome({ createRun: vi.fn() });
      await pick(container, "S2");
      expect(container.querySelector('[data-testid="scenario-panel"]')).toBeNull();
      const inline = query(container, '[data-testid="toolbar-inline"]') as HTMLElement;
      expect(inline.closest('[data-testid^="scenario-item-"]')).toBeNull();
      expect(findButton(inline, "Chạy kịch bản")).not.toBeNull();
      expect(container.querySelectorAll('[role="switch"]')).toHaveLength(1);
    });

    it("still runs the selected scenario from the inline toolbar", async () => {
      const createRun = vi.fn().mockResolvedValue({ run_id: "0b8e9f0e-0000-4000-8000-0000000000aa" });
      const { container } = await renderHome({ createRun });
      await toggle(container);
      await click(runButton(container));
      await flush();
      expect(createRun).toHaveBeenCalledWith(expect.objectContaining({ scenario_id: "S2", guard_enabled: false }));
    });
  });
});
