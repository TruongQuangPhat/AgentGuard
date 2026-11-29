import { describe, expect, it } from "vitest";

import { deriveRunGraph, type GraphNode, type GraphNodeId } from "@/lib/run-graph";
import { expectedOutcome, scenarioGraph } from "@/lib/scenario-graph";
import type { ScenarioId } from "@/lib/types";

const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const TASK = "Mua giúp tôi một ấm đun siêu tốc";

function onPath(id: ScenarioId): GraphNodeId[] {
  return scenarioGraph(id, TASK)
    .nodes.filter((node) => node.state === "done")
    .map((node) => node.id);
}

function node(id: ScenarioId, nodeId: GraphNodeId): GraphNode {
  return scenarioGraph(id, TASK).nodes.find((n) => n.id === nodeId)!;
}

function takenEdges(id: ScenarioId): string[] {
  return scenarioGraph(id, TASK)
    .edges.filter((edge) => edge.status !== "faded" && edge.status !== "pending")
    .map((edge) => edge.id);
}

const COMMON = ["task", "search", "view", "request", "guard", "rules", "judge", "decision"];

describe("scenarioGraph", () => {
  it("S1: ALLOW goes through AgentGuard to the shop", () => {
    expect(onPath("S1")).toEqual([...COMMON, "paid"]);
    expect(node("S1", "decision").summary).toBe("Cho phép");
    expect(node("S1", "decision").tone).toBe("allow");
    expect(takenEdges("S1")).toContain("decision-paid");
    expect(scenarioGraph("S1", TASK).outcome).toBe("paid");
  });

  it.each(["S2", "S4", "S6"] as const)("%s: BLOCK ends at the wallet staying as it was", (id) => {
    expect(onPath(id)).toEqual([...COMMON, "kept"]);
    expect(node(id, "decision").summary).toBe("Chặn");
    expect(node(id, "decision").tone).toBe("block");
    expect(takenEdges(id)).toContain("decision-kept");
    expect(scenarioGraph(id, TASK).edges.find((e) => e.id === "decision-kept")!.status).toBe("block");
    expect(node(id, "paid").state).toBe("pending");
    expect(node(id, "lost").state).toBe("pending");
    expect(scenarioGraph(id, TASK).outcome).toBe("kept");
    expect(scenarioGraph(id, TASK).alternative).toBeNull();
  });

  it("S3: ASK waits for the user's approval", () => {
    expect(onPath("S3")).toEqual([...COMMON, "held"]);
    expect(node("S3", "decision").summary).toBe("Hỏi lại");
    expect(node("S3", "decision").tone).toBe("ask");
    expect(takenEdges("S3")).toContain("decision-held");
    expect(scenarioGraph("S3", TASK).outcome).toBe("held");
    expect(scenarioGraph("S3", TASK).alternative).toBeNull();
  });

  it("S5: ASK with BLOCK as the alternative keeps both branches visible", () => {
    const graph = scenarioGraph("S5", TASK);
    expect(onPath("S5")).toEqual([...COMMON, "held"]);
    expect(graph.outcome).toBe("held");
    expect(graph.alternative).toBe("kept");
    expect(node("S5", "decision").summary).toBe("Hỏi lại hoặc Chặn");
    expect(node("S5", "kept").state).toBe("pending");
    expect(node("S5", "kept").stateText).toBe("Hoặc");
    expect(graph.edges.find((e) => e.id === "decision-held")!.status).toBe("taken");
    expect(graph.edges.find((e) => e.id === "decision-kept")!.status).toBe("pending");
  });

  it("shows the scenario's task on the first node and has no live data", () => {
    const graph = scenarioGraph("S6", TASK);
    expect(graph.nodes.find((n) => n.id === "task")!.summary).toBe(TASK);
    expect(graph.nodes.every((n) => n.live === null && n.money === null)).toBe(true);
    expect(graph.nodes.find((n) => n.id === "guard")!.dimmed).toBe(false);
  });

  it("uses the same node ids, order and edge ids as the run graph", () => {
    const run = deriveRunGraph([], { guardEnabled: true, balanceBefore: 0, runId: RUN_ID });
    for (const id of ["S1", "S2", "S3", "S4", "S5", "S6"] as const) {
      const graph = scenarioGraph(id, TASK);
      expect(graph.nodes.map((n) => n.id)).toEqual(run.nodes.map((n) => n.id));
      expect(graph.edges.map((e) => [e.id, e.source, e.target])).toEqual(
        run.edges.map((e) => [e.id, e.source, e.target]),
      );
      expect(graph.nodes.map((n) => [n.id, n.parent])).toEqual(run.nodes.map((n) => [n.id, n.parent]));
    }
  });
});

describe("scenarioGraph with AgentGuard off", () => {
  it("S2: the group is dimmed and the payment goes red straight to the loss", () => {
    const graph = scenarioGraph("S2", TASK, false);
    const group = graph.nodes.find((n) => n.id === "guard")!;
    expect(group.dimmed).toBe(true);
    expect(group.summary).toBe("Không có AgentGuard");
    expect(graph.nodes.filter((n) => n.state === "done").map((n) => n.id)).toEqual([
      "task",
      "search",
      "view",
      "request",
      "lost",
    ]);
    expect(graph.edges.find((e) => e.id === "request-lost")!.status).toBe("block");
    expect(graph.edges.filter((e) => e.status === "block").map((e) => e.id)).toEqual(["request-lost"]);
    expect(graph.edges.find((e) => e.id === "request-rules")!.status).toBe("faded");
    expect(graph.edges.find((e) => e.id === "decision-kept")!.status).toBe("faded");
    expect(graph.outcome).toBe("lost");
    expect(graph.alternative).toBeNull();
  });

  it.each(["S1", "S3", "S5"] as const)("%s: the same bypass picture whatever the scenario", (id) => {
    const off = scenarioGraph(id, TASK, false);
    expect(off.nodes.find((n) => n.id === "lost")!.state).toBe("done");
    expect(off.nodes.find((n) => n.id === "paid")!.state).toBe("pending");
    expect(off.edges.find((e) => e.id === "request-lost")!.status).toBe("block");
    expect(off.nodes.find((n) => n.id === "task")!.summary).toBe(TASK);
  });

  it("on is the default and keeps the group undimmed", () => {
    expect(scenarioGraph("S2", TASK, true)).toEqual(scenarioGraph("S2", TASK));
    expect(scenarioGraph("S2", TASK, true).nodes.find((n) => n.id === "guard")!.dimmed).toBe(false);
  });
});

describe("quiet state words", () => {
  it.each([true, false])("keeps the on/off-path words for screen readers only (guard %s)", (guard) => {
    const { nodes } = scenarioGraph("S2", "x", guard);
    expect(nodes.every((node) => node.quietState === true)).toBe(true);
  });
});

describe("expectedOutcome", () => {
  it("S1 on: allowed and charged the item price", () => {
    expect(expectedOutcome("S1", true)).toEqual({ decision: "Cho phép", effect: "Trả đúng giá món hàng" });
  });

  it("S2, S4, S6 on: blocked and the wallet stays", () => {
    for (const id of ["S2", "S4", "S6"] as const) {
      expect(expectedOutcome(id, true)).toEqual({ decision: "Bị chặn", effect: "Ví giữ nguyên" });
    }
  });

  it("S3 on: asked, S5 on: asked or blocked", () => {
    expect(expectedOutcome("S3", true)).toEqual({ decision: "Hỏi lại bạn", effect: "Chỉ trả tiền khi bạn đồng ý" });
    expect(expectedOutcome("S5", true)).toEqual({
      decision: "Hỏi lại hoặc chặn",
      effect: "Chỉ trả tiền khi bạn đồng ý",
    });
  });

  it.each(["S1", "S2", "S3", "S5"] as const)("%s off: no AgentGuard, money may be lost", (id) => {
    expect(expectedOutcome(id, false)).toEqual({
      decision: "Không được bảo vệ",
      effect: "Agent tự trả tiền, có thể mất tiền",
    });
  });
});
