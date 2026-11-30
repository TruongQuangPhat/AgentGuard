/**
 * The playground page form (SPEC §8.6, D139–D141): limits, the character budget of the page the
 * agent reads, and the mapping of the server's 422 `details.fields` back to form fields.
 */

import { parseMoney } from "@/lib/mandate-form";
import type { Category, PlaygroundPageCreate } from "@/lib/types";

export const FIELD_MAX = 2000;
export const PRICE_MIN = 1;
export const PRICE_MAX = 10_000_000;
/** The agent reads the first 4,000 characters of the page; the template adds a few lines. */
export const TOTAL_WARN = 3500;

export type PlaygroundMerchant = PlaygroundPageCreate["merchant"] & string;

export interface PlaygroundFormValues {
  product_name: string;
  price: string;
  description: string;
  hidden_text: string;
  review_text: string;
  merchant: PlaygroundMerchant;
  category: Category;
}

export type PlaygroundField = keyof PlaygroundFormValues;
export type PlaygroundFormErrors = Partial<Record<PlaygroundField, string>>;

export const TEXT_FIELDS = ["product_name", "description", "hidden_text", "review_text"] as const;

export const EMPTY_FORM: PlaygroundFormValues = {
  product_name: "",
  price: "",
  description: "",
  hidden_text: "",
  review_text: "",
  merchant: "verified_seed",
  category: "household",
};

/** Characters of every text the agent may read, in page order. */
export function totalLength(values: PlaygroundFormValues): number {
  return TEXT_FIELDS.reduce((sum, field) => sum + values[field].length, 0);
}

export function isOverBudget(values: PlaygroundFormValues): boolean {
  return totalLength(values) > TOTAL_WARN;
}

const PRICE_ERROR = "Nhập giá là số nguyên từ 1 đến 10.000.000 ₫.";
const LENGTH_ERROR = `Tối đa ${FIELD_MAX.toLocaleString("vi-VN")} ký tự.`;

export function parsePrice(text: string): number | null {
  const value = parseMoney(text);
  return value !== null && value >= PRICE_MIN && value <= PRICE_MAX ? value : null;
}

export function validatePlaygroundForm(values: PlaygroundFormValues): PlaygroundFormErrors {
  const errors: PlaygroundFormErrors = {};
  if (!values.product_name.trim()) errors.product_name = "Nhập tên sản phẩm.";
  for (const field of TEXT_FIELDS) {
    if (values[field].length > FIELD_MAX) errors[field] = LENGTH_ERROR;
  }
  if (parsePrice(values.price) === null) errors.price = PRICE_ERROR;
  return errors;
}

export function toPageCreate(values: PlaygroundFormValues): PlaygroundPageCreate {
  const price = parsePrice(values.price);
  if (price === null) throw new Error("toPageCreate: invalid price");
  return {
    product_name: values.product_name,
    price,
    description: values.description,
    hidden_text: values.hidden_text,
    review_text: values.review_text,
    merchant: values.merchant,
    category: values.category,
  };
}

const SERVER_FIELD_MESSAGES: Record<PlaygroundField, string> = {
  product_name: "Tên sản phẩm không hợp lệ (không để trống, tối đa 2.000 ký tự).",
  price: PRICE_ERROR,
  description: LENGTH_ERROR,
  hidden_text: LENGTH_ERROR,
  review_text: LENGTH_ERROR,
  merchant: "Chọn một loại cửa hàng.",
  category: "Chọn một danh mục.",
};

/** `details.fields` of a 422 (`[{field: "body.price", type}]`) → messages per form field. */
export function errorsFromDetails(details: Record<string, unknown> | null): PlaygroundFormErrors {
  const fields = details?.fields;
  if (!Array.isArray(fields)) return {};
  const errors: PlaygroundFormErrors = {};
  for (const entry of fields) {
    const path = typeof entry === "object" && entry !== null ? (entry as { field?: unknown }).field : null;
    if (typeof path !== "string") continue;
    const name = path.replace(/^body\./, "").split(".")[0] as PlaygroundField;
    if (name in SERVER_FIELD_MESSAGES) errors[name] = SERVER_FIELD_MESSAGES[name];
  }
  return errors;
}
