/** Display helpers. Money is integer VND everywhere (SPEC §16). */

const vndNumber = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 });

/** 250000 → "250.000 ₫" */
export function formatVnd(amount: number): string {
  return `${vndNumber.format(amount)} ₫`;
}
