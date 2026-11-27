import { describe, expect, it } from "vitest";

import type { MandateFormValues } from "@/lib/mandate-form";
import { mandateSentence, sentenceText } from "@/lib/mandate-sentence";

const DEFAULT_MANDATE: MandateFormValues = {
  categories: ["household"],
  max_per_order: "500.000",
  max_per_week: "1.000.000",
  max_quantity_per_item: "2",
  merchant_policy: "verified_only",
  ask_above: "300.000",
  expires_at: "2026-12-26",
};

describe("mandateSentence", () => {
  it("lists the values in the order categories, order, week, quantity, policy, ask above, expiry", () => {
    const segments = mandateSentence(DEFAULT_MANDATE);
    expect(segments).toEqual([
      { field: "categories", text: "Đồ gia dụng" },
      { field: "max_per_order", text: "tối đa 500.000 ₫/đơn" },
      { field: "max_per_week", text: "1.000.000 ₫/tuần" },
      { field: "max_quantity_per_item", text: "mỗi món tối đa 2 cái" },
      { field: "merchant_policy", text: "Chỉ shop đã xác minh" },
      { field: "ask_above", text: "hỏi bạn khi trên 300.000 ₫" },
      { field: "expires_at", text: "đến 26/12/2026" },
    ]);
  });

  it("joins into one Vietnamese sentence", () => {
    expect(sentenceText(mandateSentence(DEFAULT_MANDATE))).toBe(
      "Bạn cho phép agent: mua Đồ gia dụng · tối đa 500.000 ₫/đơn · 1.000.000 ₫/tuần · mỗi món tối đa 2 cái · Chỉ shop đã xác minh · hỏi bạn khi trên 300.000 ₫ · đến 26/12/2026",
    );
  });

  it("formats amounts typed without separators", () => {
    const text = sentenceText(mandateSentence({ ...DEFAULT_MANDATE, max_per_week: "1500000" }));
    expect(text).toContain("1.500.000 ₫/tuần");
  });

  it("stays within the 1.000 character raw_text limit with all six categories", () => {
    const text = sentenceText(
      mandateSentence({
        ...DEFAULT_MANDATE,
        categories: ["household", "electronics", "cosmetics", "fashion", "food", "services"],
        merchant_policy: "any",
      }),
    );
    expect(text.length).toBeLessThanOrEqual(1000);
    expect(text).toContain("Đồ gia dụng, Điện tử, Mỹ phẩm, Thời trang, Thực phẩm, Dịch vụ");
  });
});
