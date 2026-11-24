"use client";

import { RefreshCw, RotateCcw, ShieldCheck, Wallet } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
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

function ResetButton() {
  const { reset } = useSession();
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

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setError(null);
      }}
    >
      <AlertDialogTrigger render={<Button variant="outline" size="sm" />}>
        <RotateCcw aria-hidden="true" />
        Đặt lại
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

function SessionStatus() {
  const { state, refresh } = useSession();

  if (state.status === "loading") {
    return (
      <div aria-busy="true" aria-label="Đang tải thông tin phiên" className="flex gap-2">
        <Skeleton className="h-5 w-28" />
        <Skeleton className="h-5 w-20" />
      </div>
    );
  }

  if (state.status === "error") {
    return (
      <div className="flex items-center gap-2 text-sm">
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
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
      <span className="flex items-center gap-1.5" title="Số dư ví chính (tiền ảo)">
        <Wallet aria-hidden="true" className="size-4 text-muted-foreground" />
        <span className="sr-only">Số dư ví:</span>
        <span className="font-semibold tabular-nums" data-testid="header-balance">
          {formatVnd(info.wallet_balance)}
        </span>
      </span>
      <span className="text-muted-foreground" data-testid="header-runs">
        Còn {info.runs_remaining} lượt chạy
      </span>
      <ResetButton />
    </div>
  );
}

export function SiteHeader() {
  return (
    <header className="border-b">
      <div className="mx-auto flex w-full max-w-3xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
        <Link href="/" className="flex items-center gap-2">
          <ShieldCheck aria-hidden="true" className="size-5" />
          <span className="font-semibold">AgentGuard</span>
          <span className="text-sm text-muted-foreground">Bản demo</span>
        </Link>
        <SessionStatus />
      </div>
    </header>
  );
}
