import {
  Ban,
  CheckCircle2,
  Circle,
  Loader2,
  Minus,
  XCircle,
  type LucideIcon,
} from "lucide-react";

import { DECISION_STYLE } from "@/lib/decision-style";
import type { RunStepState } from "@/lib/labels";
import type { ProgressStep } from "@/lib/run-progress";

interface StepLook {
  icon: LucideIcon;
  className: string;
  spin?: boolean;
}

// State is always spelled out as text next to the icon; colour only reinforces it.
const LOOK: Record<RunStepState, StepLook> = {
  done: { icon: CheckCircle2, className: "text-emerald-700 dark:text-emerald-300" },
  current: { icon: Loader2, className: "text-foreground", spin: true },
  blocked: { icon: DECISION_STYLE.BLOCK.icon, className: DECISION_STYLE.BLOCK.text },
  declined: { icon: Ban, className: "text-muted-foreground" },
  expired: { icon: Ban, className: "text-muted-foreground" },
  failed: { icon: XCircle, className: "text-destructive" },
  skipped: { icon: Minus, className: "text-muted-foreground" },
  pending: { icon: Circle, className: "text-muted-foreground/60" },
};

export function RunProgressBar({ steps }: { steps: readonly ProgressStep[] }) {
  return (
    <ol aria-label="Tiến độ của lượt chạy" className="grid grid-cols-4 gap-1 sm:gap-3">
      {steps.map((step) => {
        const look = LOOK[step.state];
        const Icon = look.icon;
        return (
          <li
            key={step.step}
            data-testid="run-progress-step"
            data-state={step.state}
            aria-current={step.state === "current" ? "step" : undefined}
            className={`flex min-w-0 flex-col items-center gap-1 text-center sm:flex-row sm:items-center sm:gap-2 sm:text-left ${look.className}`}
          >
            <Icon
              aria-hidden="true"
              className={`size-5 shrink-0 ${look.spin ? "animate-spin" : ""}`}
            />
            <span className="min-w-0">
              <span className="block text-xs font-medium break-words text-foreground sm:text-sm">
                {step.label}
              </span>
              <span className="block text-[0.7rem] break-words sm:text-xs">{step.text}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
