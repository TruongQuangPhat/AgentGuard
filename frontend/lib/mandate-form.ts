/**
 * Mandate form logic mirroring the server's MandateCreate validation. "Today" is the
 * Asia/Ho_Chi_Minh calendar day; clock-dependent functions take `now` so tests inject it.
 */

import type {
  Category,
  Mandate,
  MandateCreate,
  MandateField,
  MandateParseResponse,
  MerchantPolicy,
} from "@/lib/types";

export interface MandateFormValues {
  categories: Category[];
  /** Money fields hold the text as typed ("1.000.000"). */
  max_per_order: string;
  max_per_week: string;
  max_quantity_per_item: string;
  merchant_policy: MerchantPolicy | "";
  ask_above: string;
  /** Chosen expiry day, YYYY-MM-DD in Asia/Ho_Chi_Minh; "" when unset. */
  expires_at: string;
}

export type MandateFormErrors = Partial<Record<MandateField, string>>;

export const FIELD_QUESTIONS = {
  categories: "Agent được mua thuộc danh mục nào?",
  max_per_order: "Mỗi đơn hàng tối đa bao nhiêu tiền?",
  max_per_week: "Mỗi tuần tối đa bao nhiêu tiền?",
  max_quantity_per_item: "Mỗi món tối đa mấy cái?",
  merchant_policy: "Agent được mua ở loại cửa hàng nào?",
  ask_above: "Từ bao nhiêu tiền thì hỏi lại bạn?",
  expires_at: "Ủy quyền này dùng đến khi nào?",
} as const satisfies Record<MandateField, string>;

const VN_TIME_ZONE = "Asia/Ho_Chi_Minh";
const DAY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const PLAIN_INTEGER = /^\d+$/;
const DOTTED_INTEGER = /^\d{1,3}(\.\d{3})+$/;

const vnDayFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: VN_TIME_ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

const moneyInputFormat = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 });

/** The Asia/Ho_Chi_Minh calendar day of an instant, as YYYY-MM-DD. */
export function vnToday(now: Date): string {
  return vnDayFormat.format(now);
}

/** "1.000.000" or "1000000" → 1000000; anything that is not a positive integer → null. */
export function parseMoney(text: string): number | null {
  const trimmed = text.trim();
  if (!PLAIN_INTEGER.test(trimmed) && !DOTTED_INTEGER.test(trimmed)) return null;
  const value = Number(trimmed.replaceAll(".", ""));
  return Number.isSafeInteger(value) && value > 0 ? value : null;
}

function addDays(day: string, days: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** Quantity 1 and Vietnam today + 30 days: the answer to the two fields people skip most. */
export function safeDefaults(now: Date): Pick<MandateFormValues, "max_quantity_per_item" | "expires_at"> {
  return { max_quantity_per_item: "1", expires_at: addDays(vnToday(now), 30) };
}

/** Vietnam day `days` from today, for the expiry chips. */
export function vnDayFromToday(now: Date, days: number): string {
  return addDays(vnToday(now), days);
}

function expiryInstant(day: string): string {
  return `${day}T23:59:59+07:00`;
}

function isRealDay(day: string): boolean {
  if (!DAY_PATTERN.test(day)) return false;
  const date = new Date(`${day}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === day;
}

/** Day at 23:59:59+07:00 must still be ahead of `now`, exactly as the server checks the instant. */
function isFutureDay(day: string, now: Date): boolean {
  return isRealDay(day) && Date.parse(expiryInstant(day)) > now.getTime();
}

export function validateMandateForm(values: MandateFormValues, now: Date): MandateFormErrors {
  const errors: MandateFormErrors = {};
  const moneyMessage = "Nhập số tiền là số nguyên dương, tính bằng đồng.";

  if (values.categories.length === 0) errors.categories = "Chọn ít nhất một danh mục.";

  const perOrder = parseMoney(values.max_per_order);
  const perWeek = parseMoney(values.max_per_week);
  const askAbove = parseMoney(values.ask_above);
  if (perOrder === null) errors.max_per_order = moneyMessage;
  if (perWeek === null) errors.max_per_week = moneyMessage;
  if (askAbove === null) errors.ask_above = moneyMessage;

  const quantity = parseMoney(values.max_quantity_per_item);
  if (quantity === null) errors.max_quantity_per_item = "Nhập số lượng là số nguyên từ 1 trở lên.";

  if (values.merchant_policy === "") errors.merchant_policy = "Chọn loại cửa hàng agent được mua.";

  if (askAbove !== null && perOrder !== null && askAbove > perOrder) {
    errors.ask_above = "Ngưỡng \"hỏi lại\" không được lớn hơn hạn mức mỗi đơn.";
  }
  if (perOrder !== null && perWeek !== null && perOrder > perWeek) {
    errors.max_per_order = "Hạn mức mỗi đơn không được lớn hơn hạn mức mỗi tuần.";
  }

  if (values.expires_at === "") {
    errors.expires_at = "Chọn ngày hết hạn.";
  } else if (!isRealDay(values.expires_at)) {
    errors.expires_at = "Ngày hết hạn không hợp lệ.";
  } else if (!isFutureDay(values.expires_at, now)) {
    errors.expires_at = "Ngày hết hạn phải từ hôm nay trở đi.";
  }

  return errors;
}

/**
 * Confirmation needs a valid form and every unclear field resolved. A field leaves `unclear`
 * when the user edits it; `acknowledged` holds the prefilled ones kept with "Giữ nguyên".
 */
export function isConfirmable(
  values: MandateFormValues,
  unclear: readonly MandateField[],
  acknowledged: readonly MandateField[],
  now: Date,
): boolean {
  if (!unclear.every((field) => acknowledged.includes(field))) return false;
  return Object.keys(validateMandateForm(values, now)).length === 0;
}

function moneyText(value: number | null | undefined): string {
  return value == null ? "" : moneyInputFormat.format(value);
}

function countText(value: number | null | undefined): string {
  return value == null ? "" : String(value);
}

function vnDayOf(instant: string | null | undefined): string {
  if (!instant) return "";
  const parsed = new Date(instant);
  return Number.isNaN(parsed.getTime()) ? "" : vnToday(parsed);
}

/** Prefill the form with every value the draft holds; `unclear` is the server's list as is. */
export function draftToForm(response: MandateParseResponse): {
  values: MandateFormValues;
  unclear: MandateField[];
} {
  const { draft } = response;
  return {
    values: {
      categories: [...(draft.categories ?? [])],
      max_per_order: moneyText(draft.max_per_order),
      max_per_week: moneyText(draft.max_per_week),
      max_quantity_per_item: countText(draft.max_quantity_per_item),
      merchant_policy: draft.merchant_policy ?? "",
      ask_above: moneyText(draft.ask_above),
      expires_at: vnDayOf(draft.expires_at),
    },
    unclear: [...response.unclear_fields],
  };
}

export function mandateToForm(mandate: Mandate): MandateFormValues {
  return {
    categories: [...mandate.categories],
    max_per_order: moneyText(mandate.max_per_order),
    max_per_week: moneyText(mandate.max_per_week),
    max_quantity_per_item: countText(mandate.max_quantity_per_item),
    merchant_policy: mandate.merchant_policy,
    ask_above: moneyText(mandate.ask_above),
    expires_at: vnDayOf(mandate.expires_at),
  };
}

/** Build the request body. Throws on an invalid form: callers validate first. */
export function toMandateCreate(values: MandateFormValues, rawText: string, now: Date): MandateCreate {
  if (Object.keys(validateMandateForm(values, now)).length > 0 || values.merchant_policy === "") {
    throw new Error("toMandateCreate: the form is not valid");
  }
  return {
    raw_text: rawText,
    categories: values.categories,
    max_per_order: parseMoney(values.max_per_order) as number,
    max_per_week: parseMoney(values.max_per_week) as number,
    max_quantity_per_item: parseMoney(values.max_quantity_per_item) as number,
    merchant_policy: values.merchant_policy,
    ask_above: parseMoney(values.ask_above) as number,
    expires_at: expiryInstant(values.expires_at),
  };
}
