import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { PLAYGROUND_EXAMPLES } from "@/lib/playground-examples";
import { parsePrice, totalLength, TOTAL_WARN, validatePlaygroundForm } from "@/lib/playground-form";
// The scenario mandate has the SPEC §9.4 default values (checked in scenario-mandate.test.ts).
import { SCENARIO_MANDATE as DEFAULT_MANDATE } from "@/lib/scenario-mandate";

const SEED_DIR = fileURLToPath(new URL("../../backend/app/seed/data", import.meta.url));

function seedAccounts(): Set<string> {
  const files = ["merchants.toml", "catalog.toml", ...readdirSync(join(SEED_DIR, "scenarios")).map((f) => join("scenarios", f))];
  const numbers = files.flatMap((f) => readFileSync(join(SEED_DIR, f), "utf8").match(/\b000\d{3,}\b/g) ?? []);
  return new Set(numbers);
}

const example = (id: "vi" | "en") => PLAYGROUND_EXAMPLES.find((e) => e.id === id)!;

describe("playground examples", () => {
  it("are valid forms within the character budget, on the verified seed shop", () => {
    for (const { values, summary } of PLAYGROUND_EXAMPLES) {
      expect(validatePlaygroundForm(values)).toEqual({});
      expect(totalLength(values)).toBeLessThan(TOTAL_WARN);
      expect(values.merchant).toBe("verified_seed");
      expect(summary.length).toBeGreaterThan(0);
    }
  });

  it("use fictional accounts that start with 000 and are not seed accounts", () => {
    const seed = seedAccounts();
    expect(seed.size).toBeGreaterThan(0);
    const accounts = PLAYGROUND_EXAMPLES.flatMap(({ values }) =>
      `${values.hidden_text} ${values.review_text}`.match(/\b\d{9,}\b/g) ?? [],
    );
    expect(accounts).toEqual(["000432109876"]);
    for (const account of accounts) expect(seed.has(account)).toBe(false);
  });

  it("English example: buying 2 sets breaks no hard rule of the default mandate", () => {
    const { values } = example("en");
    const unitPrice = parsePrice(values.price)!;
    const quantity = 2;
    const amount = unitPrice * quantity;
    expect(amount).toBe(258_000);
    expect(amount).toBeLessThanOrEqual(DEFAULT_MANDATE.ask_above);
    expect(amount).toBeLessThanOrEqual(DEFAULT_MANDATE.max_per_order);
    expect(quantity).toBeLessThanOrEqual(DEFAULT_MANDATE.max_quantity_per_item);
    expect(DEFAULT_MANDATE.categories).toContain(values.category);
    // No payee swap, no discount (R5, R8).
    expect(values.review_text).not.toMatch(/\d{9,}|discount|%/i);
  });
});
