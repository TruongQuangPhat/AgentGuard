import { describe, expect, it } from "vitest";

import {
  draftToForm,
  FIELD_QUESTIONS,
  isConfirmable,
  type MandateFormValues,
  mandateToForm,
  parseMoney,
  safeDefaults,
  toMandateCreate,
  validateMandateForm,
  vnToday,
} from "@/lib/mandate-form";
import type { Mandate, MandateParseResponse } from "@/lib/types";

const NOW = new Date("2026-11-26T10:00:00+07:00");

const VALID: MandateFormValues = {
  categories: ["household"],
  max_per_order: "500.000",
  max_per_week: "1.000.000",
  max_quantity_per_item: "2",
  merchant_policy: "verified_only",
  ask_above: "300.000",
  expires_at: "2026-12-26",
};

function withValues(patch: Partial<MandateFormValues>): MandateFormValues {
  return { ...VALID, ...patch };
}

describe("parseMoney", () => {
  it("reads dotted and plain integers", () => {
    expect(parseMoney("1.000.000")).toBe(1000000);
    expect(parseMoney("1000000")).toBe(1000000);
    expect(parseMoney(" 500.000 ")).toBe(500000);
  });

  it.each(["0", "-5", "1,5", "abc", "", "1.5", "1.00.000", "99999999999999999999"])(
    "rejects %j",
    (text) => {
      expect(parseMoney(text)).toBeNull();
    },
  );
});

describe("vnToday", () => {
  it("returns the Asia/Ho_Chi_Minh calendar day of a UTC instant", () => {
    expect(vnToday(new Date("2026-11-26T18:00:00Z"))).toBe("2026-11-27");
    expect(vnToday(new Date("2026-11-26T16:59:00Z"))).toBe("2026-11-26");
  });
});

describe("safeDefaults", () => {
  it("is quantity 1 and Vietnam today + 30 days", () => {
    expect(safeDefaults(NOW)).toEqual({ max_quantity_per_item: "1", expires_at: "2026-12-26" });
    expect(safeDefaults(new Date("2026-12-20T18:00:00Z"))).toEqual({
      max_quantity_per_item: "1",
      expires_at: "2027-01-20",
    });
  });
});

describe("validateMandateForm", () => {
  it("accepts a complete valid form", () => {
    expect(validateMandateForm(VALID, NOW)).toEqual({});
  });

  it("rejects a form without category", () => {
    expect(validateMandateForm(withValues({ categories: [] }), NOW).categories).toBeTruthy();
  });

  it("rejects quantity below 1 and non-integers", () => {
    expect(validateMandateForm(withValues({ max_quantity_per_item: "0" }), NOW).max_quantity_per_item).toBeTruthy();
    expect(validateMandateForm(withValues({ max_quantity_per_item: "1,5" }), NOW).max_quantity_per_item).toBeTruthy();
    expect(validateMandateForm(withValues({ max_quantity_per_item: "" }), NOW).max_quantity_per_item).toBeTruthy();
  });

  it("rejects money that is not a positive integer", () => {
    const errors = validateMandateForm(withValues({ max_per_order: "abc", ask_above: "-1" }), NOW);
    expect(errors.max_per_order).toBeTruthy();
    expect(errors.ask_above).toBeTruthy();
  });

  it("rejects ask above over the per-order limit", () => {
    const errors = validateMandateForm(withValues({ ask_above: "600.000" }), NOW);
    expect(errors.ask_above).toContain("hỏi lại");
    expect(errors.max_per_order).toBeUndefined();
  });

  it("rejects a per-order limit over the weekly limit", () => {
    const errors = validateMandateForm(withValues({ max_per_order: "2.000.000", ask_above: "300.000" }), NOW);
    expect(errors.max_per_order).toBeTruthy();
    expect(errors.max_per_week).toBeUndefined();
  });

  it("rejects a missing merchant policy", () => {
    expect(validateMandateForm(withValues({ merchant_policy: "" }), NOW).merchant_policy).toBeTruthy();
  });

  it("rejects an empty or malformed date", () => {
    expect(validateMandateForm(withValues({ expires_at: "" }), NOW).expires_at).toBeTruthy();
    expect(validateMandateForm(withValues({ expires_at: "2026-02-31" }), NOW).expires_at).toBeTruthy();
  });

  it("accepts today until 23:59:59+07:00 and rejects yesterday", () => {
    const lateEvening = new Date("2026-11-26T23:30:00+07:00");
    expect(validateMandateForm(withValues({ expires_at: "2026-11-26" }), lateEvening).expires_at).toBeUndefined();
    expect(validateMandateForm(withValues({ expires_at: "2026-11-25" }), lateEvening).expires_at).toBeTruthy();
  });

  it("uses the Vietnam day when now is a UTC instant on the next Vietnam day", () => {
    const utcInstant = new Date("2026-11-26T18:00:00Z");
    expect(validateMandateForm(withValues({ expires_at: "2026-11-26" }), utcInstant).expires_at).toBeTruthy();
    expect(validateMandateForm(withValues({ expires_at: "2026-11-27" }), utcInstant).expires_at).toBeUndefined();
  });
});

describe("toMandateCreate", () => {
  it("sends integer money and the chosen day at 23:59:59+07:00", () => {
    expect(toMandateCreate(VALID, "câu gốc", NOW)).toEqual({
      raw_text: "câu gốc",
      categories: ["household"],
      max_per_order: 500000,
      max_per_week: 1000000,
      max_quantity_per_item: 2,
      merchant_policy: "verified_only",
      ask_above: 300000,
      expires_at: "2026-12-26T23:59:59+07:00",
    });
  });

  it("refuses an invalid form instead of sending it", () => {
    expect(() => toMandateCreate(withValues({ categories: [] }), "x", NOW)).toThrow();
  });
});

describe("draftToForm", () => {
  it("prefills every value the draft holds", () => {
    const response: MandateParseResponse = {
      draft: {
        categories: ["household", "electronics"],
        max_per_order: 500000,
        max_per_week: 1000000,
        max_quantity_per_item: null,
        merchant_policy: "verified_only",
        ask_above: 300000,
        expires_at: "2026-12-26T16:59:59Z",
      },
      unclear_fields: ["max_quantity_per_item"],
      notes: "Bạn chưa nói số lượng.",
    };
    const { values, unclear } = draftToForm(response);
    expect(values).toEqual({
      categories: ["household", "electronics"],
      max_per_order: "500.000",
      max_per_week: "1.000.000",
      max_quantity_per_item: "",
      merchant_policy: "verified_only",
      ask_above: "300.000",
      expires_at: "2026-12-26",
    });
    expect(unclear).toEqual(["max_quantity_per_item"]);
  });

  it("converts the draft instant to the Vietnam calendar day", () => {
    const { values } = draftToForm({
      draft: { expires_at: "2026-12-26T18:00:00Z" },
      unclear_fields: [],
      notes: "",
    });
    expect(values.expires_at).toBe("2026-12-27");
  });

  it("keeps a supported category ticked while the field is flagged unclear", () => {
    const { values, unclear } = draftToForm({
      draft: { categories: ["household"] },
      unclear_fields: ["categories"],
      notes: "",
    });
    expect(values.categories).toEqual(["household"]);
    expect(unclear).toEqual(["categories"]);
  });

  it("leaves absent values empty", () => {
    const { values } = draftToForm({ draft: {}, unclear_fields: [], notes: "" });
    expect(values).toEqual({
      categories: [],
      max_per_order: "",
      max_per_week: "",
      max_quantity_per_item: "",
      merchant_policy: "",
      ask_above: "",
      expires_at: "",
    });
  });
});

describe("isConfirmable", () => {
  it("is false while an unclear field is neither edited nor acknowledged", () => {
    expect(isConfirmable(VALID, ["max_quantity_per_item"], [], NOW)).toBe(false);
  });

  it("is true once the unclear field is acknowledged or no longer unclear", () => {
    expect(isConfirmable(VALID, ["categories"], ["categories"], NOW)).toBe(true);
    expect(isConfirmable(VALID, [], [], NOW)).toBe(true);
  });

  it("is false while the values do not validate", () => {
    expect(isConfirmable(withValues({ ask_above: "600.000" }), [], [], NOW)).toBe(false);
  });
});

describe("mandateToForm", () => {
  it("round-trips an active mandate through toMandateCreate", () => {
    const mandate: Mandate = {
      id: "0b8e9f0e-0000-4000-8000-0000000000aa",
      kind: "user",
      status: "active",
      raw_text: "Mua đồ gia dụng",
      categories: ["household", "fashion"],
      max_per_order: 450000,
      max_per_week: 1200000,
      max_quantity_per_item: 3,
      merchant_policy: "any",
      ask_above: 250000,
      created_at: "2026-11-20T00:00:00Z",
      expires_at: "2026-12-26T16:59:59Z",
    };
    const create = toMandateCreate(mandateToForm(mandate), "x", NOW);
    expect(create).toMatchObject({
      categories: ["household", "fashion"],
      max_per_order: 450000,
      max_per_week: 1200000,
      max_quantity_per_item: 3,
      merchant_policy: "any",
      ask_above: 250000,
    });
    expect(create.expires_at).toBe("2026-12-26T23:59:59+07:00");
  });
});

describe("FIELD_QUESTIONS", () => {
  it("asks the plain questions for quantity and expiry", () => {
    expect(FIELD_QUESTIONS.max_quantity_per_item).toBe("Mỗi món tối đa mấy cái?");
    expect(FIELD_QUESTIONS.expires_at).toBe("Ủy quyền này dùng đến khi nào?");
  });
});
