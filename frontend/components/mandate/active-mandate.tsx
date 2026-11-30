"use client";

/**
 * The active user mandate as a grid of labelled tiles (each opens the editor on that field, D168),
 * plus the rolling 7-day spending bar. The sentence form stays as the accessible summary.
 */

import {
  CalendarClock,
  ChevronRight,
  Hash,
  type LucideIcon,
  MessageCircleQuestion,
  Receipt,
  ShieldCheck,
  ShoppingBasket,
  Store,
  Wallet,
} from "lucide-react";

import { useSession } from "@/components/session-provider";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";
import { MANDATE_FIELD_LABELS } from "@/lib/labels";
import { mandateToForm } from "@/lib/mandate-form";
import { mandateSentence, mandateTiles, sentenceText } from "@/lib/mandate-sentence";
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

const TILE_ICONS: Record<MandateField, LucideIcon> = {
  categories: ShoppingBasket,
  max_per_order: Receipt,
  max_per_week: Wallet,
  max_quantity_per_item: Hash,
  merchant_policy: Store,
  ask_above: MessageCircleQuestion,
  expires_at: CalendarClock,
};

function WeeklyBar({ limit }: { limit: number }) {
  const { state } = useSession();
  if (state.status === "loading") return <Skeleton className="h-10 w-full" />;
  if (state.status === "error") return null;

  const spent = state.info.weekly_spent;
  const shown = Math.min(Math.max(spent, 0), limit);
  const percent = Math.round((shown / limit) * 100);
  return (
    <div className="space-y-2.5 rounded-xl bg-muted/60 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span id="weekly-spent-label" className="text-sm text-muted-foreground">
          Đã tiêu trong 7 ngày qua
        </span>
        <span className="text-sm text-muted-foreground">
          còn <span className="font-semibold text-foreground tabular-nums">{formatVnd(Math.max(limit - spent, 0))}</span>
        </span>
      </div>
      <p className="text-xl font-semibold tabular-nums">
        {formatVnd(spent)} <span className="text-base font-normal text-muted-foreground">/ {formatVnd(limit)}</span>
      </p>
      <div
        role="progressbar"
        aria-labelledby="weekly-spent-label"
        aria-valuemin={0}
        aria-valuemax={limit}
        aria-valuenow={shown}
        aria-valuetext={`${formatVnd(spent)} trên ${formatVnd(limit)}`}
        className="h-2.5 w-full overflow-hidden rounded-full bg-background"
      >
        <div className="h-full rounded-full bg-emerald-600 transition-[width]" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

export function ActiveMandate({ state, onEdit, onRetry }: ActiveMandateProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-lg">
          <ShieldCheck aria-hidden="true" className="size-5 text-emerald-700" />
          Ủy quyền đang áp dụng
        </CardTitle>
        <p className="text-sm text-muted-foreground">Bấm vào một ô để sửa.</p>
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
            <p className="sr-only" data-testid="mandate-sentence">
              {sentenceText(mandateSentence(mandateToForm(state.mandate)))}
            </p>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {mandateTiles(mandateToForm(state.mandate)).map((tile) => {
                const Icon = TILE_ICONS[tile.field];
                return (
                  <li key={tile.field}>
                    <button
                      type="button"
                      aria-label={`Sửa ${MANDATE_FIELD_LABELS[tile.field]}`}
                      onClick={() => onEdit(tile.field)}
                      className="group flex min-h-16 w-full items-center gap-3 rounded-xl border border-border bg-card p-4 text-left outline-none transition-colors hover:border-emerald-600/50 hover:bg-emerald-50/40 focus-visible:ring-3 focus-visible:ring-ring/50"
                    >
                      <Icon aria-hidden="true" className="size-5 shrink-0 text-emerald-700" />
                      <span className="min-w-0 flex-1">
                        <span className="block text-xs text-muted-foreground">{tile.label}</span>
                        <span className="block break-words text-base font-semibold tabular-nums">{tile.value}</span>
                      </span>
                      <ChevronRight
                        aria-hidden="true"
                        className="size-4 shrink-0 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100"
                      />
                    </button>
                  </li>
                );
              })}
            </ul>
            <WeeklyBar limit={state.mandate.max_per_week} />
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}
