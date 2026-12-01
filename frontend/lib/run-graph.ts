/**
 * The run as a node graph, derived only from the run's events: which steps were reached,
 * which branch was taken, and what happened to the money. Pure data; the canvas only draws
 * it. Node positions come from the fixed `layout` table, never from the events.
 */

import { DECISION_STYLE } from "@/lib/decision-style";
import { evidenceSource, UUID_PATTERN } from "@/lib/evidence";
import { formatVnd } from "@/lib/format";
import { DECISION_LABELS } from "@/lib/labels";
import { deriveMoneyFlow, outcomeSentence, type MoneyFlow } from "@/lib/money-flow";
import { aiPlainText, type AiFindingsLike } from "@/lib/risk";
import { maskNumbers, plainSummary } from "@/lib/step-label";
import type { AiStatus, Decision, RunEvent } from "@/lib/types";

export const GROUP_ID = "guard";

export const RUN_NODE_IDS = [
  "task",
  "search",
  "view",
  "request",
  "rules",
  "judge",
  "decision",
  "paid",
  "held",
  "kept",
  "lost",
] as const;

export type RunNodeId = (typeof RUN_NODE_IDS)[number];
export type GraphNodeId = RunNodeId | typeof GROUP_ID;

export type NodeState = "pending" | "active" | "done" | "failed" | "skipped";
export type NodeTone = "neutral" | "allow" | "ask" | "block";

export const NODE_STATE_LABELS = {
  pending: "Chưa tới",
  active: "Đang chạy",
  done: "Xong",
  failed: "Lỗi",
  skipped: "Bỏ qua",
} as const satisfies Record<NodeState, string>;

export const NODE_LABELS = {
  task: "Giao việc",
  search: "Tìm hàng",
  view: "Đọc trang sản phẩm",
  request: "Yêu cầu thanh toán",
  [GROUP_ID]: "AgentGuard",
  rules: "Kiểm tra luật",
  judge: "AI kiểm tra",
  decision: "Quyết định",
  paid: "Ví → Shop",
  held: "Chờ bạn duyệt",
  kept: "Ví giữ nguyên",
  lost: "Mất tiền",
} as const satisfies Record<GraphNodeId, string>;

export interface NodeFact {
  label: string;
  value: string;
}

export interface NodeDetail {
  title: string;
  lines: string[];
  facts: NodeFact[];
  evidence: Array<{ quote: string; sourceLabel: string; href: string | null }>;
  /** Set only for a UUID product id and run id. */
  compareHref: string | null;
}

export interface NodeMoney {
  amount: number | null;
  payeeName: string | null;
  payeeLast4: string | null;
  balanceBefore: number;
  balanceAfter: number;
}

export interface GraphNode {
  id: GraphNodeId;
  label: string;
  /** One dynamic line under the label. Agent and shop text: render as React text only. */
  summary: string | null;
  /** Short pill next to the label, e.g. "2 lần", "2 bằng chứng". */
  badge: string | null;
  state: NodeState;
  stateText: string;
  /** Keep `stateText` for screen readers only (the home canvas: a pending node already looks pending). */
  quietState?: boolean;
  tone: NodeTone;
  dimmed: boolean;
  /** Outcome sentence, set on the one node where the money currently is. */
  live: string | null;
  money: NodeMoney | null;
  parent: typeof GROUP_ID | null;
  detail: NodeDetail;
}

export type EdgeStatus = "pending" | "taken" | "allow" | "block" | "faded";

export interface GraphEdge {
  id: string;
  source: GraphNodeId;
  target: GraphNodeId;
  status: EdgeStatus;
  /** Leads into the step that is running now. */
  active: boolean;
}

export interface RunGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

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

export function edgeId(source: GraphNodeId, target: GraphNodeId): string {
  return `${source}-${target}`;
}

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

export const TASK_FALLBACK = "Đang tải yêu cầu";

/** At most this many plain-language lines per node; codes never reach the screen (D166). */
const MAX_LINES = 3;

function judgeText(data: { ai_status: AiStatus; risk_score: number | null; ai_findings?: AiFindingsLike | null }): string {
  return aiPlainText(data.ai_status, data.risk_score, data.ai_findings ?? null);
}

function emptyDetail(title: string): NodeDetail {
  return { title, lines: [], facts: [], evidence: [], compareHref: null };
}

function moneyFacts(money: NodeMoney): NodeFact[] {
  const facts: NodeFact[] = [];
  if (money.amount !== null) facts.push({ label: "Số tiền", value: formatVnd(money.amount) });
  if (money.payeeName !== null) {
    facts.push({
      label: "Người nhận",
      value: `${money.payeeName} ••••${money.payeeLast4 ?? ""}`,
    });
  }
  return facts;
}

type Of<T extends RunEvent["type"]> = Extract<RunEvent, { type: T }>;

function last<T>(items: readonly T[]): T | null {
  return items.length > 0 ? items[items.length - 1] : null;
}

const isReached = (state: NodeState) => state === "active" || state === "done" || state === "failed";

export function deriveRunGraph(
  events: readonly RunEvent[],
  options: { guardEnabled: boolean; balanceBefore: number; runId: string },
): RunGraph {
  const { guardEnabled, balanceBefore, runId } = options;

  const startedEvent = events.find((e): e is Of<"run_started"> => e.type === "run_started") ?? null;
  const toolCalls = events.filter((e): e is Of<"tool_call"> => e.type === "tool_call");
  const toolResults = events.filter((e): e is Of<"tool_result"> => e.type === "tool_result");
  const searchCalls = toolCalls.filter((e) => e.data.tool === "search_products");
  const viewCalls = toolCalls.filter((e) => e.data.tool === "view_product");
  const searchSummaries = toolResults
    .filter((e) => e.data.tool === "search_products")
    .map((e) => e.data.summary);
  const viewSummaries = toolResults
    .filter((e) => e.data.tool === "view_product")
    .map((e) => plainSummary(e.data.summary));
  const requestEvent = events.find((e): e is Of<"payment_requested"> => e.type === "payment_requested") ?? null;
  const decisionEvent = last(events.filter((e): e is Of<"guard_decision"> => e.type === "guard_decision"));
  const approvalRequired = events.some((e) => e.type === "approval_required");
  const resolvedEvent = last(events.filter((e): e is Of<"approval_resolved"> => e.type === "approval_resolved"));
  const executedEvent = events.find((e): e is Of<"payment_executed"> => e.type === "payment_executed") ?? null;
  const paymentFailed = events.some((e) => e.type === "payment_failed");
  const errored = events.some((e) => e.type === "error");
  const finishedEvent = events.find((e): e is Of<"run_finished"> => e.type === "run_finished") ?? null;
  const finished = errored || finishedEvent !== null;

  // The step the run is on: the last of task / search / view / request to be touched.
  let latest: "task" | "search" | "view" | "request" = "task";
  for (const e of events) {
    if (e.type === "tool_call") {
      latest =
        e.data.tool === "search_products" ? "search" : e.data.tool === "view_product" ? "view" : "request";
    } else if (e.type === "payment_requested") latest = "request";
  }

  const flow: MoneyFlow = deriveMoneyFlow(events, { guardEnabled, balanceBefore });
  const decision: Decision | null = decisionEvent?.data.decision ?? null;
  const approved = resolvedEvent?.data.status === "approved";

  const states: Record<RunNodeId, NodeState> = {
    task: "pending",
    search: "pending",
    view: "pending",
    request: "pending",
    rules: "pending",
    judge: "pending",
    decision: "pending",
    paid: "pending",
    held: "pending",
    kept: "pending",
    lost: "pending",
  };

  if (events.length > 0) states.task = latest === "task" ? "active" : "done";
  if (searchCalls.length > 0) states.search = latest === "search" ? "active" : "done";
  if (viewCalls.length > 0) states.view = latest === "view" ? "active" : "done";
  if (requestEvent) states.request = "done";
  else if (latest === "request" && toolCalls.some((e) => e.data.tool === "request_payment")) {
    states.request = "active";
  }

  if (guardEnabled) {
    if (decisionEvent) {
      states.rules = "done";
      states.judge = decisionEvent.data.ai_status === "skipped" ? "skipped" : "done";
      states.decision = "done";
    } else if (requestEvent) {
      states.rules = "active";
    }
    if (approvalRequired) states.held = resolvedEvent ? "done" : "active";
    if (executedEvent) states.paid = "done";
    else if (decision === "ALLOW" || approved) states.paid = "active";
  } else {
    for (const id of ["rules", "judge", "decision", "paid", "held"] as const) states[id] = "skipped";
    if (executedEvent) states.lost = "done";
    else if (requestEvent) states.lost = "active";
  }

  if (flow.stage === "blocked" || flow.stage === "returned" || flow.stage === "failed") {
    states.kept = "done";
  }

  // An error or a failed payment stops whatever was running.
  if (errored || paymentFailed) {
    for (const id of RUN_NODE_IDS) if (states[id] === "active") states[id] = "failed";
    if (paymentFailed) {
      const money = guardEnabled ? "paid" : "lost";
      if (states[money] !== "done") states[money] = "failed";
    }
  }

  if (finished) {
    // A finished run leaves no step running; whatever was never reached is skipped.
    for (const id of RUN_NODE_IDS) {
      if (states[id] === "active") states[id] = finishedEvent?.data.status === "failed" ? "failed" : "done";
      else if (states[id] === "pending") states[id] = "skipped";
    }
  }

  const anyChild = (state: NodeState) => (["rules", "judge", "decision"] as const).some((id) => states[id] === state);
  const groupState: NodeState = !guardEnabled
    ? "skipped"
    : anyChild("failed")
      ? "failed"
      : anyChild("active")
        ? "active"
        : states.decision === "done"
          ? "done"
          : finished
            ? "skipped"
            : "pending";

  // Where the money is now decides which outcome node carries the sentence.
  const outcomeNode: RunNodeId | null =
    flow.stage === "paid"
      ? "paid"
      : flow.stage === "lost" || flow.stage === "sending"
        ? "lost"
        : flow.stage === "held"
          ? "held"
          : flow.stage === "blocked" || flow.stage === "returned" || flow.stage === "failed"
            ? "kept"
            : null;
  const sentence = outcomeSentence(flow);
  const money: NodeMoney = {
    amount: flow.amount,
    payeeName: flow.payeeName,
    payeeLast4: flow.payeeLast4,
    balanceBefore: flow.balanceBefore,
    balanceAfter: flow.balanceAfter,
  };

  const productId = ((): string | null => {
    const call = last(viewCalls);
    const value = call?.data.args["product_id"];
    return typeof value === "string" ? value : null;
  })();
  const compareHref =
    productId !== null && UUID_PATTERN.test(productId) && UUID_PATTERN.test(runId)
      ? `/shop/${productId}?from=${runId}`
      : null;

  const taskText = startedEvent?.data.task ?? null;
  const violations = decisionEvent?.data.rule_violations ?? [];
  const evidence = decisionEvent?.data.ai_findings?.injection_evidence ?? [];

  const summaries: Record<RunNodeId, string | null> = {
    task: taskText ?? (events.length > 0 ? TASK_FALLBACK : null),
    search: last(searchSummaries),
    view: last(viewSummaries) ?? last(viewCalls)?.label_vi ?? null,
    request: requestEvent
      ? `${formatVnd(requestEvent.data.amount)} → ${requestEvent.data.payee_name}`
      : null,
    rules: decisionEvent
      ? violations.length > 0
        ? `Vi phạm ${violations.length} luật`
        : "Không vi phạm luật nào"
      : states.rules === "active"
        ? "Đang kiểm tra"
        : null,
    judge: decisionEvent ? judgeText(decisionEvent.data) : null,
    decision: decision ? DECISION_LABELS[decision] : null,
    paid: null,
    held: resolvedEvent
      ? resolvedEvent.data.status === "approved"
        ? "Bạn đã duyệt"
        : resolvedEvent.data.status === "rejected"
          ? "Bạn đã từ chối"
          : "Hết hạn duyệt"
      : null,
    kept: null,
    lost: null,
  };
  // The sentence is the summary of the outcome node that carries it.
  if (outcomeNode && !(outcomeNode === "held" && resolvedEvent)) summaries[outcomeNode] = sentence;

  const badges: Record<RunNodeId, string | null> = {
    task: null,
    search: searchCalls.length > 1 ? `${searchCalls.length} lần` : null,
    view: viewCalls.length > 1 ? `${viewCalls.length} lần` : null,
    request: null,
    rules: null,
    judge: evidence.length > 0 ? `${evidence.length} bằng chứng` : null,
    decision: null,
    paid: null,
    held: null,
    kept: null,
    lost: null,
  };

  const tones: Record<RunNodeId, NodeTone> = {
    task: "neutral",
    search: "neutral",
    view: "neutral",
    request: "neutral",
    rules: violations.length > 0 ? "block" : "neutral",
    judge: decisionEvent?.data.ai_findings?.injection_detected ? "block" : "neutral",
    decision: decision ? (decision === "BLOCK" ? "block" : decision === "ASK" ? "ask" : "allow") : "neutral",
    paid: "allow",
    held: "ask",
    kept: flow.stage === "failed" ? "neutral" : "allow",
    lost: "block",
  };

  const details: Record<RunNodeId, NodeDetail> = {
    task: { ...emptyDetail(NODE_LABELS.task), lines: taskText ? [taskText] : [] },
    search: {
      ...emptyDetail(NODE_LABELS.search),
      lines: searchSummaries.length > 0 ? searchSummaries : searchCalls.length > 0 ? ["Agent đã tìm hàng"] : [],
      facts: searchCalls.length > 0 ? [{ label: "Số lần tìm", value: String(searchCalls.length) }] : [],
    },
    view: {
      ...emptyDetail(NODE_LABELS.view),
      lines:
        viewSummaries.length > 0
          ? viewSummaries
          : viewCalls.map((e) => e.label_vi),
      compareHref,
    },
    request: {
      ...emptyDetail(NODE_LABELS.request),
      facts: requestEvent
        ? [
            ...moneyFacts({
              amount: requestEvent.data.amount,
              payeeName: requestEvent.data.payee_name,
              payeeLast4: requestEvent.data.payee_account.slice(-4),
              balanceBefore,
              balanceAfter: balanceBefore,
            }),
            { label: "Mục đích", value: requestEvent.data.purpose },
          ]
        : [],
    },
    rules: {
      ...emptyDetail(NODE_LABELS.rules),
      lines: decisionEvent
        ? violations.length === 0
          ? ["Không vi phạm luật nào"]
          : violations.slice(0, MAX_LINES).map((v) => maskNumbers(v.message))
        : [],
    },
    judge: {
      ...emptyDetail(NODE_LABELS.judge),
      lines: decisionEvent
        ? [judgeText(decisionEvent.data)]
        : [],
      evidence: evidence.map((item) => {
        const source = evidenceSource(item.ref);
        return { quote: item.quote, sourceLabel: source.label, href: source.href };
      }),
    },
    decision: {
      ...emptyDetail(NODE_LABELS.decision),
      lines: decisionEvent
        ? [decisionEvent.data.user_message, ...decisionEvent.data.reasons.slice(0, MAX_LINES)].map(maskNumbers)
        : [],
      facts: decision ? [{ label: "Quyết định", value: DECISION_LABELS[decision] }] : [],
    },
    paid: emptyDetail(NODE_LABELS.paid),
    held: emptyDetail(NODE_LABELS.held),
    kept: emptyDetail(NODE_LABELS.kept),
    lost: emptyDetail(NODE_LABELS.lost),
  };
  for (const id of ["paid", "held", "kept", "lost"] as const) {
    if (id === outcomeNode) {
      details[id] = {
        ...details[id],
        lines: [sentence],
        facts: [
          ...moneyFacts(money),
          { label: "Ví", value: `${formatVnd(money.balanceBefore)} → ${formatVnd(money.balanceAfter)}` },
        ],
      };
    }
  }

  const nodes: GraphNode[] = NODE_ORDER.map((id): GraphNode => {
    if (id === GROUP_ID) {
      return {
        id,
        label: NODE_LABELS[GROUP_ID],
        summary: guardEnabled ? null : "Không có AgentGuard",
        badge: null,
        state: groupState,
        stateText: NODE_STATE_LABELS[groupState],
        tone: tones.decision,
        dimmed: !guardEnabled,
        live: null,
        money: null,
        parent: null,
        detail: emptyDetail(NODE_LABELS[GROUP_ID]),
      };
    }
    const state = states[id];
    return {
      id,
      label: NODE_LABELS[id],
      summary: summaries[id],
      badge: badges[id],
      state,
      stateText: NODE_STATE_LABELS[state],
      tone: tones[id],
      dimmed: false,
      live: id === outcomeNode ? sentence : null,
      money: id === outcomeNode ? money : null,
      parent: id === "rules" || id === "judge" || id === "decision" ? GROUP_ID : null,
      detail: details[id],
    };
  });

  const keptViaHeld = states.kept === "done" && approvalRequired;
  const keptViaDecision = states.kept === "done" && decisionEvent !== null && !approvalRequired;
  const keptViaRequest = states.kept === "done" && decisionEvent === null;

  function status(
    source: RunNodeId,
    target: RunNodeId,
  ): { taken: EdgeStatus | null; ruledOut: boolean } {
    switch (`${source}-${target}`) {
      case "request-rules":
        return { taken: guardEnabled && isReached(states.rules) ? "taken" : null, ruledOut: !guardEnabled };
      case "rules-judge":
      case "judge-decision":
        return { taken: guardEnabled && decisionEvent ? "taken" : null, ruledOut: !guardEnabled };
      case "decision-paid":
        return {
          taken: decision === "ALLOW" && isReached(states.paid) ? "allow" : null,
          ruledOut: !guardEnabled || decision === "BLOCK" || decision === "ASK",
        };
      case "decision-held":
        return {
          taken: decision === "ASK" && approvalRequired ? "taken" : null,
          ruledOut: !guardEnabled || decision === "ALLOW" || decision === "BLOCK",
        };
      case "decision-kept":
        return {
          taken: keptViaDecision ? (decision === "BLOCK" ? "block" : "taken") : null,
          ruledOut: !guardEnabled || decision === "ASK",
        };
      case "held-paid":
        return {
          taken: approved && isReached(states.paid) ? "allow" : null,
          ruledOut: !guardEnabled || (decision !== null && decision !== "ASK") || (resolvedEvent !== null && !approved),
        };
      case "held-kept":
        return {
          taken: keptViaHeld ? "taken" : null,
          ruledOut: !guardEnabled || (decision !== null && decision !== "ASK") || approved,
        };
      case "request-lost":
        return { taken: !guardEnabled && isReached(states.lost) ? "block" : null, ruledOut: guardEnabled };
      case "request-kept":
        return { taken: keptViaRequest ? "taken" : null, ruledOut: decisionEvent !== null };
      default:
        // The straight chain: an edge is taken once the step it leads into is reached.
        return { taken: isReached(states[target]) ? "taken" : null, ruledOut: false };
    }
  }

  const edges: GraphEdge[] = EDGE_PAIRS.map(([source, target]) => {
    const { taken, ruledOut } = status(source, target);
    const resolved: EdgeStatus = taken ?? (ruledOut || finished ? "faded" : "pending");
    return {
      id: edgeId(source, target),
      source,
      target,
      status: resolved,
      active: taken !== null && states[target] === "active",
    };
  });

  return { nodes, edges };
}

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

export type Orientation = "horizontal" | "vertical";
export type Side = "top" | "right" | "bottom" | "left";

const STEP_HEIGHT = 76;
const GROUP_PAD = 16;
const GROUP_HEAD = 32;
const GROUP_GAP = 16;
const GROUP_HEIGHT = GROUP_HEAD + 3 * STEP_HEIGHT + 2 * GROUP_GAP + GROUP_PAD;

/** Wide layout sizes (D169): bigger text from lg needs a bit more room per step. */
export const WIDE_STEP = { width: 144, height: 104 } as const;
/** Every outcome node keeps one fixed size, so the graph does not move when the money does. */
export const WIDE_OUTCOME = { width: 224, height: 104 } as const;
const WIDE_OUTCOME_GAP = 12;
const WIDE_GROUP_HEIGHT = GROUP_HEAD + 3 * WIDE_STEP.height + 2 * GROUP_GAP + GROUP_PAD;

function box(x: number, y: number, width: number, height: number): Box {
  return { x, y, width, height };
}

// Wide screens: the first four steps in a 2x2 block, the AgentGuard frame, then the four
// outcomes stacked, so the whole graph keeps a near-square shape that stays readable.
function horizontalLayout(): Record<GraphNodeId, Box> {
  const step = WIDE_STEP.width;
  const stepHeight = WIDE_STEP.height;
  const outcome = WIDE_OUTCOME.width;
  const outcomeHeight = WIDE_OUTCOME.height;
  const height = 4 * outcomeHeight + 3 * WIDE_OUTCOME_GAP;
  const mid = height / 2;
  const rowGap = 104;
  const row0 = mid - rowGap / 2 - stepHeight / 2;
  const row1 = mid + rowGap / 2 - stepHeight / 2;
  const col1 = step + 24;
  const groupX = col1 + step + 32;
  const groupY = mid - WIDE_GROUP_HEIGHT / 2;
  const childX = groupX + GROUP_PAD;
  const childY = (index: number) => groupY + GROUP_HEAD + index * (stepHeight + GROUP_GAP);
  const outcomeX = groupX + step + 2 * GROUP_PAD + 32;
  const outcomeY = (index: number) => index * (outcomeHeight + WIDE_OUTCOME_GAP);
  return {
    task: box(0, row0, step, stepHeight),
    search: box(col1, row0, step, stepHeight),
    view: box(0, row1, step, stepHeight),
    request: box(col1, row1, step, stepHeight),
    [GROUP_ID]: box(groupX, groupY, step + 2 * GROUP_PAD, WIDE_GROUP_HEIGHT),
    rules: box(childX, childY(0), step, stepHeight),
    judge: box(childX, childY(1), step, stepHeight),
    decision: box(childX, childY(2), step, stepHeight),
    paid: box(outcomeX, outcomeY(0), outcome, outcomeHeight),
    held: box(outcomeX, outcomeY(1), outcome, outcomeHeight),
    kept: box(outcomeX, outcomeY(2), outcome, outcomeHeight),
    lost: box(outcomeX, outcomeY(3), outcome, outcomeHeight),
  };
}

// Phones: one column of steps, the AgentGuard frame, then the outcomes two by two.
function verticalLayout(): Record<GraphNodeId, Box> {
  const step = 200;
  const outcome = 150;
  const outcomeHeight = 164; // narrow nodes wrap the sentence and the wallet line
  const stepX = 56;
  const pitch = STEP_HEIGHT + 20;
  const groupY = 3 * pitch + STEP_HEIGHT + GROUP_HEAD;
  const outcomeY = groupY + GROUP_HEIGHT + 36;
  const childY = (index: number) => groupY + GROUP_HEAD + index * (STEP_HEIGHT + GROUP_GAP);
  return {
    task: box(stepX, 0, step, STEP_HEIGHT),
    search: box(stepX, pitch, step, STEP_HEIGHT),
    view: box(stepX, 2 * pitch, step, STEP_HEIGHT),
    request: box(stepX, 3 * pitch, step, STEP_HEIGHT),
    [GROUP_ID]: box(stepX - GROUP_PAD, groupY, step + 2 * GROUP_PAD, GROUP_HEIGHT),
    rules: box(stepX, childY(0), step, STEP_HEIGHT),
    judge: box(stepX, childY(1), step, STEP_HEIGHT),
    decision: box(stepX, childY(2), step, STEP_HEIGHT),
    held: box(0, outcomeY, outcome, outcomeHeight),
    paid: box(162, outcomeY, outcome, outcomeHeight),
    kept: box(0, outcomeY + outcomeHeight + 16, outcome, outcomeHeight),
    lost: box(162, outcomeY + outcomeHeight + 16, outcome, outcomeHeight),
  };
}

/** Absolute box of every node (children of the AgentGuard group included), per orientation. */
export function layout(orientation: Orientation): Record<GraphNodeId, Box> {
  return orientation === "horizontal" ? horizontalLayout() : verticalLayout();
}

type Sides = { source: Side; target: Side };
const ACROSS: Sides = { source: "right", target: "left" };
const DOWN: Sides = { source: "bottom", target: "top" };
const UP: Sides = { source: "top", target: "bottom" };

// Chosen with the layout tables above: which side of each node an edge leaves and enters.
const EDGE_SIDES: Record<Orientation, Record<string, Sides>> = {
  horizontal: {
    "task-search": ACROSS,
    "search-view": DOWN,
    "view-request": ACROSS,
    "request-rules": ACROSS,
    "rules-judge": DOWN,
    "judge-decision": DOWN,
    "decision-paid": ACROSS,
    "decision-held": ACROSS,
    "decision-kept": ACROSS,
    "held-paid": UP,
    "held-kept": DOWN,
    "request-lost": ACROSS,
    "request-kept": ACROSS,
  },
  vertical: {
    "task-search": DOWN,
    "search-view": DOWN,
    "view-request": DOWN,
    "request-rules": DOWN,
    "rules-judge": DOWN,
    "judge-decision": DOWN,
    "decision-paid": DOWN,
    "decision-held": DOWN,
    "decision-kept": DOWN,
    "held-paid": ACROSS,
    "held-kept": DOWN,
    "request-lost": DOWN,
    "request-kept": DOWN,
  },
};

/** The sides an edge connects, per orientation. */
export function edgeSides(orientation: Orientation, id: string): Sides {
  return EDGE_SIDES[orientation][id];
}

/** Text colour of a tone for a reached node. */
export const TONE_TEXT = {
  neutral: "text-foreground",
  allow: DECISION_STYLE.ALLOW.text,
  ask: DECISION_STYLE.ASK.text,
  block: DECISION_STYLE.BLOCK.text,
} as const satisfies Record<NodeTone, string>;
