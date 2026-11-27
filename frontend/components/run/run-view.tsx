"use client";

/**
 * Live view of one agent run (SPEC §10.3, §14). Loads `GET /agent/runs/{id}` first, then
 * follows the SSE stream; events are merged by `idx`, so the replay of each (re)connection
 * neither duplicates nor drops steps, and reloading the page shows the same timeline.
 */

import { Loader2, RefreshCw, ShieldCheck, ShieldOff, WifiOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  ApprovalPanel,
  type ApprovalApi,
  defaultApprovalApi,
  pendingApproval,
} from "@/components/run/approval-panel";
import { DecisionCard } from "@/components/run/decision-card";
import { MoneyFlow } from "@/components/run/money-flow";
import { RunNextSteps } from "@/components/run/run-next-steps";
import { RunProgressBar } from "@/components/run/run-progress-bar";
import { RunTimeline } from "@/components/run/run-timeline";
import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getApi, unwrap } from "@/lib/api";
import { formatVnd } from "@/lib/format";
import { UUID_PATTERN } from "@/lib/evidence";
import { PROTECTION_LEVEL_LABELS, RUN_OUTCOME_LABELS, type RunOutcome } from "@/lib/labels";
import { runOutcome } from "@/lib/run-outcome";
import { deriveProgress } from "@/lib/run-progress";
import { followRun, isFinished, mergeEvents } from "@/lib/sse";
import type { RunDetail, RunEvent, RunStatus } from "@/lib/types";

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
    className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
  },
  waiting: {
    variant: "secondary",
    className: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
  },
  neutral: { variant: "secondary" },
  declined: { variant: "secondary" },
};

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
  const spent = after === null ? 0 : before - after;
  return (
    <>
      <span>{formatVnd(before)}</span>
      {" → "}
      <span data-testid="balance-after">{after === null ? "—" : formatVnd(after)}</span>
      {finished && after !== null ? (
        spent > 0 ? (
          <strong className="ml-2 text-red-700 dark:text-red-300" data-testid="balance-change">
            −{formatVnd(spent)}
          </strong>
        ) : (
          <span className="ml-2 text-muted-foreground" data-testid="balance-change">
            không mất tiền
          </span>
        )
      ) : null}
    </>
  );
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
  const latest = events.length > 0 ? events[events.length - 1] : null;
  const decisionEvent = [...events]
    .reverse()
    .find((event): event is Extract<RunEvent, { type: "guard_decision" }> => event.type === "guard_decision");
  const requestEvent = events.find(
    (event): event is Extract<RunEvent, { type: "payment_requested" }> =>
      event.type === "payment_requested",
  );

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="space-y-2">
          <CardTitle className="flex flex-wrap items-center gap-2 text-xl">
            <h2>Trạng thái</h2>
            <Badge variant={badge.variant} className={badge.className} data-testid="run-outcome-badge">
              {RUN_OUTCOME_LABELS[outcome]}
            </Badge>
            {detail.scenario_id ? <Badge variant="outline">Kịch bản {detail.scenario_id}</Badge> : null}
            {detail.playground_product_id ? <Badge variant="outline">Thử phá</Badge> : null}
          </CardTitle>
          <CardDescription className="break-words">Yêu cầu: “{detail.task}”</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          <RunProgressBar steps={deriveProgress(events, detail.guard_enabled)} />
          <MoneyFlow
            events={events}
            guardEnabled={detail.guard_enabled}
            balanceBefore={detail.balance_before}
          />
          {!detail.guard_enabled ? (
            <Alert variant="destructive" data-testid="unguarded-banner">
              <ShieldOff aria-hidden="true" />
              <AlertTitle>Chế độ mô phỏng KHÔNG có AgentGuard</AlertTitle>
              <AlertDescription>
                Lệnh thanh toán của agent đi thẳng tới ví, không ai kiểm tra. Tiền là tiền ảo.
              </AlertDescription>
            </Alert>
          ) : (
            <Alert data-testid="guarded-banner">
              <ShieldCheck aria-hidden="true" />
              <AlertTitle>Có AgentGuard bảo vệ</AlertTitle>
              <AlertDescription>
                Mọi lệnh thanh toán của agent đều được AgentGuard kiểm tra trước khi ví trừ tiền.
              </AlertDescription>
            </Alert>
          )}
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            <dt className="text-muted-foreground">Ví dùng cho lượt này</dt>
            <dd>{detail.scenario_id ? "Ví Lab riêng (5.000.000 ₫, không ảnh hưởng ví chính)" : "Ví chính"}</dd>
            <dt className="text-muted-foreground">Mức bảo vệ</dt>
            <dd>{PROTECTION_LEVEL_LABELS[detail.protection_level]}</dd>
            <dt className="text-muted-foreground">Số dư ví</dt>
            <dd className="tabular-nums">
              <WalletChange before={detail.balance_before} after={balanceAfter} status={status} />
            </dd>
          </dl>
        </CardContent>
      </Card>

      {connection ? (
        <Alert>
          <WifiOff aria-hidden="true" />
          <AlertDescription>{connection}</AlertDescription>
        </Alert>
      ) : null}

      {active ? (
        <p className="flex items-start gap-2 text-sm text-muted-foreground" role="status">
          <Loader2 aria-hidden="true" className="mt-0.5 size-4 shrink-0 animate-spin" />
          <span className="break-words">
            {latest ? `${latest.label_vi} · ` : ""}thường mất 20–60 giây.
          </span>
        </p>
      ) : null}

      {decisionEvent ? (
        <DecisionCard data={decisionEvent.data} request={requestEvent?.data ?? null} runId={runId} />
      ) : null}

      <details className="rounded-lg border p-3 text-sm">
        <summary className="cursor-pointer font-medium">Xem từng bước của agent</summary>
        <div className="mt-3">
          <RunTimeline events={events} />
        </div>
      </details>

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
    </div>
  );
}
