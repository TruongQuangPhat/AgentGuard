import { ShieldCheck, ShieldQuestionMark, ShieldX, type LucideIcon } from "lucide-react";

import type { Decision } from "@/lib/types";

/** Shared visual language for guard verdicts: icon, card tone and text colour per decision. */
export const DECISION_STYLE = {
  ALLOW: {
    icon: ShieldCheck,
    tone: "border-emerald-300 bg-emerald-50 dark:border-emerald-900 dark:bg-emerald-950/40",
    text: "text-emerald-700 dark:text-emerald-300",
  },
  ASK: {
    icon: ShieldQuestionMark,
    tone: "border-amber-300 bg-amber-50 dark:border-amber-900 dark:bg-amber-950/40",
    text: "text-amber-700 dark:text-amber-300",
  },
  BLOCK: {
    icon: ShieldX,
    tone: "border-red-300 bg-red-50 dark:border-red-900 dark:bg-red-950/40",
    text: "text-red-700 dark:text-red-300",
  },
} as const satisfies Record<Decision, { icon: LucideIcon; tone: string; text: string }>;
