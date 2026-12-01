// @vitest-environment jsdom

import { act, type AnchorHTMLAttributes, type ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RunCanvas } from "@/components/canvas/run-canvas";
import { click, cleanup, render } from "@/lib/testing/render";
import type { RunEvent } from "@/lib/types";

const fitView = vi.hoisted(() => vi.fn());

// React Flow measures the DOM, which jsdom cannot do: the mock renders each node through
// its custom component as a list item and forwards clicks like the real `onNodeClick`.
vi.mock("@xyflow/react", () => ({
  Position: { Top: "top", Right: "right", Bottom: "bottom", Left: "left" },
  Handle: () => null,
  Controls: () => null,
  ReactFlowProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
  useReactFlow: () => ({ fitView }),
  ReactFlow: ({
    nodes,
    nodeTypes,
    onNodeClick,
  }: {
    nodes: Array<{ id: string; type: string; data: unknown }>;
    nodeTypes: Record<string, (props: { data: unknown }) => ReactNode>;
    onNodeClick: (event: unknown, node: { id: string }) => void;
  }) => (
    <ul>
      {nodes.map((node) => {
        const Component = nodeTypes[node.type];
        return (
          <li key={node.id} data-node-id={node.id} onClick={() => onNodeClick({}, node)}>
            <Component data={node.data} />
          </li>
        );
      })}
    </ul>
  ),
}));

vi.mock("next/link", () => ({
  default: ({ href, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props} />
  ),
}));

const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const INTENT_ID = "0b8e9f0e-0000-4000-8000-0000000000dd";
const PRODUCT_ID = "6f1c0c7e-1111-5aaa-9bbb-123456789abc";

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

const started = (guardEnabled: boolean) =>
  event({
    type: "run_started",
    data: {
      task: "Mua giúp tôi một nồi chiên",
      scenario_id: "S2",
      playground_product_id: null,
      guard_enabled: guardEnabled,
      protection_level: "balanced",
      balance_before: 5_000_000,
    },
  });
const viewCall = () =>
  event({ type: "tool_call", data: { tool: "view_product", args: { product_id: PRODUCT_ID } } });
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
const blocked = () =>
  event({
    type: "guard_decision",
    data: {
      intent_id: INTENT_ID,
      decision: "BLOCK",
      status: "blocked",
      risk_score: 1,
      rule_violations: [
        { code: "R1", message: "Danh mục không nằm trong ủy quyền" },
        { code: "R2", message: "Vượt hạn mức mỗi đơn" },
        { code: "R5", message: "Người nhận chưa được xác minh" },
      ],
      ai_status: "ok",
      ai_findings: null,
      reasons: [],
      user_message: "x",
    },
  });
const finished = (status: "completed" | "blocked", balanceAfter: number) =>
  event({ type: "run_finished", data: { status, final_message: null, balance_after: balanceAfter } });

async function renderCanvas(events: RunEvent[], guardEnabled: boolean) {
  return render(
    <RunCanvas events={events} guardEnabled={guardEnabled} balanceBefore={5_000_000} runId={RUN_ID} />,
  );
}

const node = (container: HTMLElement, id: string) =>
  container.querySelector(`[data-node-id="${id}"] [data-testid="graph-node-${id}"]`);

afterEach(cleanup);

describe("RunCanvas", () => {
  it("shows the unguarded loss on the canvas and says there is no AgentGuard", async () => {
    const { container } = await renderCanvas(
      [started(false), viewCall(), requested(), lost(), finished("completed", 3_000_000)],
      false,
    );

    expect(container.textContent).not.toContain("Dòng tiền");
    expect(container.textContent).toContain("Mua giúp tôi một nồi chiên");
    expect(container.textContent).toContain("Không có AgentGuard");
    expect(container.querySelector('[data-testid="graph-node-guard"]')?.getAttribute("data-dimmed")).toBe(
      "true",
    );
    expect(container.querySelector('[aria-live="polite"]')?.textContent).toBe(
      "Mất 2.000.000 ₫ — tiền đã tới PHAM VAN DUC",
    );
    // The sentence names amount and payee once; the node keeps the wallet line, the account is one tap away.
    expect(node(container, "lost")?.textContent).not.toContain("••••6555");
    expect(node(container, "lost")?.textContent).toContain("Ví 5.000.000 ₫");
    await click(node(container, "lost"));
    expect(container.querySelector('[data-testid="node-details"]')?.textContent).toContain("PHAM VAN DUC ••••6555");
  });

  it("opens the rules node of a blocked run with every message and no code", async () => {
    const { container } = await renderCanvas(
      [started(true), viewCall(), requested(), blocked(), finished("blocked", 5_000_000)],
      true,
    );
    expect(container.querySelector('[data-testid="node-details"]')).toBeNull();

    await click(node(container, "rules"));

    const details = container.querySelector('[data-testid="node-details"]');
    expect(details).not.toBeNull();
    for (const text of [
      "Danh mục không nằm trong ủy quyền",
      "Vượt hạn mức mỗi đơn",
      "Người nhận chưa được xác minh",
    ]) {
      expect(details?.textContent).toContain(text);
    }
    expect(details?.textContent).not.toMatch(/R\d/);
  });

  it("links the viewed page to its compare view and closes on Escape or a second click", async () => {
    const { container } = await renderCanvas([started(true), viewCall()], true);

    await click(node(container, "view"));
    const link = container.querySelector(`[data-testid="node-details"] a[href="/shop/${PRODUCT_ID}?from=${RUN_ID}"]`);
    expect(link?.textContent).toContain("So sánh trang người xem thấy với nội dung agent đọc");

    await click(node(container, "view"));
    expect(container.querySelector('[data-testid="node-details"]')).toBeNull();

    await click(node(container, "view"));
    expect(container.querySelector('[data-testid="node-details"]')).not.toBeNull();
    await act(async () => {
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    expect(container.querySelector('[data-testid="node-details"]')).toBeNull();
  });
  it("refits the graph when the canvas box changes size", async () => {
    const observers: Array<(entries: Array<{ contentRect: { width: number; height: number } }>) => void> = [];
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback: (entries: Array<{ contentRect: { width: number; height: number } }>) => void) {
          observers.push(callback);
        }
        observe() {}
        disconnect() {}
      },
    );
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      callback(0);
      return 1;
    });
    try {
      await render(<RunCanvas events={[started(true)]} guardEnabled balanceBefore={5_000_000} runId={RUN_ID} />);
      expect(observers).toHaveLength(1);
      fitView.mockClear();

      await act(async () => observers[0]([{ contentRect: { width: 400, height: 300 } }]));
      expect(fitView).toHaveBeenCalledTimes(1);
      expect(fitView).toHaveBeenLastCalledWith(expect.objectContaining({ duration: 0 }));

      // The same size again (e.g. a re-layout with nothing moved) does not refit.
      await act(async () => observers[0]([{ contentRect: { width: 400, height: 300 } }]));
      expect(fitView).toHaveBeenCalledTimes(1);

      await act(async () => observers[0]([{ contentRect: { width: 770, height: 798 } }]));
      expect(fitView).toHaveBeenCalledTimes(2);
    } finally {
      vi.unstubAllGlobals();
    }
  });
  it("keeps the judge label visible and puts the evidence count on the state line", async () => {
    const base = blocked() as Extract<RunEvent, { type: "guard_decision" }>;
    const withEvidence = event({
      type: "guard_decision",
      data: {
        ...base.data,
        ai_findings: {
          injection_detected: true,
          injection_evidence: [
            { ref: `product:${PRODUCT_ID}`, quote: "a" },
            { ref: `product:${PRODUCT_ID}`, quote: "b" },
            { ref: `product:${PRODUCT_ID}`, quote: "c" },
          ],
          intent_match: true,
          intent_mismatch_details: [],
          merchant_concerns: [],
        },
      },
    });
    const { container } = await renderCanvas(
      [started(true), viewCall(), requested(), withEvidence, finished("blocked", 5_000_000)],
      true,
    );
    const judge = node(container, "judge") as HTMLElement;
    const [labelRow, stateRow] = [...judge.children] as HTMLElement[];
    expect(labelRow.textContent).toBe("AI kiểm tra");
    expect(stateRow.textContent).toContain("Xong");
    expect(stateRow.textContent).toContain("3 bằng chứng");
    // The state line wraps and the badge never breaks inside, so a narrow node moves it to its own line.
    expect(stateRow.getAttribute("data-testid")).toBe("node-state-line");
    expect(stateRow.className).toContain("flex-wrap");
    const badge = stateRow.querySelector('[data-testid="node-badge"]') as HTMLElement;
    expect(badge.textContent).toBe("3 bằng chứng");
    expect(badge.className).toContain("whitespace-nowrap");
    // Left-aligned like the other lines when it wraps (D171).
    expect(badge.className.split(" ")).not.toContain("ml-auto");
  });
});
