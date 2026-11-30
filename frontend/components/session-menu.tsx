"use client";

/**
 * The "Phiên" button of the header (D064, D065, D148): it always shows the current protection
 * level and opens a popover to change it, copy the session key for the API, open Swagger and
 * reset the session. The key is only ever written to the clipboard: never shown, logged or put
 * in a URL (D149, invariant 11).
 */

import { BookOpen, Check, ChevronDown, Copy, Loader2, RotateCcw, ShieldCheck } from "lucide-react";
import { cn } from "cn";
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
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { apiBaseUrl, getApi } from "@/lib/api";
import { PROTECTION_LEVEL_DESCRIPTIONS, PROTECTION_LEVEL_LABELS } from "@/lib/labels";
import type { ProtectionLevel } from "@/lib/types";

const LEVELS: ReadonlyArray<ProtectionLevel> = ["relaxed", "balanced", "strict"];

export interface SessionMenuDeps {
  /** The current session key (created on first use). */
  getKey(): Promise<string>;
  writeClipboard(text: string): Promise<void>;
  apiBase(): string;
}

export const defaultSessionMenuDeps: SessionMenuDeps = {
  getKey: () => getApi().session.getKey(),
  writeClipboard: (text) => navigator.clipboard.writeText(text),
  apiBase: apiBaseUrl,
};

const COPY_FAILED = "Trình duyệt không cho sao chép. Vui lòng thử lại.";

function ResetDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { reset } = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const confirm = async () => {
    setPending(true);
    setError(null);
    const message = await reset();
    setPending(false);
    if (message) setError(message);
    else onOpenChange(false);
  };

  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) setError(null);
      }}
    >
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

export function SessionMenu({
  className,
  deps = defaultSessionMenuDeps,
}: {
  className?: string;
  deps?: SessionMenuDeps;
}) {
  const { state, setProtectionLevel } = useSession();
  const [open, setOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [pendingLevel, setPendingLevel] = useState<ProtectionLevel | null>(null);
  const [levelError, setLevelError] = useState<string | null>(null);
  const [copy, setCopy] = useState<"idle" | "done" | "failed">("idle");

  if (state.status !== "ready") return null;
  const level = state.info.protection_level;
  const swagger = deps.apiBase() ? `${deps.apiBase()}/docs` : null;

  async function choose(next: ProtectionLevel) {
    if (next === level || pendingLevel) return;
    setPendingLevel(next);
    setLevelError(null);
    const message = await setProtectionLevel(next);
    setPendingLevel(null);
    if (message) setLevelError(message);
  }

  async function copyKey() {
    try {
      await deps.writeClipboard(await deps.getKey());
      setCopy("done");
    } catch {
      setCopy("failed");
    }
  }

  return (
    <>
      <Popover
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          if (!next) {
            setCopy("idle");
            setLevelError(null);
          }
        }}
      >
        <PopoverTrigger
          render={
            <Button
              variant="outline"
              size="sm"
              className={cn("shrink-0 max-lg:min-h-11", className)}
              data-testid="session-menu-trigger"
            />
          }
        >
          <ShieldCheck aria-hidden="true" />
          <span className="sr-only">Phiên, mức bảo vệ: </span>
          <span data-testid="header-level">{PROTECTION_LEVEL_LABELS[level]}</span>
          <ChevronDown aria-hidden="true" className="opacity-60" />
        </PopoverTrigger>
        <PopoverContent align="end" className="w-[min(20rem,calc(100vw-2rem))] gap-3" data-testid="session-menu">
          <fieldset className="space-y-1.5">
            <legend className="mb-1 font-medium">Mức bảo vệ</legend>
            {LEVELS.map((value) => (
              <label
                key={value}
                className="flex min-h-11 cursor-pointer items-start gap-2 rounded-md p-2 hover:bg-muted/60 has-[:checked]:bg-muted"
              >
                <input
                  type="radio"
                  name="protection-level"
                  value={value}
                  checked={(pendingLevel ?? level) === value}
                  onChange={() => choose(value)}
                  disabled={pendingLevel !== null}
                  className="mt-0.5 size-4 accent-primary"
                />
                <span>
                  <span className="flex items-center gap-1.5 font-medium">
                    {PROTECTION_LEVEL_LABELS[value]}
                    {pendingLevel === value ? (
                      <Loader2 aria-hidden="true" className="size-3.5 animate-spin" />
                    ) : null}
                  </span>
                  <span className="block text-xs text-muted-foreground">
                    {PROTECTION_LEVEL_DESCRIPTIONS[value]}
                  </span>
                </span>
              </label>
            ))}
            <p className="text-xs text-muted-foreground">
              Áp dụng cho việc bạn tự giao và Thử phá. Kịch bản ở Phòng thử nghiệm luôn dùng mức
              Cân bằng.
            </p>
            {levelError ? (
              <p role="alert" className="text-sm text-destructive">
                {levelError}
              </p>
            ) : null}
          </fieldset>

          <div className="space-y-1.5 border-t pt-3">
            <p className="font-medium">Gọi API AgentGuard</p>
            <p className="text-xs text-muted-foreground">
              session_key là khóa API của phiên này, dùng ở nút “Authorize” trong Swagger. Không
              chia sẻ khóa cho người khác.
            </p>
            <div className="flex flex-col gap-2">
              <Button variant="outline" size="sm" className="justify-start max-lg:min-h-11" onClick={copyKey}>
                {copy === "done" ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
                {copy === "done" ? "Đã sao chép session_key" : "Sao chép session_key"}
              </Button>
              <span aria-live="polite" className="sr-only">
                {copy === "done" ? "Đã sao chép session_key" : ""}
              </span>
              {copy === "failed" ? (
                <p role="alert" className="text-sm text-destructive">
                  {COPY_FAILED}
                </p>
              ) : null}
              {swagger ? (
                <a
                  href={swagger}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-sm text-primary underline-offset-4 hover:underline max-lg:min-h-11"
                >
                  <BookOpen aria-hidden="true" className="size-4" />
                  Mở Swagger API (tab mới)
                </a>
              ) : null}
            </div>
          </div>

          <div className="border-t pt-3">
            <Button
              variant="outline"
              size="sm"
              className="w-full justify-start max-lg:min-h-11"
              onClick={() => {
                setOpen(false);
                setResetOpen(true);
              }}
            >
              <RotateCcw aria-hidden="true" />
              Đặt lại phiên…
            </Button>
          </div>
        </PopoverContent>
      </Popover>
      <ResetDialog open={resetOpen} onOpenChange={setResetOpen} />
    </>
  );
}
