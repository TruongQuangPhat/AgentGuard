"use client";

import { RefreshCw, ShieldCheck } from "lucide-react";

import { useSession } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { PROTECTION_LEVEL_DESCRIPTIONS, PROTECTION_LEVEL_LABELS } from "@/lib/labels";

/** One line with the current protection level; the balance and runs left live in the header. */
export function SessionSummary() {
  const { state, refresh } = useSession();

  if (state.status === "loading") {
    return <Skeleton aria-busy="true" aria-label="Đang tải mức bảo vệ" className="h-5 w-full max-w-sm" />;
  }

  if (state.status === "error") {
    return (
      <Alert variant="destructive">
        <AlertTitle>Chưa tải được thông tin phiên</AlertTitle>
        <AlertDescription className="space-y-3">
          <p>{state.message}</p>
          <Button variant="outline" size="sm" className="max-sm:min-h-11" onClick={refresh}>
            <RefreshCw aria-hidden="true" />
            Thử lại
          </Button>
        </AlertDescription>
      </Alert>
    );
  }

  const level = state.info.protection_level;
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
      <ShieldCheck aria-hidden="true" className="size-4 shrink-0" />
      <span className="font-medium">Mức bảo vệ: {PROTECTION_LEVEL_LABELS[level]}</span>
      <span className="text-muted-foreground">{PROTECTION_LEVEL_DESCRIPTIONS[level]}</span>
    </p>
  );
}
