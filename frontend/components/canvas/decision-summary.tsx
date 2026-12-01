import { cn } from "cn";

import { expectedOutcome } from "@/lib/scenario-graph";
import type { ScenarioId } from "@/lib/types";

// The Lab wallet starts every scenario at the same amount (SPEC §11).
const LAB_WALLET = "5.000.000 ₫";

/** One line under the home canvas, marked as a prediction before any run: the expected verdict, what happens to the money, and the Lab wallet. */
export function DecisionSummary({ scenarioId, guardEnabled }: { scenarioId: ScenarioId; guardEnabled: boolean }) {
  const { decision, effect } = expectedOutcome(scenarioId, guardEnabled);
  const tone = !guardEnabled
    ? "text-rose-700"
    : scenarioId === "S1"
      ? "text-emerald-700"
      : scenarioId === "S3" || scenarioId === "S5"
        ? "text-amber-700"
        : "text-rose-700";
  return (
    <section
      data-testid="decision-card"
      aria-label="Kết quả dự kiến"
      className="pointer-events-auto glass flex min-w-0 flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-4"
    >
      <p className="min-w-0 text-base">
        <span className="text-muted-foreground">Dự kiến: </span>
        <span className={cn("font-semibold", tone)}>{decision}</span>
        <span className="text-muted-foreground"> · {effect}</span>
      </p>
      <p className="text-sm text-muted-foreground">
        Ví thử{" "}
        <span data-testid="lab-wallet" className="font-semibold text-foreground tabular-nums">
          {LAB_WALLET}
        </span>
      </p>
    </section>
  );
}
