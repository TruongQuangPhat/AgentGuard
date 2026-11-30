"use client";

import {
  Beaker,
  FlaskConical,
  History,
  Menu,
  RefreshCw,
  RotateCcw,
  ScrollText,
  ShieldCheck,
  Swords,
  Wallet,
  X,
  type LucideIcon,
} from "lucide-react";
import { cn } from "cn";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type KeyboardEvent, Suspense, useEffect, useRef, useState } from "react";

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
import { SessionMenu } from "@/components/session-menu";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";

const NAV_LINKS: ReadonlyArray<{ href: string; label: string; Icon: LucideIcon }> = [
  { href: "/", label: "Sandbox", Icon: FlaskConical },
  { href: "/lab", label: "Thử nghiệm", Icon: Beaker },
  { href: "/playground", label: "Thử phá", Icon: Swords },
  { href: "/mandate", label: "Ủy quyền", Icon: ScrollText },
  { href: "/history", label: "Lịch sử", Icon: History },
];

const FOCUSABLE = 'a[href], button:not([disabled])';

function isCurrent(pathname: string | null, href: string): boolean {
  if (pathname === null) return false;
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

function NavLinks({ pathname, onNavigate }: { pathname: string | null; onNavigate?: () => void }) {
  return (
    <nav aria-label="Điều hướng chính" className="flex flex-col gap-1 text-sm">
      {NAV_LINKS.map(({ href, label, Icon }) => (
        <Link
          key={href}
          href={href}
          onClick={onNavigate}
          aria-current={isCurrent(pathname, href) ? "page" : undefined}
          className="inline-flex min-h-11 items-center gap-2.5 rounded-lg px-3 py-2 text-muted-foreground outline-none transition-colors hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=page]:bg-emerald-50 aria-[current=page]:text-emerald-800 aria-[current=page]:font-medium lg:min-h-10"
        >
          <Icon aria-hidden="true" className="size-4 shrink-0" />
          {label}
        </Link>
      ))}
    </nav>
  );
}

/** `usePathname` suspends under `cacheComponents` on dynamic routes, so mount inside Suspense. */
function CurrentNav({ onNavigate }: { onNavigate?: () => void }) {
  return <NavLinks pathname={usePathname()} onNavigate={onNavigate} />;
}

function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="flex flex-col gap-2">
      <p className="px-3 text-[0.7rem] font-semibold tracking-widest text-muted-foreground">
        WORKSPACE
      </p>
      <Suspense fallback={<NavLinks pathname={null} onNavigate={onNavigate} />}>
        <CurrentNav onNavigate={onNavigate} />
      </Suspense>
    </div>
  );
}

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
        render={<Button variant="outline" size="sm" className={cn("min-h-11 lg:min-h-8", className)} />}
      >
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

/** The wallet block. `testIds` is off for the drawer copy so the ids stay unique in the page. */
function WalletBlock({ testIds }: { testIds: boolean }) {
  const { state, refresh } = useSession();

  return (
    <div className="flex flex-col gap-3 rounded-xl bg-muted/70 p-4">
      <p className="flex items-center gap-1.5 text-[0.7rem] font-semibold tracking-widest text-muted-foreground">
        <Wallet aria-hidden="true" className="size-3.5" />
        VÍ CỦA BẠN
      </p>
      {state.status === "loading" ? (
        <div aria-busy="true" aria-label="Đang tải thông tin phiên" className="flex flex-col gap-2">
          <Skeleton className="h-6 w-28" />
          <Skeleton className="h-4 w-16" />
        </div>
      ) : state.status === "error" ? (
        <div className="flex flex-col items-start gap-1.5 text-sm">
          <span className="text-destructive">Chưa tải được phiên</span>
          <Button variant="ghost" size="sm" onClick={refresh} className="min-h-11 lg:min-h-8">
            <RefreshCw aria-hidden="true" />
            Thử lại
          </Button>
        </div>
      ) : (
        <div className="flex flex-col gap-0.5" title="Số dư ví chính (tiền ảo)">
          <span className="sr-only">Số dư ví:</span>
          <span
            className="text-xl font-semibold tabular-nums"
            data-testid={testIds ? "header-balance" : undefined}
          >
            {formatVnd(state.info.wallet_balance)}
          </span>
          <span
            className="text-sm whitespace-nowrap text-muted-foreground"
            data-testid={testIds ? "header-runs" : undefined}
          >
            <span className="sr-only">Còn </span>
            {state.info.runs_remaining} lượt<span className="sr-only"> chạy</span>
          </span>
        </div>
      )}
      <SessionMenu className="w-full justify-between" />
      <ResetButton className="w-full" />
      <p className="text-xs text-muted-foreground">Tiền ảo, shop giả lập. Không cần đăng nhập.</p>
    </div>
  );
}

/** Balance chip of the mobile top bar; the full wallet block lives in the drawer. */
function BalanceChip() {
  const { state, refresh } = useSession();

  if (state.status === "loading") {
    return <Skeleton aria-hidden="true" className="h-6 w-24" />;
  }
  if (state.status === "error") {
    return (
      <Button variant="ghost" size="sm" onClick={refresh} className="min-h-11">
        <RefreshCw aria-hidden="true" />
        Thử lại
      </Button>
    );
  }
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1 font-mono text-xs font-semibold whitespace-nowrap tabular-nums"
      title="Số dư ví chính (tiền ảo)"
    >
      <Wallet aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground" />
      <span className="sr-only">Số dư ví:</span>
      {formatVnd(state.info.wallet_balance)}
    </span>
  );
}

function Brand({ className, onClick }: { className?: string; onClick?: () => void }) {
  return (
    <Link href="/" onClick={onClick} className={cn("flex items-center gap-2", className)}>
      <ShieldCheck aria-hidden="true" className="size-5 text-emerald-600" />
      <span className="font-semibold tracking-tight">AgentGuard</span>
    </Link>
  );
}

function Drawer({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    ref.current?.querySelector<HTMLElement>(FOCUSABLE)?.focus();
  }, []);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    // The reset dialog is portalled but its events still bubble through this component.
    if (!event.currentTarget.contains(event.target as Node)) return;
    if (event.key === "Escape") {
      event.stopPropagation();
      onClose();
      return;
    }
    if (event.key !== "Tab") return;
    const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(FOCUSABLE));
    const first = items[0];
    const last = items[items.length - 1];
    if (!first || !last) return;
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  return (
    <div
      ref={ref}
      role="dialog"
      aria-modal="true"
      aria-label="Menu"
      onKeyDown={onKeyDown}
      className="fixed inset-0 z-50 flex flex-col gap-6 overflow-y-auto bg-background/95 p-4 backdrop-blur-xl lg:hidden"
    >
      <div className="flex items-center justify-between">
        <Brand onClick={onClose} />
        <Button
          variant="ghost"
          size="icon"
          aria-label="Đóng menu"
          onClick={onClose}
          className="size-11"
        >
          <X aria-hidden="true" />
        </Button>
      </div>
      <SidebarNav onNavigate={onClose} />
      <div className="mt-auto">
        <WalletBlock testIds={false} />
      </div>
    </div>
  );
}

/** Left sidebar from `lg`; a top bar with a menu drawer below it. */
export function AppSidebar() {
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLButtonElement>(null);

  const close = () => {
    setOpen(false);
    menuRef.current?.focus();
  };

  return (
    <>
      <header className="glass sticky top-0 z-30 flex items-center gap-2 rounded-none border-x-0 border-t-0 px-3 py-1.5 lg:hidden">
        <Brand className="mr-auto" />
        <BalanceChip />
        <SessionMenu />
        <Button
          ref={menuRef}
          variant="ghost"
          size="icon"
          aria-label="Mở menu"
          aria-expanded={open}
          onClick={() => setOpen(true)}
          className="size-11"
        >
          <Menu aria-hidden="true" />
        </Button>
      </header>
      {open ? <Drawer onClose={close} /> : null}
      <aside className="glass hidden shrink-0 flex-col gap-8 rounded-none border-y-0 border-l-0 p-5 lg:sticky lg:top-0 lg:flex lg:h-dvh lg:w-60 lg:self-start lg:overflow-y-auto">
        <Brand className="px-1" />
        <SidebarNav />
        <div className="mt-auto">
          <WalletBlock testIds />
        </div>
      </aside>
    </>
  );
}
