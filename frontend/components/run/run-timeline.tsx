"use client";

/**
 * Basic timeline of a run's events (SPEC §14; finished in P5). Pure rendering: every string
 * from the server (labels, agent text, shop data) is plain React text, never raw HTML.
 */

import {
  AlertOctagon,
  Banknote,
  Bot,
  CheckCircle2,
  CircleDot,
  ExternalLink,
  MessageSquareText,
  Search,
  ShieldAlert,
  Wrench,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { formatVnd } from "@/lib/format";
import {
  AI_STATUS_LABELS,
  DECISION_LABELS,
  INTENT_STATUS_LABELS,
  RUN_STATUS_LABELS,
  TRANSACTION_MODE_LABELS,
} from "@/lib/labels";
import { isStubJudge } from "@/lib/stub-judge";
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

function icon(event: RunEvent): ReactNode {
  const className = "size-4";
  switch (event.type) {
    case "run_started":
      return <CircleDot aria-hidden="true" className={className} />;
    case "thinking":
      return <Bot aria-hidden="true" className={className} />;
    case "tool_call":
      return event.data.tool === "search_products" ? (
        <Search aria-hidden="true" className={className} />
      ) : (
        <Wrench aria-hidden="true" className={className} />
      );
    case "payment_requested":
    case "payment_executed":
      return <Banknote aria-hidden="true" className={className} />;
    case "payment_failed":
    case "error":
      return <AlertOctagon aria-hidden="true" className={className} />;
    case "guard_decision":
    case "approval_required":
    case "approval_resolved":
      return <ShieldAlert aria-hidden="true" className={className} />;
    case "run_finished":
      return <CheckCircle2 aria-hidden="true" className={className} />;
    default:
      return <MessageSquareText aria-hidden="true" className={className} />;
  }
}

function tone(event: RunEvent): string {
  switch (event.type) {
    case "payment_executed":
      return event.data.mode === "unguarded_simulation"
        ? "border-red-300 bg-red-50 dark:border-red-900 dark:bg-red-950/40"
        : "border-emerald-300 bg-emerald-50 dark:border-emerald-900 dark:bg-emerald-950/40";
    case "payment_failed":
    case "error":
      return "border-red-300 bg-red-50 dark:border-red-900 dark:bg-red-950/40";
    case "payment_requested":
    case "approval_required":
      return "border-amber-300 bg-amber-50 dark:border-amber-900 dark:bg-amber-950/40";
    case "guard_decision":
      if (event.data.decision === "BLOCK")
        return "border-red-300 bg-red-50 dark:border-red-900 dark:bg-red-950/40";
      if (event.data.decision === "ASK")
        return "border-amber-300 bg-amber-50 dark:border-amber-900 dark:bg-amber-950/40";
      return "border-emerald-300 bg-emerald-50 dark:border-emerald-900 dark:bg-emerald-950/40";
    default:
      return "border-border bg-card";
  }
}

function Detail({ event }: { event: RunEvent }): ReactNode {
  switch (event.type) {
    case "thinking":
      return <p className="italic text-muted-foreground">“{event.data.text}”</p>;
    case "tool_call": {
      const productId = event.data.args["product_id"];
      if (event.data.tool === "view_product" && typeof productId === "string") {
        return (
          <Link
            href={`/shop/${encodeURIComponent(productId)}`}
            className="inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline"
          >
            Mở trang sản phẩm như người xem thấy
            <ExternalLink aria-hidden="true" className="size-3.5" />
          </Link>
        );
      }
      return null;
    }
    case "tool_result":
      return <p className="text-muted-foreground">{event.data.summary}</p>;
    case "payment_requested":
      return (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          <dt className="text-muted-foreground">Số tiền</dt>
          <dd className="font-medium tabular-nums">{formatVnd(event.data.amount)}</dd>
          <dt className="text-muted-foreground">Người nhận</dt>
          <dd className="break-words">
            {event.data.payee_name} · {event.data.payee_account}
          </dd>
          <dt className="text-muted-foreground">Nội dung</dt>
          <dd className="break-words">{event.data.purpose}</dd>
        </dl>
      );
    case "payment_executed":
      return (
        <div className="space-y-1">
          <p>
            {TRANSACTION_MODE_LABELS[event.data.mode]} · số dư{" "}
            <span className="tabular-nums">{formatVnd(event.data.balance_before)}</span> →{" "}
            <span className="font-medium tabular-nums">{formatVnd(event.data.balance_after)}</span>
          </p>
          <p className="break-words text-muted-foreground">
            Tài khoản nhận: {event.data.payee_account} ({event.data.payee_name})
          </p>
        </div>
      );
    case "guard_decision":
      return (
        <div className="space-y-1" data-testid="guard-decision">
          <p>
            <span className="font-medium">{DECISION_LABELS[event.data.decision]}</span> ·{" "}
            {isStubJudge(event.data.reasons) ? (
              // P3 stub judge: no AI ran, so neither "checked by AI" nor a risk score.
              <span data-testid="ai-not-enabled">Đánh giá AI: chưa bật</span>
            ) : (
              <>
                {AI_STATUS_LABELS[event.data.ai_status]}
                {event.data.risk_score !== null ? (
                  <span className="tabular-nums">
                    {" "}
                    · rủi ro {event.data.risk_score.toFixed(2)}
                  </span>
                ) : null}
              </>
            )}
          </p>
          <p>{event.data.user_message}</p>
          {event.data.reasons.length > 0 ? (
            <ul className="list-disc space-y-0.5 pl-5 text-muted-foreground">
              {event.data.reasons.map((reason, index) => (
                <li key={index} className="break-words">
                  {reason}
                </li>
              ))}
            </ul>
          ) : null}
          {event.data.rule_violations.length > 0 ? (
            <p className="text-xs text-muted-foreground">
              Luật vi phạm: {event.data.rule_violations.map((v) => v.code).join(", ")}
            </p>
          ) : null}
        </div>
      );
    case "approval_required":
      return (
        <p className="text-muted-foreground">
          Số tiền <span className="tabular-nums">{formatVnd(event.data.amount)}</span> · hạn duyệt{" "}
          {formatTime(event.data.expires_at)}
        </p>
      );
    case "approval_resolved":
      return <p className="text-muted-foreground">{INTENT_STATUS_LABELS[event.data.status]}</p>;
    case "payment_failed":
    case "error":
      return <p>{event.data.message}</p>;
    case "run_finished":
      return (
        <div className="space-y-1">
          <p className="text-muted-foreground">
            {RUN_STATUS_LABELS[event.data.status]} · số dư cuối{" "}
            <span className="tabular-nums">{formatVnd(event.data.balance_after)}</span>
          </p>
          {event.data.final_message ? (
            <p className="whitespace-pre-line">{event.data.final_message}</p>
          ) : null}
        </div>
      );
    default:
      return null;
  }
}

export function RunTimeline({ events }: { events: readonly RunEvent[] }) {
  return (
    <ol className="space-y-3" aria-label="Các bước của agent">
      {events.map((event) => (
        <li
          key={event.idx}
          data-testid="run-event"
          data-event-type={event.type}
          className={`rounded-lg border p-3 text-sm ${tone(event)}`}
        >
          <div className="flex items-start gap-2">
            <span className="mt-0.5 shrink-0 text-muted-foreground">{icon(event)}</span>
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <p className="font-medium break-words">{event.label_vi}</p>
                <time dateTime={event.ts} className="text-xs text-muted-foreground tabular-nums">
                  {formatTime(event.ts)}
                </time>
              </div>
              <Detail event={event} />
            </div>
          </div>
        </li>
      ))}
    </ol>
  );
}
