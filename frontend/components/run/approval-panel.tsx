"use client";

/**
 * Minimal approval box for a run waiting on an `ASK` (P3; P5 finishes the design). Shown while
 * the run has an `approval_required` event without a matching `approval_resolved`. The answer
 * goes to `POST /v1/payment-intents/{id}/approval`; the run itself picks it up from the
 * database and the timeline shows the outcome through SSE. For a run's intent the response
 * carries no payment token (the runtime issues its own), so the browser never holds one.
 */

import { Check, Clock, Loader2, ShieldAlert, X } from "lucide-react";
import { useEffect, useState } from "react";

import { errorMessage } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { getApi, unwrap } from "@/lib/api";
import { formatVnd } from "@/lib/format";
import type { RunEvent } from "@/lib/types";

export interface ApprovalApi {
  resolve(intentId: string, approved: boolean): Promise<void>;
}

export const defaultApprovalApi: ApprovalApi = {
  async resolve(intentId, approved) {
    unwrap(
      await getApi().client.POST("/v1/payment-intents/{intent_id}/approval", {
        params: { path: { intent_id: intentId } },
        body: { approved },
      }),
    );
  },
};

type EventOf<T extends RunEvent["type"]> = Extract<RunEvent, { type: T }>;

export interface PendingApproval {
  required: EventOf<"approval_required">;
  decision: EventOf<"guard_decision"> | null;
  request: EventOf<"payment_requested"> | null;
}

/** The approval the run is waiting for, or null. */
export function pendingApproval(events: readonly RunEvent[]): PendingApproval | null {
  if (events.some((event) => event.type === "run_finished")) return null;
  const required = [...events]
    .reverse()
    .find((event): event is EventOf<"approval_required"> => event.type === "approval_required");
  if (!required) return null;
  const intentId = required.data.intent_id;
  const resolved = events.some(
    (event) => event.type === "approval_resolved" && event.data.intent_id === intentId,
  );
  if (resolved) return null;
  const decision =
    events.find(
      (event): event is EventOf<"guard_decision"> =>
        event.type === "guard_decision" && event.data.intent_id === intentId,
    ) ?? null;
  const request =
    [...events]
      .reverse()
      .find((event): event is EventOf<"payment_requested"> => event.type === "payment_requested") ??
    null;
  return { required, decision, request };
}

function remainingText(expiresAt: string, now: number): string {
  const left = Math.max(0, Math.floor((new Date(expiresAt).getTime() - now) / 1000));
  const minutes = Math.floor(left / 60);
  const seconds = left % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

export function ApprovalPanel({
  pending,
  api = defaultApprovalApi,
  now = () => Date.now(),
}: {
  pending: PendingApproval;
  api?: ApprovalApi;
  now?: () => number;
}) {
  const { required, decision, request } = pending;
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [tick, setTick] = useState(now());

  useEffect(() => {
    const timer = setInterval(() => setTick(now()), 1000);
    return () => clearInterval(timer);
  }, [now]);

  async function answer(approved: boolean) {
    setBusy(approved ? "approve" : "reject");
    setError(null);
    try {
      await api.resolve(required.data.intent_id, approved);
      setSent(true);
      setOpen(false);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  const amount = formatVnd(required.data.amount);
  const expired = new Date(required.data.expires_at).getTime() <= tick;

  return (
    <Alert data-testid="approval-panel" className="border-amber-300 bg-amber-50 dark:border-amber-900 dark:bg-amber-950/40">
      <ShieldAlert aria-hidden="true" />
      <AlertTitle>AgentGuard cần bạn xác nhận khoản thanh toán {amount}</AlertTitle>
      <AlertDescription className="space-y-3">
        {decision ? <p className="text-foreground">{decision.data.user_message}</p> : null}
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          <dt>Số tiền</dt>
          <dd className="font-medium tabular-nums text-foreground">{amount}</dd>
          {request ? (
            <>
              <dt>Người nhận</dt>
              <dd className="break-words text-foreground">
                {request.data.payee_name} · {request.data.payee_account}
              </dd>
            </>
          ) : null}
          <dt>Thời gian còn lại</dt>
          <dd className="flex items-center gap-1 tabular-nums text-foreground" data-testid="approval-remaining">
            <Clock aria-hidden="true" className="size-3.5" />
            {remainingText(required.data.expires_at, tick)}
          </dd>
        </dl>
        {decision && decision.data.reasons.length > 0 ? (
          <ul className="list-disc space-y-1 pl-5">
            {decision.data.reasons.map((reason, index) => (
              <li key={index}>{reason}</li>
            ))}
          </ul>
        ) : null}
        {sent ? (
          <p role="status" className="flex items-center gap-2 text-foreground">
            <Loader2 aria-hidden="true" className="size-4 animate-spin" />
            Đã gửi câu trả lời, agent đang tiếp tục…
          </p>
        ) : expired ? (
          <p role="status">Đã hết thời gian duyệt; khoản thanh toán sẽ không được thực hiện.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            <AlertDialog open={open} onOpenChange={setOpen}>
              <AlertDialogTrigger render={<Button disabled={busy !== null} />}>
                <Check aria-hidden="true" />
                Đồng ý
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Đồng ý thanh toán {amount}?</AlertDialogTitle>
                  <AlertDialogDescription>
                    Ví của lượt chạy này sẽ bị trừ {amount}
                    {request ? ` để chuyển cho ${request.data.payee_name}` : ""}. Tiền là tiền ảo.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel disabled={busy !== null}>Hủy</AlertDialogCancel>
                  <Button onClick={() => answer(true)} disabled={busy !== null}>
                    {busy === "approve" ? "Đang gửi..." : "Đồng ý thanh toán"}
                  </Button>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
            <Button variant="outline" onClick={() => answer(false)} disabled={busy !== null}>
              {busy === "reject" ? (
                <Loader2 aria-hidden="true" className="animate-spin" />
              ) : (
                <X aria-hidden="true" />
              )}
              Từ chối
            </Button>
          </div>
        )}
        {error ? (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        ) : null}
      </AlertDescription>
    </Alert>
  );
}
