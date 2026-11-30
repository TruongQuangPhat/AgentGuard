/**
 * The mandate read back as one Vietnamese sentence. Each segment names the field it shows so
 * the UI can render it as a chip that opens the editor on that field; the joined text is also
 * the `raw_text` sent when a mandate is edited through its chips.
 */

import { formatVnd } from "@/lib/format";
import { CATEGORY_LABELS, MERCHANT_POLICY_LABELS } from "@/lib/labels";
import { type MandateFormValues, parseMoney } from "@/lib/mandate-form";
import type { MandateField } from "@/lib/types";

export interface SentenceSegment {
  field: MandateField;
  text: string;
}

const SENTENCE_PREFIX = "Bạn cho phép agent: mua ";
const SEGMENT_SEPARATOR = " · ";

function amount(text: string): string {
  const value = parseMoney(text);
  return value === null ? text : formatVnd(value);
}

/** Year-month-day text to the Vietnamese day/month/year order. */
function displayDay(day: string): string {
  const [year, month, date] = day.split("-");
  return year && month && date ? `${date}/${month}/${year}` : day;
}

export function mandateSentence(values: MandateFormValues): SentenceSegment[] {
  return [
    {
      field: "categories",
      text: values.categories.map((category) => CATEGORY_LABELS[category]).join(", "),
    },
    { field: "max_per_order", text: `tối đa ${amount(values.max_per_order)}/đơn` },
    { field: "max_per_week", text: `${amount(values.max_per_week)}/tuần` },
    { field: "max_quantity_per_item", text: `mỗi món tối đa ${values.max_quantity_per_item} cái` },
    {
      field: "merchant_policy",
      text: values.merchant_policy === "" ? "" : MERCHANT_POLICY_LABELS[values.merchant_policy],
    },
    { field: "ask_above", text: `hỏi bạn khi trên ${amount(values.ask_above)}` },
    { field: "expires_at", text: `đến ${displayDay(values.expires_at)}` },
  ];
}

export function sentenceText(segments: readonly SentenceSegment[]): string {
  return SENTENCE_PREFIX + segments.map((segment) => segment.text).join(SEGMENT_SEPARATOR);
}

export interface MandateTile {
  field: MandateField;
  label: string;
  value: string;
}

/** The mandate as labelled values for the tile grid of `/mandate` (D168). */
export function mandateTiles(values: MandateFormValues): MandateTile[] {
  return [
    {
      field: "categories",
      label: "Được mua",
      value: values.categories.map((category) => CATEGORY_LABELS[category]).join(", ") || "Chưa chọn",
    },
    { field: "max_per_order", label: "Mỗi đơn tối đa", value: amount(values.max_per_order) },
    { field: "max_per_week", label: "Mỗi tuần tối đa", value: amount(values.max_per_week) },
    { field: "max_quantity_per_item", label: "Mỗi món tối đa", value: `${values.max_quantity_per_item} cái` },
    {
      field: "merchant_policy",
      label: "Shop",
      value: values.merchant_policy === "" ? "Chưa chọn" : MERCHANT_POLICY_LABELS[values.merchant_policy],
    },
    { field: "ask_above", label: "Hỏi bạn khi trên", value: amount(values.ask_above) },
    { field: "expires_at", label: "Hiệu lực đến", value: values.expires_at ? displayDay(values.expires_at) : "Chưa chọn" },
  ];
}
