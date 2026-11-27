"use client";

import { RefreshCw, ShieldCheck, Wallet } from "lucide-react";
import { cn } from "cn";
import Link from "next/link";
import { Suspense } from "react";

import { SessionMenu, type SessionMenuDeps } from "@/components/session-menu";
import { useSession } from "@/components/session-provider";
import { SiteNav, SiteNavLinks } from "@/components/site-nav";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";

function SessionStatus({ className }: { className?: string }) {
  const { state, refresh } = useSession();

  if (state.status === "loading") {
    return (
      <div
        aria-busy="true"
        aria-label="Đang tải thông tin phiên"
        className={cn("flex gap-2", className)}
      >
        <Skeleton className="h-5 w-28" />
        <Skeleton className="h-5 w-12" />
      </div>
    );
  }

  if (state.status === "error") {
    return (
      <div className={cn("flex items-center gap-1 text-xs whitespace-nowrap md:gap-2 md:text-sm", className)}>
        <span className="text-destructive">Chưa tải được phiên</span>
        <Button variant="ghost" size="sm" onClick={refresh}>
          <RefreshCw aria-hidden="true" />
          Thử lại
        </Button>
      </div>
    );
  }

  const { info } = state;
  return (
    <div
      className={cn(
        "flex items-center gap-1.5 whitespace-nowrap rounded-full border bg-muted/40 px-2 py-0.5 text-xs md:px-2.5 md:text-sm",
        className,
      )}
      title="Số dư ví chính (tiền ảo)"
    >
      <Wallet aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
      <span className="sr-only">Số dư ví:</span>
      <span className="font-semibold tabular-nums" data-testid="header-balance">
        {formatVnd(info.wallet_balance)}
      </span>
      <span aria-hidden="true" className="text-muted-foreground">
        ·
      </span>
      <span className="whitespace-nowrap text-muted-foreground" data-testid="header-runs">
        <span className="sr-only">Còn </span>
        {info.runs_remaining} lượt<span className="sr-only"> chạy</span>
      </span>
    </div>
  );
}

/**
 * Phone: row 1 logo + balance chip, row 2 scrolling nav + "Phiên" button (≤ 96 px at 360 px);
 * from `lg` one row (D148, replaces "from sm" of D136).
 */
export function SiteHeader({ menuDeps }: { menuDeps?: SessionMenuDeps }) {
  return (
    <header className="border-b">
      <div className="mx-auto flex w-full max-w-5xl flex-wrap items-center gap-x-2 gap-y-1 px-4 py-1.5 lg:flex-nowrap lg:gap-x-3 lg:py-2">
        <Link
          href="/"
          aria-label="AgentGuard, về trang chủ"
          className="order-1 mr-auto flex shrink-0 items-center gap-2 lg:mr-0"
        >
          <ShieldCheck aria-hidden="true" className="size-5" />
          <span className="font-semibold">AgentGuard</span>
        </Link>
        <SessionStatus className="order-2 lg:order-3 lg:ml-auto" />
        <div className="order-3 flex w-full min-w-0 items-center gap-2 lg:contents">
          <div className="min-w-0 flex-1 lg:order-2 lg:flex-none">
            <Suspense fallback={<SiteNavLinks />}>
              <SiteNav />
            </Suspense>
          </div>
          <SessionMenu className="lg:order-4" deps={menuDeps} />
        </div>
      </div>
    </header>
  );
}
