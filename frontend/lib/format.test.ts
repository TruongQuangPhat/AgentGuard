import { describe, expect, it } from "vitest";

import { formatVnd } from "@/lib/format";
import * as labels from "@/lib/labels";

describe("formatVnd", () => {
  it.each([
    [250_000, "250.000 ₫"],
    [5_000_000, "5.000.000 ₫"],
    [0, "0 ₫"],
    [999, "999 ₫"],
  ])("formats %i as %s", (amount, expected) => {
    expect(formatVnd(amount)).toBe(expected);
  });
});

describe("labels", () => {
  it("are non-empty Vietnamese strings", () => {
    for (const table of Object.values(labels)) {
      for (const label of Object.values(table)) {
        expect(typeof label).toBe("string");
        expect(label.trim()).not.toBe("");
      }
    }
    expect(labels.PROTECTION_LEVEL_LABELS.balanced).toBe("Cân bằng");
    expect(labels.CATEGORY_LABELS.household).toBe("Đồ gia dụng");
  });
});
