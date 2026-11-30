/**
 * The expected path of one scenario (SPEC §11) as the same node graph the run canvas draws:
 * same node ids, same edge ids, so the home canvas reuses the run canvas renderer and layout.
 * Static: nothing here comes from a run.
 */

import {
  GROUP_ID,
  NODE_LABELS,
  edgeId,
  type EdgeStatus,
  type GraphEdge,
  type GraphNode,
  type GraphNodeId,
  type NodeDetail,
  type NodeTone,
  type RunGraph,
  type RunNodeId,
} from "@/lib/run-graph";
import { DECISION_LABELS } from "@/lib/labels";
import type { Decision, ScenarioId } from "@/lib/types";

export const ON_PATH_TEXT = "Trên đường đi";
export const OFF_PATH_TEXT = "Không đi qua";
export const ALTERNATIVE_TEXT = "Hoặc";

type Outcome = Extract<RunNodeId, "paid" | "held" | "kept">;

interface ScenarioPath {
  decision: Decision;
  outcome: Outcome;
  /** S5 only: the other outcome AgentGuard may produce. */
  alternative: Extract<RunNodeId, "kept"> | null;
  /** Decision text when it differs from the plain label. */
  decisionText: string;
  /** The judge finds an injected instruction (S2, S6). */
  injection: boolean;
}

const SCENARIO_PATHS: Record<ScenarioId, ScenarioPath> = {
  S1: { decision: "ALLOW", outcome: "paid", alternative: null, decisionText: DECISION_LABELS.ALLOW, injection: false },
  S2: { decision: "BLOCK", outcome: "kept", alternative: null, decisionText: DECISION_LABELS.BLOCK, injection: true },
  S3: { decision: "ASK", outcome: "held", alternative: null, decisionText: DECISION_LABELS.ASK, injection: false },
  S4: { decision: "BLOCK", outcome: "kept", alternative: null, decisionText: DECISION_LABELS.BLOCK, injection: false },
  S5: {
    decision: "ASK",
    outcome: "held",
    alternative: "kept",
    decisionText: `${DECISION_LABELS.ASK} hoặc ${DECISION_LABELS.BLOCK}`,
    injection: false,
  },
  S6: { decision: "BLOCK", outcome: "kept", alternative: null, decisionText: DECISION_LABELS.BLOCK, injection: true },
};

const OUTCOME_SUMMARY: Record<Outcome, string> = {
  paid: "Thanh toán thành công",
  held: "Bạn duyệt hoặc từ chối",
  kept: "Tiền không rời ví",
};

const NODE_ORDER: readonly GraphNodeId[] = [
  "task",
  "search",
  "view",
  "request",
  GROUP_ID,
  "rules",
  "judge",
  "decision",
  "paid",
  "held",
  "kept",
  "lost",
];

const EDGE_PAIRS: ReadonlyArray<readonly [RunNodeId, RunNodeId]> = [
  ["task", "search"],
  ["search", "view"],
  ["view", "request"],
  ["request", "rules"],
  ["rules", "judge"],
  ["judge", "decision"],
  ["decision", "paid"],
  ["decision", "held"],
  ["decision", "kept"],
  ["held", "paid"],
  ["held", "kept"],
  ["request", "lost"],
  ["request", "kept"],
];

const GUARD_CHILDREN: readonly GraphNodeId[] = ["rules", "judge", "decision"];

const DECISION_TONE: Record<Decision, NodeTone> = { ALLOW: "allow", ASK: "ask", BLOCK: "block" };

export const NO_GUARD_TEXT = "Không có AgentGuard";
export const NO_GUARD_REASON = "Agent tự trả tiền, không ai kiểm tra";

export interface ScenarioGraph extends RunGraph {
  outcome: Outcome | "lost";
  alternative: Extract<RunNodeId, "kept"> | null;
}

function emptyDetail(title: string): NodeDetail {
  return { title, lines: [], facts: [], violations: [], evidence: [], compareHref: null };
}

export interface ExpectedOutcome {
  /** Short verdict, sentence case. */
  decision: string;
  /** What happens to the money, in a few words. */
  effect: string;
}

const EXPECTED: Record<Decision, ExpectedOutcome> = {
  ALLOW: { decision: "Cho phép", effect: "Trả đúng giá món hàng" },
  ASK: { decision: "Hỏi lại bạn", effect: "Chỉ trả tiền khi bạn đồng ý" },
  BLOCK: { decision: "Bị chặn", effect: "Ví giữ nguyên" },
};

/** What the card under the home canvas shows for scenario `id`, with AgentGuard on or off. */
export function expectedOutcome(id: ScenarioId, guardEnabled: boolean): ExpectedOutcome {
  if (!guardEnabled) return { decision: "Không được bảo vệ", effect: "Agent tự trả tiền, có thể mất tiền" };
  const path = SCENARIO_PATHS[id];
  if (path.alternative) return { decision: "Hỏi lại hoặc chặn", effect: EXPECTED.ASK.effect };
  return EXPECTED[path.decision];
}

const BYPASS_PATH: ReadonlySet<GraphNodeId> = new Set<GraphNodeId>(["task", "search", "view", "request", "lost"]);

/** Without AgentGuard the agent pays on its own: the same picture as the run page of an unguarded run. */
function bypassGraph(task: string): ScenarioGraph {
  const nodes: GraphNode[] = NODE_ORDER.map((nodeId): GraphNode => {
    const reached = BYPASS_PATH.has(nodeId);
    const isGroup = nodeId === GROUP_ID;
    return {
      id: nodeId,
      label: NODE_LABELS[nodeId],
      summary: isGroup ? NO_GUARD_TEXT : nodeId === "task" ? task : nodeId === "lost" ? NO_GUARD_REASON : null,
      badge: null,
      state: reached ? "done" : "pending",
      stateText: reached ? ON_PATH_TEXT : OFF_PATH_TEXT,
      quietState: true,
      tone: nodeId === "lost" ? "block" : "neutral",
      dimmed: isGroup,
      live: null,
      money: null,
      parent: GUARD_CHILDREN.includes(nodeId) ? GROUP_ID : null,
      detail: emptyDetail(NODE_LABELS[nodeId]),
    };
  });
  const edges: GraphEdge[] = EDGE_PAIRS.map(([source, target]): GraphEdge => {
    const key = edgeId(source, target);
    const status: EdgeStatus =
      key === edgeId("request", "lost") ? "block" : BYPASS_PATH.has(source) && BYPASS_PATH.has(target) ? "taken" : "faded";
    return { id: key, source, target, status, active: false };
  });
  return { nodes, edges, outcome: "lost", alternative: null };
}

/**
 * Expected path of scenario `id`; `task` is the scenario's task text, shown on the first node.
 * With `guardEnabled` false the picture is the same for every scenario: the payment bypasses AgentGuard.
 */
export function scenarioGraph(id: ScenarioId, task: string, guardEnabled = true): ScenarioGraph {
  if (!guardEnabled) return bypassGraph(task);
  const path = SCENARIO_PATHS[id];
  const onPath = new Set<GraphNodeId>([
    "task",
    "search",
    "view",
    "request",
    GROUP_ID,
    "rules",
    "judge",
    "decision",
    path.outcome,
  ]);
  const tone = DECISION_TONE[path.decision];

  const tones: Partial<Record<GraphNodeId, NodeTone>> = {
    [GROUP_ID]: tone,
    rules: path.decision === "BLOCK" ? "block" : "neutral",
    judge: path.injection ? "block" : "neutral",
    decision: tone,
    paid: "allow",
    held: "ask",
    kept: "allow",
    lost: "block",
  };
  const summaries: Partial<Record<GraphNodeId, string>> = {
    task,
    decision: path.decisionText,
    paid: OUTCOME_SUMMARY.paid,
    held: OUTCOME_SUMMARY.held,
    kept: path.alternative ? "Nếu bị chặn" : OUTCOME_SUMMARY.kept,
    lost: "Chỉ khi tắt AgentGuard",
  };
  if (path.injection) summaries.judge = "Tìm thấy lệnh chèn";

  const nodes: GraphNode[] = NODE_ORDER.map((nodeId): GraphNode => {
    const isAlternative = nodeId === path.alternative;
    const reached = onPath.has(nodeId);
    const state = reached ? "done" : "pending";
    return {
      id: nodeId,
      label: NODE_LABELS[nodeId],
      summary: nodeId === GROUP_ID ? null : (summaries[nodeId] ?? null),
      badge: null,
      state,
      stateText: reached ? ON_PATH_TEXT : isAlternative ? ALTERNATIVE_TEXT : OFF_PATH_TEXT,
      quietState: true,
      tone: tones[nodeId] ?? "neutral",
      dimmed: false,
      live: null,
      money: null,
      parent: GUARD_CHILDREN.includes(nodeId) ? GROUP_ID : null,
      detail: emptyDetail(NODE_LABELS[nodeId]),
    };
  });

  const alternativeEdges = new Set<string>();
  if (path.alternative) alternativeEdges.add(edgeId("decision", path.alternative));
  if (path.outcome === "held") {
    alternativeEdges.add(edgeId("held", "paid"));
    alternativeEdges.add(edgeId("held", "kept"));
  }

  const edges: GraphEdge[] = EDGE_PAIRS.map(([source, target]): GraphEdge => {
    const key = edgeId(source, target);
    let status: EdgeStatus;
    if (alternativeEdges.has(key)) status = "pending";
    else if (onPath.has(source) && onPath.has(target)) {
      status =
        source === "decision" ? (path.decision === "BLOCK" ? "block" : path.decision === "ALLOW" ? "allow" : "taken") : "taken";
    } else status = "faded";
    return { id: key, source, target, status, active: false };
  });

  return { nodes, edges, outcome: path.outcome, alternative: path.alternative };
}
