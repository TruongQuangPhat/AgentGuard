"use client";

/**
 * The run's steps as one short line each (D169): what replaces the canvas below lg. The full
 * timeline, with the agent's notes and payment details, stays under "Xem chi tiết".
 */

import { cn } from "cn";

import { DECISION_STYLE } from "@/lib/decision-style";
import { DECISION_LABELS } from "@/lib/labels";
import { stepLabel } from "@/lib/step-label";
import type { RunEvent } from "@/lib/types";

const timeFormat = new Intl.DateTimeFormat("vi-VN", {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  timeZone: "Asia/Ho_Chi_Minh",
});

function formatTime(ts: string): string {
  const date = new Date(ts);
  return Number.isNaN(date.getTime()) ? "" : timeFormat.format(date);
}

// The agent's own notes are long and add no step; they stay in the full timeline.
const HIDDEN: ReadonlySet<RunEvent["type"]> = new Set<RunEvent["type"]>(["thinking"]);

function tone(event: RunEvent): string {
  if (event.type === "guard_decision") return DECISION_STYLE[event.data.decision].text;
  if (event.type === "payment_executed" && event.data.mode === "unguarded_simulation") return "text-rose-700";
  if (event.type === "payment_failed" || event.type === "error") return "text-rose-700";
  return "";
}

export function RunSteps({ events, active }: { events: readonly RunEvent[]; active: boolean }) {
  const shown = events.filter((event) => !HIDDEN.has(event.type));
  return (
    <ol data-testid="run-steps" aria-label="Các bước của lượt chạy" className="space-y-2 text-sm">
      {shown.map((event, index) => {
        const current = active && index === shown.length - 1;
        return (
          <li
            key={event.idx}
            data-testid="run-step"
            aria-current={current ? "step" : undefined}
            className="flex items-baseline gap-3 border-l-2 border-border pl-3"
          >
            <span className={cn("min-w-0 flex-1 break-words", tone(event), current && "font-medium")}>
              {stepLabel(event.type, event.label_vi)}
              {event.type === "guard_decision" ? ` · ${DECISION_LABELS[event.data.decision]}` : ""}
            </span>
            <time dateTime={event.ts} className="shrink-0 text-xs text-muted-foreground tabular-nums">
              {formatTime(event.ts)}
            </time>
          </li>
        );
      })}
    </ol>
  );
}
