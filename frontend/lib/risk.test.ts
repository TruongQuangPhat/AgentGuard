import { describe, expect, it } from "vitest";

import { aiPlainText, type AiFindingsLike } from "@/lib/risk";

const CLEAN: AiFindingsLike = {
  injection_detected: false,
  intent_match: true,
  merchant_concerns: [],
};

describe("aiPlainText", () => {
  it("says the AI had nothing to check when it was skipped", () => {
    expect(aiPlainText("skipped", null, null)).toBe("AI không cần kiểm tra");
  });

  it("says the AI could not check when it failed", () => {
    expect(aiPlainText("failed", null, null)).toBe("AI không kiểm tra được, nên hỏi lại bạn");
  });

  it("names an injected instruction first", () => {
    expect(aiPlainText("ok", 0.94, { ...CLEAN, injection_detected: true, intent_match: false })).toBe(
      "Tìm thấy lệnh chèn",
    );
  });

  it("names a purchase that does not match the task", () => {
    expect(aiPlainText("ok", 0.6, { ...CLEAN, intent_match: false })).toBe("Không khớp với việc bạn giao");
  });

  it("names a doubtful shop", () => {
    expect(aiPlainText("ok", 0.5, { ...CLEAN, merchant_concerns: ["x"] })).toBe("Shop đáng ngờ");
  });

  it("falls back to the score without naming it", () => {
    expect(aiPlainText("ok", 0.85, CLEAN)).toBe("Thấy dấu hiệu đáng ngờ");
    expect(aiPlainText("ok", 0.1, CLEAN)).toBe("Không thấy gì bất thường");
    expect(aiPlainText("ok", null, null)).toBe("Không thấy gì bất thường");
  });
});
