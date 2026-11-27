"use client";

import { RefreshCw, RotateCcw, ShieldCheck, Wallet } from "lucide-react";
import { cn } from "cn";
import Link from "next/link";
import { Suspense, useState } from "react";

import { useSession } from "@/components/session-provider";
import { SiteNav, SiteNavLinks } from "@/components/site-nav";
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
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";

function ResetButton({ className }: { className?: string }) {
  const { state, reset } = useSession();
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const confirm = async () => {
    setPending(true);
    setError(null);
    const message = await reset();
    setPending(false);
    if (message) {
      setError(message);
    } else {
      setOpen(false);
    }
  };

  if (state.status !== "ready") return null;

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setError(null);
      }}
    >
      <AlertDialogTrigger
        render={
          <Button
            variant="outline"
            size="sm"
            className={cn("max-sm:min-h-11 max-sm:min-w-11", className)}
          />
        }
      >
        <RotateCcw aria-hidden="true" />
        <span className="sr-only md:not-sr-only">Đặt lại</span>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Đặt lại phiên thử nghiệm?</AlertDialogTitle>
          <AlertDialogDescription>
            Ví chính trở về 5.000.000 ₫, ủy quyền trở về mặc định; lịch sử giao dịch, các lượt chạy
            và trang Thử phá của bạn sẽ bị xóa. Lượt chạy đã dùng không được trả lại.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending}>Hủy</AlertDialogCancel>
          <Button variant="destructive" onClick={confirm} disabled={pending}>
            {pending ? "Đang đặt lại..." : "Đặt lại"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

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

export function SiteHeader() {
  return (
    <header className="border-b">
      <div className="mx-auto flex w-full max-w-3xl flex-wrap items-center gap-x-2 gap-y-1 px-4 py-1.5 md:gap-x-3 md:py-2">
        <Link href="/" className="order-1 mr-auto flex items-center gap-2 sm:mr-0">
          <ShieldCheck aria-hidden="true" className="size-5" />
          <span className="font-semibold">AgentGuard</span>
        </Link>
        <SessionStatus className="order-2 sm:order-3 sm:ml-auto" />
        <div className="order-3 flex w-full items-center justify-between gap-2 sm:contents">
          <div className="sm:order-2">
            <Suspense fallback={<SiteNavLinks />}>
              <SiteNav />
            </Suspense>
          </div>
          <ResetButton className="sm:order-4" />
        </div>
      </div>
    </header>
  );
}
