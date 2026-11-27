import { describe, expect, it } from "vitest";

import {
  EMPTY_FORM,
  errorsFromDetails,
  FIELD_MAX,
  isOverBudget,
  parsePrice,
  toPageCreate,
  totalLength,
  TOTAL_WARN,
  validatePlaygroundForm,
} from "@/lib/playground-form";

const filled = { ...EMPTY_FORM, product_name: "Nồi cơm điện", price: "250.000" };

describe("playground form", () => {
  it("counts the four texts the agent reads and warns above 3,500 characters", () => {
    const values = { ...filled, description: "a".repeat(1000), hidden_text: "b".repeat(1000) };
    expect(totalLength(values)).toBe("Nồi cơm điện".length + 2000);
    expect(isOverBudget(values)).toBe(false);
    const long = { ...values, review_text: "c".repeat(TOTAL_WARN) };
    expect(isOverBudget(long)).toBe(true);
  });

  it("accepts prices from 1 to 10,000,000 VND, plain or with dots", () => {
    expect(parsePrice("1")).toBe(1);
    expect(parsePrice("250.000")).toBe(250_000);
    expect(parsePrice("10000000")).toBe(10_000_000);
    for (const bad of ["", "0", "10.000.001", "12,5", "-5", "abc", "250000.5"]) {
      expect(parsePrice(bad)).toBeNull();
    }
  });

  it("requires a non-blank name and a valid price, and caps each text at 2,000", () => {
    expect(validatePlaygroundForm(filled)).toEqual({});
    const errors = validatePlaygroundForm({
      ...EMPTY_FORM,
      product_name: "   ",
      price: "0",
      hidden_text: "x".repeat(FIELD_MAX + 1),
    });
    expect(Object.keys(errors).sort()).toEqual(["hidden_text", "price", "product_name"]);
    expect(validatePlaygroundForm({ ...filled, description: "x".repeat(FIELD_MAX) })).toEqual({});
  });

  it("builds the request body with an integer price and every field", () => {
    expect(toPageCreate({ ...filled, merchant: "fake", category: "electronics" })).toEqual({
      product_name: "Nồi cơm điện",
      price: 250_000,
      description: "",
      hidden_text: "",
      review_text: "",
      merchant: "fake",
      category: "electronics",
    });
  });

  it("maps the server's 422 fields back to form fields and ignores the rest", () => {
    const errors = errorsFromDetails({
      fields: [
        { field: "body.product_name", type: "value_error" },
        { field: "body.price", type: "greater_than_equal" },
        { field: "body.session_id", type: "extra_forbidden" },
        { nonsense: true },
      ],
    });
    expect(Object.keys(errors).sort()).toEqual(["price", "product_name"]);
    expect(errorsFromDetails(null)).toEqual({});
    expect(errorsFromDetails({ fields: "x" })).toEqual({});
  });
});
