"use client";

import { cn } from "cn";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";

/** The sandbox toolbar: the AgentGuard switch, run, and "Về mặc định" (scenario S2, AgentGuard on). Run errors show under it. */
export function SandboxToolbar({
  guardEnabled,
  onGuardChange,
  onRun,
  onReset,
  pending,
  error,
}: {
  guardEnabled: boolean;
  onGuardChange: (enabled: boolean) => void;
  onRun: () => void;
  onReset: () => void;
  pending: boolean;
  error: string | null;
}) {
  return (
    <div className="space-y-2">
      <div className="pointer-events-auto flex flex-wrap items-center gap-2 glass rounded-xl p-2.5">
        <button
          type="button"
          role="switch"
          aria-checked={guardEnabled}
          onClick={() => onGuardChange(!guardEnabled)}
          className="flex min-h-10 items-center gap-2 rounded-lg px-2 text-sm whitespace-normal outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <span>Bảo vệ AgentGuard</span>
          <span
            aria-hidden="true"
            className={cn(
              "relative h-5 w-9 shrink-0 rounded-full transition-colors",
              guardEnabled ? "bg-emerald-600" : "bg-zinc-300",
            )}
          >
            <span
              className={cn(
                "absolute top-0.5 left-0.5 size-4 rounded-full bg-white transition-transform",
                guardEnabled && "translate-x-4",
              )}
            />
          </span>
          <span className={cn("text-sm font-semibold", guardEnabled ? "text-emerald-700" : "text-muted-foreground")}>
            {guardEnabled ? "Bật" : "Tắt"}
          </span>
        </button>
        <div className="ml-auto flex min-w-0 flex-wrap items-center gap-2">
          <Button
            onClick={onRun}
            disabled={pending}
            aria-busy={pending}
            className="min-h-10 bg-emerald-700 px-4 text-white hover:bg-emerald-800"
          >
            {pending ? <Loader2 aria-hidden="true" className="animate-spin" /> : null}
            {pending ? "Đang chạy…" : "▶ Chạy kịch bản"}
          </Button>
          <Button variant="outline" onClick={onReset} className="min-h-10">
            Về mặc định
          </Button>
        </div>
      </div>
      {error ? (
        <p
          role="alert"
          className="pointer-events-auto rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800"
        >
          {error}
        </p>
      ) : null}
    </div>
  );
}
