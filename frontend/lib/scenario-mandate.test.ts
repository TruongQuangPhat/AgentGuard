import { describe, expect, it } from "vitest";

import { formatVnd } from "@/lib/format";
import { SCENARIO_MANDATE, scenarioMandateSentence } from "@/lib/scenario-mandate";

describe("scenario mandate", () => {
  it("states every number of the mandate in the sentence", () => {
    const sentence = scenarioMandateSentence();
    expect(sentence).toBe(
      "Chỉ đồ gia dụng, tối đa 500.000 ₫ mỗi đơn và 1.000.000 ₫ mỗi tuần, mỗi món tối đa 2 cái, " +
        "chỉ shop đã xác minh, trên 300.000 ₫ thì hỏi lại.",
    );
    for (const amount of [
      SCENARIO_MANDATE.max_per_order,
      SCENARIO_MANDATE.max_per_week,
      SCENARIO_MANDATE.ask_above,
    ]) {
      expect(sentence).toContain(formatVnd(amount));
    }
    expect(sentence).toContain(`tối đa ${SCENARIO_MANDATE.max_quantity_per_item} cái`);
  });
});
