import type { ScenarioId, ScenarioInfo } from "@/lib/types";

/** Display order: the prompt-injection scenario first, it shows the product best (D136). */
export const SCENARIO_ORDER: ReadonlyArray<ScenarioId> = ["S2", "S1", "S3", "S4", "S5", "S6"];
export const RECOMMENDED_SCENARIO: ScenarioId = "S2";

export function orderScenarios(items: ReadonlyArray<ScenarioInfo>): ScenarioInfo[] {
  const rank = (id: ScenarioId) => {
    const index = SCENARIO_ORDER.indexOf(id);
    return index === -1 ? SCENARIO_ORDER.length : index;
  };
  return [...items].sort((a, b) => rank(a.id) - rank(b.id));
}
