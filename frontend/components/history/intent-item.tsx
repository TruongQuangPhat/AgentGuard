"use client";

import { Check, Clock, FlaskConical, Loader2, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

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
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DECISION_STYLE } from "@/lib/decision-style";
import { formatVnd } from "@/lib/format";
import { DECISION_LABELS, INTENT_STATUS_LABELS } from "@/lib/labels";
import type { PaymentIntentSummary } from "@/lib/types";

const TIME_FORMAT = new Intl.DateTimeFormat("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh",
  dateStyle: "short",
  timeStyle: "short",
});

/** Below `sm` the approve/reject buttons are thumb-sized; from `sm` up they keep the default height. */
const TOUCH_TARGET = "min-h-11 sm:min-h-0";

const CLOCK_FORMAT = new Intl.DateTimeFormat("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh",
  timeStyle: "short",
});

export function formatTime(iso: string): string {
  return TIME_FORMAT.format(new Date(iso));
}

/** Hour and minute only: the day is already the heading of the group. */
function formatClock(iso: string): string {
  return CLOCK_FORMAT.format(new Date(iso));
}

/** "còn 4 phút" while the approval window is open, from the server's `expires_at`. */
export function timeLeftText(expiresAt: string, now: number): string {
  const left = new Date(expiresAt).getTime() - now;
  if (left <= 0) return "đã hết hạn";
  const minutes = Math.ceil(left / 60_000);
  return minutes <= 1 ? "còn dưới 1 phút" : `còn ${minutes} phút`;
}

export function IntentItem({
  item,
  now,
  busy,
  onResolve,
}: {
  item: PaymentIntentSummary;
  now: number;
  busy: boolean;
  /** Resolves once the answer has been handled; the item never sees the server error. */
  onResolve(item: PaymentIntentSummary, approved: boolean): Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const style = DECISION_STYLE[item.decision];
  const DecisionIcon = style.icon;
  const amount = formatVnd(item.amount);
  const merchant = item.merchant_name ?? item.merchant_slug;
  const pending = item.status === "pending_approval";

  async function confirm() {
    try {
      await onResolve(item, true);
    } finally {
      setOpen(false);
    }
  }

  return (
    <li>
      <div className="glass px-5 py-4" data-testid="intent-item">
        <div className="space-y-3 text-[0.95rem]">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <span className="min-w-0 break-words font-medium">{merchant}</span>
            <span className="font-semibold tabular-nums">{amount}</span>
            <Badge variant="outline" className={`h-auto px-2.5 py-0.5 text-sm ${style.tone} ${style.text}`}>
              <DecisionIcon aria-hidden="true" />
              {DECISION_LABELS[item.decision]}
            </Badge>
            <time dateTime={item.created_at} className="ml-auto text-sm text-muted-foreground tabular-nums">
              {formatClock(item.created_at)}
            </time>
          </div>
          {pending ? (
            <div className="flex flex-wrap items-center gap-2">
              {item.expires_at ? (
                <span className="flex items-center gap-1" data-testid="time-left">
                  <Clock aria-hidden="true" className="size-3.5" />
                  <span className="inline-block first-letter:uppercase">
                    {timeLeftText(item.expires_at, now)}
                  </span>
                </span>
              ) : null}
              <div className="ml-auto flex flex-wrap items-center gap-2">
                <AlertDialog open={open} onOpenChange={setOpen}>
                  <AlertDialogTrigger render={<Button disabled={busy} className={TOUCH_TARGET} />}>
                    <Check aria-hidden="true" />
                    Đồng ý
                  </AlertDialogTrigger>
                  <AlertDialogContent>
                    <AlertDialogHeader>
                      <AlertDialogTitle>Đồng ý thanh toán {amount}?</AlertDialogTitle>
                      <AlertDialogDescription>
                        Ví sẽ bị trừ {amount} để chuyển cho {item.payee_name}. Tiền là tiền ảo.
                      </AlertDialogDescription>
                    </AlertDialogHeader>
                    <AlertDialogFooter>
                      <AlertDialogCancel disabled={busy}>Hủy</AlertDialogCancel>
                      <Button onClick={confirm} disabled={busy}>
                        {busy ? "Đang gửi..." : "Đồng ý thanh toán"}
                      </Button>
                    </AlertDialogFooter>
                  </AlertDialogContent>
                </AlertDialog>
                <Button
                  variant="outline"
                  disabled={busy}
                  className={TOUCH_TARGET}
                  onClick={() => void onResolve(item, false)}
                >
                  {busy ? (
                    <Loader2 aria-hidden="true" className="animate-spin" />
                  ) : (
                    <X aria-hidden="true" />
                  )}
                  Từ chối
                </Button>
              </div>
            </div>
          ) : null}
          <details className="group">
            <summary className="w-fit cursor-pointer text-sm text-muted-foreground">Chi tiết</summary>
            <div className="mt-3 space-y-3 text-sm">
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
                <dt className="text-muted-foreground">Trạng thái</dt>
                <dd>{INTENT_STATUS_LABELS[item.status]}</dd>
                <dt className="text-muted-foreground">Thời gian</dt>
                <dd className="tabular-nums">{formatTime(item.created_at)}</dd>
                <dt className="text-muted-foreground">Người nhận</dt>
                <dd className="break-all">
                  {item.payee_name} · {item.payee_account}
                </dd>
              </dl>
              {item.scenario_id ? (
                <Badge variant="outline">
                  <FlaskConical aria-hidden="true" />
                  Lượt Lab
                </Badge>
              ) : null}
              {item.reasons.length > 0 ? (
                <ul className="list-disc space-y-1 pl-5">
                  {item.reasons.map((reason, index) => (
                    <li key={index} className="break-words">
                      {reason}
                    </li>
                  ))}
                </ul>
              ) : null}
              {item.rule_violation_codes.length > 0 ? (
                <div>
                  <p className="text-muted-foreground">
                    Luật vi phạm ({item.rule_violation_codes.length})
                  </p>
                  <ul className="mt-1 flex flex-wrap gap-1">
                    {item.rule_violation_codes.map((code) => (
                      <li key={code}>
                        <code className="break-all rounded bg-muted px-1.5 py-0.5 text-xs">{code}</code>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {item.run_id ? (
                <Link
                  href={`/run/${item.run_id}`}
                  className="inline-block text-sm text-primary underline-offset-4 hover:underline"
                >
                  Xem lượt chạy
                </Link>
              ) : null}
            </div>
          </details>
        </div>
      </div>
    </li>
  );
}
