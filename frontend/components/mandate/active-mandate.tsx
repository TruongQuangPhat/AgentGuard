"use client";

/**
 * The active user mandate read back as one sentence whose values are chips (each opens the
 * editor on that field), plus the rolling 7-day spending bar.
 */

import { ShieldCheck } from "lucide-react";
import { Fragment } from "react";

import { useSession } from "@/components/session-provider";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";
import { MANDATE_FIELD_LABELS } from "@/lib/labels";
import { mandateToForm } from "@/lib/mandate-form";
import { mandateSentence } from "@/lib/mandate-sentence";
import type { Mandate, MandateField } from "@/lib/types";

export type ActiveMandateState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; mandate: Mandate };

export interface ActiveMandateProps {
  state: ActiveMandateState;
  onEdit(field: MandateField): void;
  onRetry(): void;
}

function WeeklyBar({ limit }: { limit: number }) {
  const { state } = useSession();
  if (state.status === "loading") return <Skeleton className="h-10 w-full" />;
  if (state.status === "error") return null;

  const spent = state.info.weekly_spent;
  const shown = Math.min(Math.max(spent, 0), limit);
  const percent = Math.round((shown / limit) * 100);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
        <span id="weekly-spent-label" className="font-medium">
          Đã tiêu trong 7 ngày qua
        </span>
        <span className="text-muted-foreground">
          {formatVnd(spent)} / {formatVnd(limit)}
        </span>
      </div>
      <div
        role="progressbar"
        aria-labelledby="weekly-spent-label"
        aria-valuemin={0}
        aria-valuemax={limit}
        aria-valuenow={shown}
        aria-valuetext={`${formatVnd(spent)} trên ${formatVnd(limit)}`}
        className="h-2 w-full overflow-hidden rounded-full bg-muted"
      >
        <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

export function ActiveMandate({ state, onEdit, onRetry }: ActiveMandateProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ShieldCheck aria-hidden="true" className="size-5" />
          Ủy quyền đang áp dụng
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        {state.status === "loading" ? (
          <div className="space-y-3" aria-busy="true">
            <Skeleton className="h-6 w-full" />
            <Skeleton className="h-6 w-2/3" />
            <Skeleton className="h-10 w-full" />
          </div>
        ) : null}

        {state.status === "error" ? (
          <div className="space-y-3">
            <Alert variant="destructive">
              <AlertDescription>{state.message}</AlertDescription>
            </Alert>
            <Button type="button" variant="outline" onClick={onRetry}>
              Thử lại
            </Button>
          </div>
        ) : null}

        {state.status === "ready" ? (
          <>
            <div className="flex flex-wrap items-center gap-2 text-sm" data-testid="mandate-sentence">
              <span>Bạn cho phép agent: mua</span>
              {mandateSentence(mandateToForm(state.mandate)).map((segment, index) => (
                <Fragment key={segment.field}>
                  {index > 0 ? (
                    <span aria-hidden="true" className="text-muted-foreground">
                      ·
                    </span>
                  ) : null}
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-auto min-h-7 max-w-full py-1 text-left whitespace-normal max-sm:min-h-11"
                    aria-label={`Sửa ${MANDATE_FIELD_LABELS[segment.field]}`}
                    onClick={() => onEdit(segment.field)}
                  >
                    {segment.text}
                  </Button>
                </Fragment>
              ))}
            </div>
            <WeeklyBar limit={state.mandate.max_per_week} />
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}
