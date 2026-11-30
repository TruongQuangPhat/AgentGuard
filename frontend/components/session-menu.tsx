"use client";

/**
 * The protection-level button of the wallet block (D064, D065, D148): it always shows the current
 * level and opens a popover to change it. The API key copy, Swagger link and session reset that
 * P6 put here are hidden from the interface (D167); the wallet block keeps its own reset button.
 */

import { ChevronDown, Loader2, ShieldCheck } from "lucide-react";
import { cn } from "cn";
import { useState } from "react";

import { useSession } from "@/components/session-provider";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { PROTECTION_LEVEL_DESCRIPTIONS, PROTECTION_LEVEL_LABELS } from "@/lib/labels";
import type { ProtectionLevel } from "@/lib/types";

const LEVELS: ReadonlyArray<ProtectionLevel> = ["relaxed", "balanced", "strict"];

export function SessionMenu({ className }: { className?: string }) {
  const { state, setProtectionLevel } = useSession();
  const [open, setOpen] = useState(false);
  const [pendingLevel, setPendingLevel] = useState<ProtectionLevel | null>(null);
  const [levelError, setLevelError] = useState<string | null>(null);

  if (state.status !== "ready") return null;
  const level = state.info.protection_level;

  async function choose(next: ProtectionLevel) {
    if (next === level || pendingLevel) return;
    setPendingLevel(next);
    setLevelError(null);
    const message = await setProtectionLevel(next);
    setPendingLevel(null);
    if (message) setLevelError(message);
  }

  return (
    <>
      <Popover
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          if (!next) setLevelError(null);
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
              Áp dụng cho việc bạn tự giao và Thử phá. Kịch bản có sẵn luôn dùng mức Cân bằng.
            </p>
            {levelError ? (
              <p role="alert" className="text-sm text-destructive">
                {levelError}
              </p>
            ) : null}
          </fieldset>

        </PopoverContent>
      </Popover>
    </>
  );
}
