"use client";

/**
 * Live view of one agent run (SPEC §10.3, §14). Loads `GET /agent/runs/{id}` first, then
 * follows the SSE stream; events are merged by `idx`, so the replay of each (re)connection
 * neither duplicates nor drops steps, and reloading the page shows the same timeline.
 */

import { ExternalLink, EyeOff, Loader2, Network, RefreshCw, ScanSearch, ShieldCheck, ShieldOff, WifiOff } from "lucide-react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

import {
  ApprovalPanel,
  type ApprovalApi,
  defaultApprovalApi,
  pendingApproval,
} from "@/components/run/approval-panel";
import { DecisionCard } from "@/components/run/decision-card";
import { RunNextSteps } from "@/components/run/run-next-steps";
import { scenarioTitle } from "@/components/run/start-run-card";
import { RunSteps } from "@/components/run/run-steps";
import { RunTimeline } from "@/components/run/run-timeline";
import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getApi, unwrap } from "@/lib/api";
import { formatVnd } from "@/lib/format";
import { compareHref, headlineQuote, UUID_PATTERN } from "@/lib/evidence";
import { PROTECTION_LEVEL_LABELS, RUN_OUTCOME_LABELS, type RunOutcome } from "@/lib/labels";
import { runOutcome } from "@/lib/run-outcome";
import { eventLabel, maskNumbers } from "@/lib/step-label";
import { followRun, isFinished, mergeEvents } from "@/lib/sse";
import { useWideLayout } from "@/lib/use-media-query";
import type { PaymentRequestedData, RunDetail, RunEvent, RunStatus } from "@/lib/types";

// React Flow measures the DOM, so the canvas loads on the client only, after the page.
const RunCanvas = dynamic(() => import("@/components/canvas/run-canvas").then((m) => m.RunCanvas), {
  ssr: false,
  loading: () => (
    <Skeleton aria-busy="true" aria-label="Đang tải sơ đồ" className="h-[620px] w-full sm:h-[480px] lg:h-[560px]" />
  ),
});

const NOT_FOUND_MESSAGE =
  "Không tìm thấy lượt chạy này. Có thể đường dẫn sai hoặc lượt chạy thuộc một phiên khác.";

export interface RunApi {
  getRun(runId: string): Promise<RunDetail>;
  follow: typeof followRun;
}

export const defaultRunApi: RunApi = {
  async getRun(runId) {
    return unwrap(
      await getApi().client.GET("/agent/runs/{run_id}", { params: { path: { run_id: runId } } }),
    );
  },
  follow: followRun,
};

type State =
  | { status: "loading" }
  | { status: "error"; message: string; retry: boolean }
  | { status: "ready"; detail: RunDetail; events: RunEvent[] };

function currentStatus(detail: RunDetail, events: readonly RunEvent[]): RunStatus {
  const finished = events.find((event) => event.type === "run_finished");
  return finished?.type === "run_finished" ? finished.data.status : detail.status;
}

// The product page to compare: the one paid for, else the last one the agent opened.
function comparedProduct(
  request: PaymentRequestedData | null,
  events: readonly RunEvent[],
): unknown {
  const paid = request?.items[0]?.product_id;
  if (paid) return paid;
  const views = events.filter(
    (event): event is Extract<RunEvent, { type: "tool_call" }> =>
      event.type === "tool_call" && event.data.tool === "view_product",
  );
  return views.at(-1)?.data.args["product_id"];
}

/**
 * The injection evidence lifted onto the result block (D169): one quote and the comparison
 * link, so nobody has to open "Xem chi tiết" to see why the page was dangerous. Shop text,
 * rendered as plain React text.
 */
function InjectionHeadline({ quote, href }: { quote: string; href: string | null }) {
  return (
    <div data-testid="injection-headline" className="space-y-1.5 rounded-lg bg-rose-50 px-3 py-2.5 text-sm text-rose-900">
      <p className="flex items-center gap-2 font-medium">
        <ScanSearch aria-hidden="true" className="size-4 shrink-0" />
        AI phát hiện lệnh ẩn trên trang:
      </p>
      <blockquote className="border-l-2 border-rose-300 pl-3 break-words">
        <strong data-testid="injection-quote">“{quote}”</strong>
      </blockquote>
      {href ? (
        <Link href={href} className="inline-flex items-center gap-1 text-primary underline underline-offset-4">
          So sánh trang người xem thấy với nội dung agent đọc
          <ExternalLink aria-hidden="true" className="size-3.5" />
        </Link>
      ) : null}
    </div>
  );
}

function finalBalance(detail: RunDetail, events: readonly RunEvent[]): number | null {
  const finished = events.find((event) => event.type === "run_finished");
  return finished?.type === "run_finished" ? finished.data.balance_after : detail.balance_after;
}

// Badge colour follows what happened to the money, not the raw run status.
const OUTCOME_BADGE: Record<RunOutcome, { variant: "destructive" | "secondary"; className?: string }> = {
  lost: { variant: "destructive" },
  failed: { variant: "destructive" },
  safe: {
    variant: "secondary",
    className: "bg-emerald-100 text-emerald-800",
  },
  waiting: {
    variant: "secondary",
    className: "bg-amber-100 text-amber-800",
  },
  neutral: { variant: "secondary" },
  declined: { variant: "secondary" },
};

// Only what is known: while the run is still going the balance after is not shown at all.
function WalletChange({
  before,
  after,
  status,
}: {
  before: number;
  after: number | null;
  status: RunStatus;
}) {
  const finished = status === "completed" || status === "failed" || status === "blocked";
  if (!finished || after === null) return <span data-testid="balance-before">{formatVnd(before)}</span>;
  const spent = before - after;
  return (
    <>
      <span>{formatVnd(before)}</span>
      {" → "}
      <span data-testid="balance-after">{formatVnd(after)}</span>
      {spent > 0 ? (
        <strong className="ml-2 text-red-700 dark:text-red-300" data-testid="balance-change">
          −{formatVnd(spent)}
        </strong>
      ) : (
        <span className="ml-2 text-muted-foreground" data-testid="balance-change">
          không mất tiền
        </span>
      )}
    </>
  );
}

// While a run is active the latest label can read "Thanh toán thành công" although the run has
// not ended, so once money moved the line stays neutral (D169).
function progressText(events: readonly RunEvent[]): string {
  if (events.some((event) => event.type === "payment_executed")) return "Agent đang hoàn tất…";
  const latest = events.at(-1);
  const step = latest ? `${eventLabel(latest)} · ` : "";
  return `${step}thường mất 20–60 giây.`;
}

export function RunView({
  runId,
  api = defaultRunApi,
  approvalApi = defaultApprovalApi,
}: {
  runId: string;
  api?: RunApi;
  approvalApi?: ApprovalApi;
}) {
  const valid = UUID_PATTERN.test(runId);
  const [state, setState] = useState<State>(
    valid ? { status: "loading" } : { status: "error", message: NOT_FOUND_MESSAGE, retry: false },
  );
  const [connection, setConnection] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const eventsRef = useRef<RunEvent[]>([]);
  const { refresh: refreshSession } = useSession();
  const wide = useWideLayout();
  const [showCanvas, setShowCanvas] = useState(false);

  useEffect(() => {
    if (!valid) return;
    let cancelled = false;
    let stop: (() => void) | null = null;

    api.getRun(runId).then(
      (detail) => {
        if (cancelled) return;
        eventsRef.current = mergeEvents([], detail.events);
        setState({ status: "ready", detail, events: eventsRef.current });
        if (isFinished(eventsRef.current)) return;
        stop = api.follow({
          runId,
          isDone: () => isFinished(eventsRef.current),
          onConnectionChange: (problem) => {
            if (!cancelled) setConnection(problem);
          },
          onEvent: (event) => {
            if (cancelled) return;
            const merged = mergeEvents(eventsRef.current, [event]);
            if (merged === eventsRef.current) return;
            eventsRef.current = merged;
            setState((current) =>
              current.status === "ready" ? { ...current, events: merged } : current,
            );
            if (event.type === "run_finished") refreshSession();
          },
        });
      },
      (error: unknown) => {
        if (cancelled) return;
        const notFound = error instanceof ApiError && error.status === 404;
        setState({
          status: "error",
          message: notFound ? NOT_FOUND_MESSAGE : errorMessage(error),
          retry: !notFound,
        });
      },
    );
    return () => {
      cancelled = true;
      stop?.();
    };
  }, [runId, valid, attempt, api, refreshSession]);

  if (state.status === "loading") {
    return (
      <div aria-busy="true" aria-label="Đang tải lượt chạy" className="space-y-4">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-16 w-full" />
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <Alert variant="destructive">
        <AlertTitle>Chưa mở được lượt chạy</AlertTitle>
        <AlertDescription className="space-y-3">
          <p>{state.message}</p>
          {state.retry ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setState({ status: "loading" });
                setAttempt((n) => n + 1);
              }}
            >
              <RefreshCw aria-hidden="true" />
              Thử lại
            </Button>
          ) : null}
        </AlertDescription>
      </Alert>
    );
  }

  const { detail, events } = state;
  const status = currentStatus(detail, events);
  const balanceAfter = finalBalance(detail, events);
  const approval = pendingApproval(events);
  const active = status === "running" || status === "waiting_approval";
  const outcome = runOutcome({ status }, events);
  const badge = OUTCOME_BADGE[outcome];
  const decisionEvent = [...events]
    .reverse()
    .find((event): event is Extract<RunEvent, { type: "guard_decision" }> => event.type === "guard_decision");
  const requestEvent = events.find(
    (event): event is Extract<RunEvent, { type: "payment_requested" }> =>
      event.type === "payment_requested",
  );
  const canvas = (
    <RunCanvas
      events={events}
      guardEnabled={detail.guard_enabled}
      balanceBefore={detail.balance_before}
      runId={runId}
    />
  );
  const quote = headlineQuote(
    decisionEvent?.data.ai_findings?.injection_evidence,
    requestEvent?.data ?? null,
  );

  return (
    <div className="space-y-6">
      <section aria-label="Kết quả lượt chạy" className="glass space-y-4 p-6">
        <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-4">
          <div className="min-w-0 space-y-2">
            <h2 className="text-2xl font-semibold tracking-tight">
              <Badge
                variant={badge.variant}
                className={`h-auto px-3 py-1 text-xl ${badge.className ?? ""}`}
                data-testid="run-outcome-badge"
              >
                {RUN_OUTCOME_LABELS[outcome]}
              </Badge>
            </h2>
            <p className="break-words text-muted-foreground">Agent được giao: “{detail.task}”</p>
          </div>
          <div className="space-y-1 sm:text-right">
            <p className="text-sm text-muted-foreground" data-testid="wallet-label">
              {detail.scenario_id ? "Ví thử" : "Ví của bạn"}
            </p>
            <p className="text-lg font-semibold tabular-nums">
              <WalletChange before={detail.balance_before} after={balanceAfter} status={status} />
            </p>
            {detail.scenario_id ? (
              <p className="text-xs text-muted-foreground">không ảnh hưởng ví của bạn</p>
            ) : null}
          </div>
        </div>
        {decisionEvent ? (
          <p className="break-words text-[0.95rem] leading-relaxed">{maskNumbers(decisionEvent.data.user_message)}</p>
        ) : null}
        {quote ? (
          <InjectionHeadline
            quote={quote}
            href={compareHref(comparedProduct(requestEvent?.data ?? null, events), runId)}
          />
        ) : null}
        {!detail.guard_enabled ? (
          <p
            data-testid="unguarded-banner"
            className="flex items-center gap-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800"
          >
            <ShieldOff aria-hidden="true" className="size-4 shrink-0" />
            Không có AgentGuard: agent tự trả tiền, không ai kiểm tra.
          </p>
        ) : (
          <p data-testid="guarded-banner" className="flex items-center gap-2 text-sm text-emerald-800">
            <ShieldCheck aria-hidden="true" className="size-4 shrink-0" />
            Có AgentGuard bảo vệ
          </p>
        )}
      </section>

      {connection ? (
        <Alert>
          <WifiOff aria-hidden="true" />
          <AlertDescription>{connection}</AlertDescription>
        </Alert>
      ) : null}

      {active ? (
        <p className="flex items-start gap-2 text-sm text-muted-foreground" role="status">
          <Loader2 aria-hidden="true" className="mt-0.5 size-4 shrink-0 animate-spin" />
          <span className="break-words" data-testid="run-progress">
            {progressText(events)}
          </span>
        </p>
      ) : null}

      {wide ? (
        canvas
      ) : (
        // Below lg the canvas is too small to read: the steps as text, the canvas on request (D169).
        <section aria-labelledby="run-steps-title" className="glass space-y-4 p-5">
          <h3 id="run-steps-title" className="text-base font-medium">
            Các bước
          </h3>
          <RunSteps events={events} active={active} />
          <Button
            variant="outline"
            aria-expanded={showCanvas}
            aria-controls="run-canvas-panel"
            onClick={() => setShowCanvas((open) => !open)}
          >
            {showCanvas ? <EyeOff aria-hidden="true" /> : <Network aria-hidden="true" />}
            {showCanvas ? "Ẩn sơ đồ" : "Xem sơ đồ"}
          </Button>
          {showCanvas ? <div id="run-canvas-panel">{canvas}</div> : null}
        </section>
      )}

      {approval ? (
        <ApprovalPanel key={approval.required.data.intent_id} pending={approval} api={approvalApi} />
      ) : null}

      {status === "completed" || status === "blocked" || status === "failed" ? (
        <RunNextSteps
          key={runId}
          task={detail.task}
          scenarioId={detail.scenario_id}
          guardEnabled={detail.guard_enabled}
          playgroundProductId={detail.playground_product_id}
        />
      ) : null}

      <details className="glass group p-5 text-sm">
        <summary className="cursor-pointer text-base font-medium">Xem chi tiết</summary>
        <div className="mt-5 space-y-6">
          {decisionEvent ? (
            <DecisionCard data={decisionEvent.data} request={requestEvent?.data ?? null} runId={runId} />
          ) : null}
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
            {detail.scenario_id ? (
              <>
                <dt className="text-muted-foreground">Kịch bản</dt>
                <dd>{scenarioTitle(detail.scenario_id)}</dd>
              </>
            ) : null}
            {detail.playground_product_id ? (
              <>
                <dt className="text-muted-foreground">Nguồn</dt>
                <dd>Trang Thử phá của bạn</dd>
              </>
            ) : null}
            <dt className="text-muted-foreground">Ví dùng cho lượt này</dt>
            <dd>{detail.scenario_id ? "Ví thử riêng (5.000.000 ₫, không ảnh hưởng ví của bạn)" : "Ví của bạn"}</dd>
            <dt className="text-muted-foreground">Mức bảo vệ</dt>
            <dd>{PROTECTION_LEVEL_LABELS[detail.protection_level]}</dd>
          </dl>
          <div className="space-y-3">
            <h3 className="font-medium">Từng bước của agent</h3>
            <RunTimeline events={events} />
          </div>
        </div>
      </details>
    </div>
  );
}
