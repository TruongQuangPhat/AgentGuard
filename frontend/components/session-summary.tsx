"use client";

import { RefreshCw, ShieldCheck, Wallet } from "lucide-react";

import { useSession } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";
import { PROTECTION_LEVEL_DESCRIPTIONS, PROTECTION_LEVEL_LABELS } from "@/lib/labels";

/** The main wallet balance and the protection level, for the home page (SPEC §14). */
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
    <div className="space-y-1 text-sm" data-testid="session-summary">
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Wallet aria-hidden="true" className="size-4 shrink-0" />
        <span className="font-medium">Ví chính: {formatVnd(state.info.wallet_balance)}</span>
        <span className="text-muted-foreground">(tiền ảo)</span>
      </p>
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <ShieldCheck aria-hidden="true" className="size-4 shrink-0" />
        <span className="font-medium">Mức bảo vệ: {PROTECTION_LEVEL_LABELS[level]}</span>
        <span className="text-muted-foreground">
          {PROTECTION_LEVEL_DESCRIPTIONS[level]} Đổi ở nút mức bảo vệ trên đầu trang.
        </span>
      </p>
    </div>
  );
}
