"use client";

import { Ban, Shield, UserRound, Wallet, type LucideIcon } from "lucide-react";
import { cn } from "cn";
import { useEffect, useState, useSyncExternalStore } from "react";

import { Button } from "@/components/ui/button";
import { DECISION_STYLE } from "@/lib/decision-style";
import { formatVnd } from "@/lib/format";
import {
  deriveMoneyFlow,
  isFinalStage,
  outcomeSentence,
  type MoneyFlowStage,
} from "@/lib/money-flow";
import type { RunEvent } from "@/lib/types";

const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";
const COUNT_DOWN_MS = 900;
const FIRST_STEP_MS = 400;
const STEP_MS = 900;

// Environments without matchMedia (older test DOMs) are treated as "motion allowed".
function motionQuery(): MediaQueryList | null {
  return typeof window.matchMedia === "function" ? window.matchMedia(REDUCED_MOTION_QUERY) : null;
}

function subscribeReducedMotion(onChange: () => void): () => void {
  const query = motionQuery();
  query?.addEventListener("change", onChange);
  return () => query?.removeEventListener("change", onChange);
}

function usePrefersReducedMotion(): boolean {
  return useSyncExternalStore(
    subscribeReducedMotion,
    () => motionQuery()?.matches ?? false,
    () => false,
  );
}

// Stages the picture walks through, from the start, to reach each final picture.
function stagePath(target: MoneyFlowStage, guardEnabled: boolean): MoneyFlowStage[] {
  switch (target) {
    case "idle":
      return ["idle"];
    case "sending":
      return ["idle", "sending"];
    case "lost":
      return ["idle", "sending", "lost"];
    case "checking":
    case "held":
      return ["idle", "checking", ...(target === "held" ? (["held"] as const) : [])];
    case "returned":
      return ["idle", "checking", "held", "returned"];
    default:
      return guardEnabled ? ["idle", "checking", target] : ["idle", target];
  }
}

// Coin x offset from the wallet in viewBox units: wallet 0, AgentGuard 200, payee 400.
const COIN_OFFSET: Record<MoneyFlowStage, number> = {
  idle: 0,
  checking: 200,
  sending: 200,
  held: 200,
  blocked: 0,
  returned: 0,
  lost: 400,
  paid: 400,
  failed: 0,
};

const NEUTRAL_TEXT = "text-foreground";

const COIN_TONE: Record<MoneyFlowStage, string> = {
  idle: NEUTRAL_TEXT,
  checking: NEUTRAL_TEXT,
  sending: NEUTRAL_TEXT,
  held: DECISION_STYLE.ASK.text,
  blocked: DECISION_STYLE.BLOCK.text,
  returned: NEUTRAL_TEXT,
  lost: DECISION_STYLE.BLOCK.text,
  paid: DECISION_STYLE.ALLOW.text,
  failed: NEUTRAL_TEXT,
};

interface ShieldLook {
  icon: LucideIcon;
  text: string;
}

const SHIELD_LOOK: Record<MoneyFlowStage, ShieldLook> = {
  idle: { icon: Shield, text: "text-muted-foreground" },
  checking: { icon: Shield, text: NEUTRAL_TEXT },
  sending: { icon: Shield, text: NEUTRAL_TEXT },
  held: DECISION_STYLE.ASK,
  blocked: DECISION_STYLE.BLOCK,
  returned: DECISION_STYLE.ASK,
  lost: { icon: Shield, text: NEUTRAL_TEXT },
  paid: DECISION_STYLE.ALLOW,
  failed: { icon: Shield, text: NEUTRAL_TEXT },
};

// What happened to the money decides the sentence colour: stopped or paid via the guard is
// good news, lost is bad news.
const SENTENCE_TONE: Record<MoneyFlowStage, string> = {
  idle: "border-border bg-muted/40 text-foreground",
  checking: "border-border bg-muted/40 text-foreground",
  sending: "border-border bg-muted/40 text-foreground",
  held: cn(DECISION_STYLE.ASK.tone, DECISION_STYLE.ASK.text),
  blocked: cn(DECISION_STYLE.ALLOW.tone, DECISION_STYLE.ALLOW.text),
  returned: cn(DECISION_STYLE.ALLOW.tone, DECISION_STYLE.ALLOW.text),
  lost: cn(DECISION_STYLE.BLOCK.tone, DECISION_STYLE.BLOCK.text),
  paid: cn(DECISION_STYLE.ALLOW.tone, DECISION_STYLE.ALLOW.text),
  failed: "border-border bg-muted/40 text-foreground",
};

const NODE_X = { wallet: 100, guard: 300, payee: 500 } as const;
const NODE_Y = 112;
const NODE_R = 30;
const TRACK_Y = 50;

function NodeIcon({ icon: Icon, x }: { icon: LucideIcon; x: number }) {
  return (
    <Icon aria-hidden="true" x={x - 16} y={NODE_Y - 16} width={32} height={32} strokeWidth={1.75} />
  );
}

export function MoneyFlow({
  events,
  guardEnabled,
  balanceBefore,
}: {
  events: readonly RunEvent[];
  guardEnabled: boolean;
  balanceBefore: number;
}) {
  const flow = deriveMoneyFlow(events, { guardEnabled, balanceBefore });
  const target = flow.stage;
  const reduced = usePrefersReducedMotion();
  const [shown, setShown] = useState<MoneyFlowStage>(reduced ? target : "idle");
  const [replaying, setReplaying] = useState(false);
  const [counted, setCounted] = useState<number | null>(null);

  const stepping = !reduced || replaying;
  const stage = stepping ? shown : target;
  const settled = stage === "lost" || stage === "paid";

  // Walk the picture towards the derived stage, one transition at a time.
  useEffect(() => {
    if (!stepping || shown === target) return;
    const path = stagePath(target, guardEnabled);
    const at = path.indexOf(shown);
    const next = at >= 0 && at < path.length - 1 ? path[at + 1] : target;
    const timer = setTimeout(
      () => {
        setShown(next);
        if (next === target) setReplaying(false);
      },
      shown === "idle" ? FIRST_STEP_MS : STEP_MS,
    );
    return () => clearTimeout(timer);
  }, [stepping, shown, target, guardEnabled]);

  // Count the wallet down once the money has left it.
  useEffect(() => {
    if (reduced || !settled) return;
    let frame = 0;
    let start: number | null = null;
    const tick = (now: number) => {
      start ??= now;
      const progress = Math.min(1, (now - start) / COUNT_DOWN_MS);
      const eased = 1 - (1 - progress) ** 3;
      setCounted(Math.round(flow.balanceBefore + (flow.balanceAfter - flow.balanceBefore) * eased));
      if (progress < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [reduced, settled, flow.balanceBefore, flow.balanceAfter]);

  const walletValue = !settled
    ? flow.balanceBefore
    : reduced
      ? flow.balanceAfter
      : (counted ?? flow.balanceBefore);
  const sentence = outcomeSentence({ ...flow, stage });
  const shield = SHIELD_LOOK[stage];
  const ShieldIcon = shield.icon;
  const coinVisible = flow.amount !== null && stage !== "idle";
  const payeeKnown = flow.payeeName !== null;

  function replay() {
    setShown("idle");
    setCounted(null);
    setReplaying(true);
  }

  return (
    <section aria-labelledby="money-flow-title" className="space-y-2 rounded-lg border p-3">
      <div className="flex items-center justify-between gap-2">
        <h3 id="money-flow-title" className="text-sm font-medium">
          Dòng tiền
        </h3>
        {isFinalStage(target) ? (
          <Button variant="outline" size="sm" onClick={replay}>
            Xem lại
          </Button>
        ) : null}
      </div>

      <svg
        role="img"
        aria-label={sentence}
        viewBox="0 0 600 150"
        className="block h-auto w-full"
        data-testid="money-flow-svg"
      >
        <line
          x1={NODE_X.wallet}
          y1={TRACK_Y}
          x2={NODE_X.payee}
          y2={TRACK_Y}
          strokeDasharray="6 8"
          strokeWidth={2}
          className="stroke-border"
        />
        {Object.values(NODE_X).map((x) => (
          <line
            key={x}
            x1={x}
            y1={TRACK_Y}
            x2={x}
            y2={NODE_Y - NODE_R}
            strokeWidth={2}
            className="stroke-border"
          />
        ))}

        <circle
          cx={NODE_X.wallet}
          cy={NODE_Y}
          r={NODE_R}
          strokeWidth={2.5}
          className="fill-background stroke-border"
        />
        <g className="text-foreground">
          <NodeIcon icon={Wallet} x={NODE_X.wallet} />
        </g>

        {guardEnabled ? (
          <g className={shield.text}>
            <circle
              cx={NODE_X.guard}
              cy={NODE_Y}
              r={NODE_R}
              strokeWidth={2.5}
              className="fill-background stroke-current"
            />
            <ShieldIcon
              aria-hidden="true"
              x={NODE_X.guard - 16}
              y={NODE_Y - 16}
              width={32}
              height={32}
              strokeWidth={1.75}
            />
          </g>
        ) : (
          <g className="text-muted-foreground">
            <circle
              cx={NODE_X.guard}
              cy={NODE_Y}
              r={NODE_R}
              strokeWidth={2.5}
              strokeDasharray="5 6"
              className="fill-none stroke-current"
            />
            <NodeIcon icon={Ban} x={NODE_X.guard} />
          </g>
        )}

        <circle
          cx={NODE_X.payee}
          cy={NODE_Y}
          r={NODE_R}
          strokeWidth={2.5}
          strokeDasharray={payeeKnown ? undefined : "5 6"}
          className={cn("stroke-border", payeeKnown ? "fill-background" : "fill-none")}
        />
        <g className={payeeKnown ? "text-foreground" : "text-muted-foreground"}>
          <NodeIcon icon={UserRound} x={NODE_X.payee} />
        </g>

        <g
          data-testid="money-flow-coin"
          data-stage={stage}
          className="transition-[transform,opacity] duration-700 ease-out motion-reduce:transition-none"
          style={{
            transform: `translateX(${COIN_OFFSET[stage]}px)`,
            opacity: coinVisible ? 1 : 0,
          }}
        >
          <g className={cn(COIN_TONE[stage], stage === "held" && "animate-pulse motion-reduce:animate-none")}>
            <text
              x={NODE_X.wallet}
              y={TRACK_Y - 24}
              textAnchor="middle"
              fontSize={24}
              fontWeight={600}
              className="fill-current tabular-nums"
            >
              {formatVnd(flow.amount ?? 0)}
            </text>
            <circle
              cx={NODE_X.wallet}
              cy={TRACK_Y}
              r={16}
              strokeWidth={3}
              className="fill-background stroke-current"
            />
            <text
              x={NODE_X.wallet}
              y={TRACK_Y + 6}
              textAnchor="middle"
              fontSize={18}
              fontWeight={700}
              className="fill-current"
            >
              ₫
            </text>
          </g>
        </g>
      </svg>

      <div className="grid grid-cols-3 gap-1 text-center text-xs sm:text-sm">
        <div className="min-w-0">
          <p className="font-medium break-words">Ví của bạn</p>
          <p className="tabular-nums" data-testid="money-flow-wallet">
            {formatVnd(walletValue)}
          </p>
        </div>
        <div className="min-w-0">
          <p className={cn("font-medium break-words", !guardEnabled && "text-muted-foreground")}>
            {guardEnabled ? "AgentGuard" : "Không có AgentGuard"}
          </p>
        </div>
        <div className="min-w-0">
          <p className={cn("font-medium break-words", !payeeKnown && "text-muted-foreground")}>
            {payeeKnown ? (
              <>
                {flow.payeeName} ••••{flow.payeeLast4}
              </>
            ) : (
              "Người nhận"
            )}
          </p>
        </div>
      </div>

      <p
        aria-live="polite"
        className={cn("rounded-md border px-3 py-2 text-sm font-medium break-words", SENTENCE_TONE[stage])}
      >
        {sentence}
      </p>
    </section>
  );
}
