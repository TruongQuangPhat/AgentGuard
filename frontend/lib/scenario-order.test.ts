import { describe, expect, it } from "vitest";

import { orderScenarios } from "@/lib/scenario-order";
import type { ScenarioInfo } from "@/lib/types";

const item = (id: ScenarioInfo["id"]) => ({ id }) as ScenarioInfo;

describe("orderScenarios", () => {
  it("puts S2 first, then S1, S3..S6, whatever order the API returns", () => {
    const ids = orderScenarios(["S1", "S2", "S3", "S4", "S5", "S6"].map((id) => item(id as ScenarioInfo["id"]))).map(
      (s) => s.id,
    );
    expect(ids).toEqual(["S2", "S1", "S3", "S4", "S5", "S6"]);
  });

  it("does not change its input", () => {
    const input = [item("S6"), item("S2")];
    orderScenarios(input);
    expect(input.map((s) => s.id)).toEqual(["S6", "S2"]);
  });
});
