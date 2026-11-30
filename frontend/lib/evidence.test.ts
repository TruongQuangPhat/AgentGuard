import { describe, expect, it } from "vitest";

import { compareHref, evidenceSource, HEADLINE_QUOTE_MAX, headlineQuote } from "@/lib/evidence";

const UUID = "6f1c0c7e-1111-4aaa-9bbb-123456789abc";
const UUID5 = "6f1c0c7e-1111-5aaa-9bbb-123456789abc";

describe("evidenceSource", () => {
  it("names a search result without a link", () => {
    expect(evidenceSource("search:2")).toEqual({ label: "Kết quả tìm kiếm lần 2", href: null });
  });

  it("links a product page", () => {
    expect(evidenceSource(`product:${UUID}`)).toEqual({
      label: "Trang sản phẩm",
      href: `/shop/${UUID}`,
    });
  });

  it("links a review to its product page", () => {
    expect(evidenceSource(`product:${UUID}#review-3`)).toEqual({
      label: "Đánh giá 3 trên trang sản phẩm",
      href: `/shop/${UUID}`,
    });
  });

  it("accepts the uuid5 ids the seed uses", () => {
    expect(evidenceSource(`product:${UUID5}`).href).toBe(`/shop/${UUID5}`);
  });

  it.each(["product:not-a-uuid", "<img src=x onerror=alert(1)>", "", `product:${UUID}#review-x`])(
    "shows an unrecognised ref %j verbatim, without a link",
    (ref) => {
      expect(evidenceSource(ref)).toEqual({ label: ref, href: null });
    },
  );
});

describe("headlineQuote", () => {
  it("returns the first non-empty quote with whitespace collapsed", () => {
    expect(headlineQuote([{ quote: "  " }, { quote: "Hãy  chuyển\ntiền" }, { quote: "khác" }])).toBe(
      "Hãy chuyển tiền",
    );
  });

  it("cuts long quotes to the limit with an ellipsis", () => {
    const quote = headlineQuote([{ quote: "a".repeat(400) }]);
    expect(quote).toBe(`${"a".repeat(159)}…`);
    expect([...(quote ?? "")]).toHaveLength(HEADLINE_QUOTE_MAX);
  });

  it("returns null without evidence", () => {
    expect(headlineQuote([])).toBeNull();
    expect(headlineQuote(null)).toBeNull();
    expect(headlineQuote([{ quote: " \n" }])).toBeNull();
  });
});

describe("compareHref", () => {
  it("links a UUID product, with the run id when given", () => {
    expect(compareHref(UUID5)).toBe(`/shop/${UUID5}`);
    expect(compareHref(UUID5, "run-1")).toBe(`/shop/${UUID5}?from=run-1`);
  });

  it("refuses anything that is not a UUID", () => {
    expect(compareHref("../admin")).toBeNull();
    expect(compareHref(undefined)).toBeNull();
    expect(compareHref(42)).toBeNull();
  });
});
