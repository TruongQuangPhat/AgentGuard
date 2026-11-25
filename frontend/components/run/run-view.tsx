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
import { RunTimeline } from "@/components/run/run-timeline";
import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getApi, unwrap } from "@/lib/api";
import { formatVnd } from "@/lib/format";
import { PROTECTION_LEVEL_LABELS, RUN_STATUS_LABELS } from "@/lib/labels";
import { followRun, isFinished, mergeEvents } from "@/lib/sse";
import type { RunDetail, RunEvent, RunStatus } from "@/lib/types";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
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
  const running = status === "running" || (status === "waiting_approval" && !approval);

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="space-y-2">
          <CardTitle className="flex flex-wrap items-center gap-2 text-xl">
            <h1>Lượt chạy agent</h1>
            <Badge variant={status === "failed" ? "destructive" : "secondary"}>
              {RUN_STATUS_LABELS[status]}
            </Badge>
            {detail.scenario_id ? <Badge variant="outline">Kịch bản {detail.scenario_id}</Badge> : null}
          </CardTitle>
          <CardDescription className="break-words">Yêu cầu: “{detail.task}”</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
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
            <dt className="text-muted-foreground">Số dư trước</dt>
            <dd className="tabular-nums">{formatVnd(detail.balance_before)}</dd>
            <dt className="text-muted-foreground">Số dư sau</dt>
            <dd className="tabular-nums" data-testid="balance-after">
              {balanceAfter === null ? "—" : formatVnd(balanceAfter)}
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

      <RunTimeline events={events} />

      {approval ? (
        <ApprovalPanel key={approval.required.data.intent_id} pending={approval} api={approvalApi} />
      ) : null}

      {running ? (
        <p className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
          <Loader2 aria-hidden="true" className="size-4 animate-spin" />
          Agent đang làm việc… một lượt thường mất 20–60 giây.
        </p>
      ) : null}
    </div>
  );
}
