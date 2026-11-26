import { describe, expect, it } from "vitest";

import { aiAssessmentText, riskBand } from "@/lib/risk";

describe("riskBand", () => {
  it.each([
    [0, "low"],
    [0.3999, "low"],
    [0.4, "medium"],
    [0.7999, "medium"],
    [0.8, "high"],
    [1, "high"],
    [null, "unknown"],
  ] as const)("bands %s as %s", (score, band) => {
    expect(riskBand(score)).toBe(band);
  });
});

describe("aiAssessmentText", () => {
  it("says the AI had nothing to check when it was skipped", () => {
    expect(aiAssessmentText("skipped", null)).toBe("AI không cần kiểm tra");
  });

  it("labels the AI's own view by band", () => {
    expect(aiAssessmentText("ok", 0.1)).toBe("Đánh giá AI: rủi ro thấp");
    expect(aiAssessmentText("ok", 0.5)).toBe("Đánh giá AI: rủi ro trung bình");
    expect(aiAssessmentText("ok", 0.94)).toBe("Đánh giá AI: rủi ro cao");
  });

  it("admits when the AI could not assess", () => {
    expect(aiAssessmentText("failed", null)).toBe("Đánh giá AI: không đánh giá được");
  });
});
