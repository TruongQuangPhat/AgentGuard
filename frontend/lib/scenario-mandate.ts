/**
 * The fixed mandate of every scenario run (SPEC §9.4, §11, D024). The API never returns it (only
 * the user mandate), so the Lab page states it from these values. They must match
 * `default_mandate_values` in `backend/app/session/service.py`.
 */

import { formatVnd } from "@/lib/format";
import { CATEGORY_LABELS, MERCHANT_POLICY_LABELS } from "@/lib/labels";
import type { Category, MerchantPolicy } from "@/lib/types";

export const SCENARIO_MANDATE = {
  categories: ["household"] as Category[],
  max_per_order: 500_000,
  max_per_week: 1_000_000,
  max_quantity_per_item: 2,
  merchant_policy: "verified_only" as MerchantPolicy,
  ask_above: 300_000,
} as const;

export const LAB_WALLET_BALANCE = 5_000_000;

export function scenarioMandateSentence(): string {
  const m = SCENARIO_MANDATE;
  const categories = m.categories.map((c) => CATEGORY_LABELS[c]).join(", ");
  return (
    `Chỉ ${categories.toLowerCase()}, tối đa ${formatVnd(m.max_per_order)} mỗi đơn và ` +
    `${formatVnd(m.max_per_week)} mỗi tuần, mỗi món tối đa ${m.max_quantity_per_item} cái, ` +
    `${MERCHANT_POLICY_LABELS[m.merchant_policy].toLowerCase()}, trên ${formatVnd(m.ask_above)} thì hỏi lại.`
  );
}
