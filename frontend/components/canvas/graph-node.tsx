"use client";

import {
  CheckCircle2,
  Circle,
  ClipboardList,
  CreditCard,
  FileText,
  Flame,
  Gavel,
  Hourglass,
  Loader2,
  Minus,
  Scale,
  Search,
  Shield,
  ShieldOff,
  Sparkles,
  Store,
  Wallet,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { cn } from "cn";
import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { useEffect, useState } from "react";

import { DECISION_STYLE } from "@/lib/decision-style";
import { formatVnd } from "@/lib/format";
import {
  GROUP_ID,
  TONE_TEXT,
  type GraphNode,
  type GraphNodeId,
  type NodeMoney,
  type NodeState,
  type NodeTone,
  type Orientation,
  type Side,
} from "@/lib/run-graph";

export interface GraphNodeData extends Record<string, unknown> {
  node: GraphNode;
  selected: boolean;
  reduced: boolean;
  orientation: Orientation;
}

export type RfGraphNode = Node<GraphNodeData, "step" | "guard">;

const COUNT_DOWN_MS = 900;

// Secondary node text: 11.2 px on small screens, 13.6 px from lg, so it reads at ≥ 12 px once the
// wide canvas is fitted (D169).
const SMALL_TEXT = "text-[0.7rem] lg:text-[0.85rem]";

const NODE_ICONS: Record<Exclude<GraphNodeId, typeof GROUP_ID>, LucideIcon> = {
  task: ClipboardList,
  search: Search,
  view: FileText,
  request: CreditCard,
  rules: Scale,
  judge: Sparkles,
  decision: Gavel,
  paid: Store,
  held: Hourglass,
  kept: Wallet,
  lost: Flame,
};

// State is always spelled out as text next to the icon; colour only reinforces it.
const STATE_ICON: Record<NodeState, { icon: LucideIcon; className: string }> = {
  pending: { icon: Circle, className: "text-muted-foreground" },
  active: { icon: Loader2, className: "text-foreground" },
  done: { icon: CheckCircle2, className: "text-emerald-700 dark:text-emerald-300" },
  failed: { icon: XCircle, className: "text-destructive" },
  skipped: { icon: Minus, className: "text-muted-foreground" },
};

const TONE_SURFACE: Record<NodeTone, string> = {
  neutral: "border-border bg-background",
  allow: DECISION_STYLE.ALLOW.tone,
  ask: DECISION_STYLE.ASK.tone,
  block: DECISION_STYLE.BLOCK.tone,
};

function surface(node: GraphNode): string {
  switch (node.state) {
    case "pending":
      return "border-dashed border-border bg-background text-muted-foreground";
    case "skipped":
      return "border-dashed border-border bg-background text-muted-foreground opacity-60";
    case "active":
      return "border-foreground bg-background ring-2 ring-foreground/20";
    case "failed":
      return "border-destructive bg-background";
    case "done":
      return TONE_SURFACE[node.tone];
  }
}

const SIDES: Record<Side, Position> = {
  top: Position.Top,
  right: Position.Right,
  bottom: Position.Bottom,
  left: Position.Left,
};

const HANDLE_CLASS = "pointer-events-none! size-1! min-h-0! min-w-0! border-0! opacity-0!";

/** Every side carries a source and a target handle; an edge names the side it uses. */
function Handles() {
  return (
    <>
      {(Object.keys(SIDES) as Side[]).map((side) => (
        <span key={side}>
          <Handle
            id={`t-${side}`}
            type="target"
            position={SIDES[side]}
            isConnectable={false}
            className={HANDLE_CLASS}
          />
          <Handle
            id={`s-${side}`}
            type="source"
            position={SIDES[side]}
            isConnectable={false}
            className={HANDLE_CLASS}
          />
        </span>
      ))}
    </>
  );
}

// Counts the wallet from its balance before to the balance after once the money has moved.
function useCountedBalance(money: NodeMoney, settled: boolean, reduced: boolean): number {
  const [counted, setCounted] = useState<number | null>(null);
  useEffect(() => {
    if (reduced || !settled) return;
    let frame = 0;
    let start: number | null = null;
    const tick = (now: number) => {
      start ??= now;
      const progress = Math.min(1, (now - start) / COUNT_DOWN_MS);
      const eased = 1 - (1 - progress) ** 3;
      setCounted(Math.round(money.balanceBefore + (money.balanceAfter - money.balanceBefore) * eased));
      if (progress < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [reduced, settled, money.balanceBefore, money.balanceAfter]);

  if (!settled) return money.balanceBefore;
  return reduced ? money.balanceAfter : (counted ?? money.balanceBefore);
}

function MoneyBlock({ node, reduced }: { node: GraphNode; reduced: boolean }) {
  const money = node.money;
  const settled = node.state === "done" && (node.id === "lost" || node.id === "paid");
  const wallet = useCountedBalance(
    money ?? { amount: null, payeeName: null, payeeLast4: null, balanceBefore: 0, balanceAfter: 0 },
    money !== null && settled,
    reduced,
  );
  if (!money) return null;
  return (
    <span className={cn("mt-0.5 block space-y-0.5 leading-tight", SMALL_TEXT)}>
      {/* The outcome sentence already names the amount and the payee; the account is in the details. */}
      {!node.live && (money.amount !== null || money.payeeName !== null) ? (
        <span className="block truncate">
          {money.amount !== null ? (
            <span className="font-semibold tabular-nums">{formatVnd(money.amount)}</span>
          ) : null}
          {money.amount !== null && money.payeeName !== null ? " · " : null}
          {money.payeeName !== null ? `${money.payeeName} ••••${money.payeeLast4}` : null}
        </span>
      ) : null}
      <span className="block tabular-nums">
        Ví {formatVnd(money.balanceBefore)} → {formatVnd(wallet)}
      </span>
    </span>
  );
}

/** One step of the run: icon, label, state in words, a one-line summary and the money for outcomes. */
export function StepNode({ data }: NodeProps<RfGraphNode>) {
  const { node, selected, reduced } = data;
  const Icon = node.id === "decision" && node.state === "done" && node.tone !== "neutral"
    ? DECISION_STYLE[node.tone === "block" ? "BLOCK" : node.tone === "ask" ? "ASK" : "ALLOW"].icon
    : NODE_ICONS[node.id as Exclude<GraphNodeId, typeof GROUP_ID>];
  const state = STATE_ICON[node.state];
  const StateIcon = state.icon;
  const reached = node.state === "done" || node.state === "failed" || node.state === "active";

  return (
    <>
      <Handles />
      <button
        type="button"
        data-testid={`graph-node-${node.id}`}
        data-state={node.state}
        aria-pressed={selected}
        aria-label={`${node.label} — ${node.stateText}`}
        className={cn(
          "nodrag nopan flex h-full w-full cursor-pointer flex-col overflow-hidden rounded-lg border-2 p-2 text-left text-xs whitespace-normal lg:text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring",
          surface(node),
          selected && "ring-2 ring-primary",
        )}
      >
        <span className="flex items-center gap-1.5">
          <Icon aria-hidden="true" className={cn("size-4 shrink-0 lg:size-5", reached && TONE_TEXT[node.tone])} />
          <span className="line-clamp-2 min-w-0 flex-1 leading-tight font-medium">{node.label}</span>
        </span>
        <span
          data-testid="node-state-line"
          className={cn(
            // Wraps, so a badge that does not fit next to the state takes its own line, never cut (D170).
            "flex flex-wrap items-center gap-x-1 gap-y-0.5",
            SMALL_TEXT,
            state.className,
            // The outcome sentence already says what happened; the state stays in the aria-label.
            (node.quietState || node.live) && "sr-only",
          )}
        >
          <StateIcon
            aria-hidden="true"
            className={cn(
              "size-3 shrink-0",
              node.state === "active" && "animate-spin motion-reduce:animate-none",
            )}
          />
          {node.stateText}
          {/* On the state line, not the label line: a wide pill there squeezed the label out (D169); left-aligned when it wraps (D171). */}
          {node.badge ? (
            <span
              data-testid="node-badge"
              className="shrink-0 rounded-full border border-current/30 px-1.5 text-[0.65rem] leading-4 whitespace-nowrap text-foreground lg:text-xs"
            >
              {node.badge}
            </span>
          ) : null}
        </span>
        {/* A flex item cannot be line-clamped, so the clamped text sits inside a wrapper. */}
        {node.live ? (
          <span className="mt-0.5 block shrink-0">
            <span
              aria-live="polite"
              className={cn(
                "line-clamp-2 leading-tight font-medium break-words",
                SMALL_TEXT,
                TONE_TEXT[node.tone],
              )}
            >
              {node.live}
            </span>
          </span>
        ) : node.summary ? (
          <span className="mt-0.5 block shrink-0">
            <span className={cn("line-clamp-1 leading-tight break-words", SMALL_TEXT)}>{node.summary}</span>
          </span>
        ) : null}
        <MoneyBlock node={node} reduced={reduced} />
      </button>
    </>
  );
}

/** The AgentGuard frame around rules, judge and decision. Dimmed when the run has no guard. */
export function GuardGroupNode({ data }: NodeProps<RfGraphNode>) {
  const { node } = data;
  const Icon = node.dimmed ? ShieldOff : Shield;
  return (
    <div
      data-testid="graph-node-guard"
      data-dimmed={node.dimmed}
      className={cn(
        "h-full w-full rounded-xl border-2 border-dashed bg-muted/30 p-2",
        node.dimmed ? "border-border opacity-50" : "border-foreground/40",
      )}
    >
      <Handles />
      <span className="flex items-center gap-1.5 text-xs font-medium lg:text-sm">
        <Icon aria-hidden="true" className="size-4 shrink-0 lg:size-5" />
        <span className="truncate">{node.dimmed ? "Không có AgentGuard" : node.label}</span>
      </span>
    </div>
  );
}
