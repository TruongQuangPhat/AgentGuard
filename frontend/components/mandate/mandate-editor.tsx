"use client";

/**
 * Create or change the user mandate. Two entry modes share one form: a typed sentence that the
 * server parses into a draft (unclear fields are asked as questions), or `initial` (the active
 * mandate, opened from one of its chips) with no parse step.
 */

import { Loader2, ShieldCheck, Sparkles } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";

import type { MandateApi } from "@/components/mandate/mandate-api";
import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatVnd } from "@/lib/format";
import { CATEGORY_LABELS, MANDATE_FIELD_LABELS, MERCHANT_POLICY_LABELS } from "@/lib/labels";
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
  vnDayFromToday,
  vnToday,
} from "@/lib/mandate-form";
import { mandateSentence, sentenceText } from "@/lib/mandate-sentence";
import type { Category, Mandate, MandateField, MerchantPolicy } from "@/lib/types";

const MAX_SENTENCE_LENGTH = 1000;
const QUANTITY_CHIPS = [1, 2, 3] as const;
const EXPIRY_CHIPS = [7, 30, 90] as const;
const CATEGORIES = Object.keys(CATEGORY_LABELS) as Category[];
const MONEY_FIELDS: readonly MandateField[] = ["max_per_order", "max_per_week", "ask_above"];
const POLICIES = Object.keys(MERCHANT_POLICY_LABELS) as MerchantPolicy[];
// Short chip labels; a click fills the whole sentence (D168).
const EXAMPLE_SENTENCES = [
  {
    label: "Đồ gia dụng · 500k/đơn",
    sentence: "Mua đồ gia dụng, tối đa 500k mỗi đơn, 1tr một tuần, chỉ shop đã xác minh, trên 300k thì hỏi tôi",
  },
  {
    label: "Đồ điện tử · 1tr/đơn",
    sentence: "Mua đồ điện tử, tối đa 1tr mỗi đơn, 3tr một tuần, mỗi món 1 cái, hỏi tôi nếu trên 500k, dùng trong 30 ngày",
  },
  {
    label: "Thực phẩm, mỹ phẩm · 400k/đơn",
    sentence: "Mua thực phẩm và mỹ phẩm, tối đa 400k mỗi đơn, 1tr một tuần, mọi shop đều được, trên 150k thì hỏi tôi",
  },
] as const;

interface FormState {
  values: MandateFormValues;
  /** Fields the server flagged and the user has not edited yet. */
  unclear: MandateField[];
  /** Prefilled unclear fields kept with "Giữ nguyên". */
  acknowledged: MandateField[];
}

export interface MandateEditorProps {
  api: MandateApi;
  /** Active mandate to edit by its chips; skips the sentence + parse step. */
  initial?: Mandate;
  /** Field to focus when the editor opens on `initial`. */
  focusField?: MandateField;
  /** Injected clock (tests). */
  now?: () => Date;
  onConfirmed?: (mandate: Mandate) => void;
  onCancel?: () => void;
}

function hasValue(values: MandateFormValues, field: MandateField): boolean {
  const value = values[field];
  return Array.isArray(value) ? value.length > 0 : value !== "";
}

interface FieldBlockProps {
  field: MandateField;
  unresolved: boolean;
  error: string | undefined;
  keepable: boolean;
  onKeep(): void;
  hint?: string | null;
  children: ReactNode;
}

/** Question (red) while a flagged field is unresolved, otherwise the validation message. */
function FieldFeedback({ field, unresolved, error, keepable, onKeep, hint }: Omit<FieldBlockProps, "children">) {
  if (unresolved) {
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm text-destructive" id={`mandate-help-${field}`}>
        <p>{FIELD_QUESTIONS[field]}</p>
        {keepable ? (
          <Button type="button" variant="outline" size="sm" onClick={onKeep}>
            Giữ nguyên
          </Button>
        ) : null}
      </div>
    );
  }
  if (error) {
    return (
      <p className="text-sm text-destructive" id={`mandate-help-${field}`}>
        {error}
      </p>
    );
  }
  return hint ? (
    <p className="text-sm text-muted-foreground" id={`mandate-help-${field}`}>
      {hint}
    </p>
  ) : null;
}

function moneyHint(text: string): string | null {
  const value = parseMoney(text);
  if (value === null) return null;
  const formatted = formatVnd(value);
  return formatted === `${text.trim()} ₫` ? null : `= ${formatted}`;
}

export function MandateEditor({
  api,
  initial,
  focusField,
  now = () => new Date(),
  onConfirmed,
  onCancel,
}: MandateEditorProps) {
  const { refresh } = useSession();
  const formRef = useRef<HTMLDivElement>(null);
  const [text, setText] = useState("");
  const [typedSentence, setTypedSentence] = useState("");
  const [notes, setNotes] = useState("");
  const [parsing, setParsing] = useState(false);
  const [parseError, setParseError] = useState<string | null>(null);
  const [form, setForm] = useState<FormState | null>(() =>
    initial ? { values: mandateToForm(initial), unclear: [], acknowledged: [] } : null,
  );
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    if (!focusField) return;
    formRef.current
      ?.querySelector<HTMLElement>(
        `[data-field="${focusField}"] :is([role="checkbox"], input:not([aria-hidden="true"]))`,
      )
      ?.focus();
  }, [focusField]);

  const current = now();
  const trimmed = text.trim();
  const canParse = trimmed.length > 0 && trimmed.length <= MAX_SENTENCE_LENGTH && !parsing;

  async function parse() {
    if (!canParse) return;
    setParsing(true);
    setParseError(null);
    try {
      const response = await api.parse(trimmed);
      const { values, unclear } = draftToForm(response);
      setForm({ values, unclear, acknowledged: [] });
      setNotes(response.notes);
      setTypedSentence(trimmed);
      setSubmitError(null);
    } catch (caught) {
      setParseError(errorMessage(caught));
    } finally {
      setParsing(false);
    }
  }

  function update(patch: Partial<MandateFormValues>) {
    setForm((state) => {
      if (!state) return state;
      const edited = Object.keys(patch) as MandateField[];
      return {
        ...state,
        values: { ...state.values, ...patch },
        unclear: state.unclear.filter((field) => !edited.includes(field)),
      };
    });
  }

  function keep(field: MandateField) {
    setForm((state) =>
      state && !state.acknowledged.includes(field)
        ? { ...state, acknowledged: [...state.acknowledged, field] }
        : state,
    );
  }

  async function confirm() {
    if (!form) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const rawText = initial ? sentenceText(mandateSentence(form.values)) : typedSentence;
      const mandate = await api.create(toMandateCreate(form.values, rawText, now()));
      refresh();
      onConfirmed?.(mandate);
    } catch (caught) {
      setSubmitError(errorMessage(caught));
    } finally {
      setSubmitting(false);
    }
  }

  const errors = form ? validateMandateForm(form.values, current) : {};
  const confirmable = form ? isConfirmable(form.values, form.unclear, form.acknowledged, current) : false;

  function fieldState(state: FormState, field: MandateField) {
    const unresolved = state.unclear.includes(field) && !state.acknowledged.includes(field);
    const error = errors[field];
    const typed = state.values[field];
    return {
      unresolved,
      invalid: unresolved || Boolean(error),
      feedback: (
        <FieldFeedback
          field={field}
          unresolved={unresolved}
          error={error}
          keepable={hasValue(state.values, field)}
          onKeep={() => keep(field)}
          hint={typeof typed === "string" && MONEY_FIELDS.includes(field) ? moneyHint(typed) : null}
        />
      ),
    };
  }

  function moneyField(state: FormState, field: "max_per_order" | "max_per_week" | "ask_above", label: string) {
    const view = fieldState(state, field);
    return (
      <div className="space-y-2" data-field={field}>
        <Label htmlFor={`mandate-field-${field}`}>{label}</Label>
        <Input
          id={`mandate-field-${field}`}
          inputMode="numeric"
          autoComplete="off"
          placeholder="Ví dụ: 500.000"
          value={state.values[field]}
          aria-invalid={view.invalid}
          aria-describedby={`mandate-help-${field}`}
          onChange={(event) => update({ [field]: event.target.value })}
        />
        {view.feedback}
      </div>
    );
  }

  function chipButton(label: string, selected: boolean, onClick: () => void) {
    return (
      <Button key={label} type="button" variant="outline" size="sm" aria-pressed={selected} onClick={onClick}>
        {label}
      </Button>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">{initial ? `Sửa ${focusField ? MANDATE_FIELD_LABELS[focusField] : "ủy quyền"}` : "Đổi ủy quyền bằng một câu"}</CardTitle>
        <CardDescription>
          {initial
            ? "Kiểm tra lại rồi xác nhận."
            : "Viết như nói với người nhà, AgentGuard tách thành các giới hạn."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {initial ? null : (
          <div className="space-y-3">
            <Label htmlFor="mandate-sentence" className="sr-only">
              Mô tả ủy quyền bằng một câu
            </Label>
            <Textarea
              id="mandate-sentence"
              value={text}
              rows={3}
              className="text-base"
              placeholder="Ví dụ: Mua đồ gia dụng, tối đa 500k mỗi đơn, 1tr một tuần, chỉ shop đã xác minh, trên 300k thì hỏi tôi"
              aria-invalid={trimmed.length > MAX_SENTENCE_LENGTH}
              onChange={(event) => setText(event.target.value)}
            />
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm text-muted-foreground">Mẫu:</span>
              {EXAMPLE_SENTENCES.map((example) => (
                <Button
                  key={example.label}
                  type="button"
                  variant="outline"
                  size="sm"
                  data-testid="mandate-example"
                  title={example.sentence}
                  className="min-h-10 rounded-full"
                  onClick={() => setText(example.sentence)}
                >
                  {example.label}
                </Button>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              {trimmed.length > MAX_SENTENCE_LENGTH * 0.8 ? (
                <p
                  className={
                    trimmed.length > MAX_SENTENCE_LENGTH ? "text-sm text-destructive" : "text-sm text-muted-foreground"
                  }
                >
                  {trimmed.length}/1.000 ký tự
                </p>
              ) : (
                <span />
              )}
              <Button
                type="button"
                className="min-h-11 w-full bg-emerald-700 px-5 text-white hover:bg-emerald-800 sm:w-auto"
                onClick={parse}
                disabled={!canParse}
                aria-busy={parsing}
              >
                {parsing ? <Loader2 aria-hidden="true" className="animate-spin" /> : <Sparkles aria-hidden="true" />}
                {parsing ? "Đang tạo bản nháp…" : "Tạo bản nháp"}
              </Button>
            </div>
            {parseError ? (
              <Alert variant="destructive">
                <AlertDescription>{parseError}</AlertDescription>
              </Alert>
            ) : null}
          </div>
        )}

        {form ? (
          <div
            ref={formRef}
            className="grid gap-4 sm:grid-cols-2 [&>:not([data-field])]:sm:col-span-2 [&>[data-field=categories]]:sm:col-span-2 [&_[data-field]]:rounded-xl [&_[data-field]]:border [&_[data-field]]:border-border [&_[data-field]]:bg-card [&_[data-field]]:p-4 [&_[data-field]:has([aria-invalid=true])]:border-amber-400 [&_[data-field]:has([aria-invalid=true])]:bg-amber-50/50 [&_fieldset[data-field]>legend]:float-left [&_fieldset[data-field]>legend]:mb-3 [&_fieldset[data-field]>legend]:w-full [&_fieldset[data-field]>legend+*]:clear-left"
          >
            {notes ? (
              <div role="status" className="rounded-lg border bg-muted/50 px-3 py-2 text-sm">
                {notes}
              </div>
            ) : null}

            {(() => {
              const state = fieldState(form, "categories");
              return (
                <fieldset
                  className="space-y-2"
                  data-field="categories"
                  data-invalid={state.unresolved || errors.categories ? "true" : undefined}
                >
                  <legend className="mb-2 text-sm font-medium">Danh mục được mua</legend>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {CATEGORIES.map((category) => (
                      <Label key={category} className="gap-2 rounded-lg border px-3 py-2 font-normal">
                        <Checkbox
                          checked={form.values.categories.includes(category)}
                          aria-invalid={state.invalid}
                          onCheckedChange={(checked) =>
                            update({
                              categories: checked
                                ? [...form.values.categories, category]
                                : form.values.categories.filter((c) => c !== category),
                            })
                          }
                        />
                        {CATEGORY_LABELS[category]}
                      </Label>
                    ))}
                  </div>
                  {state.feedback}
                </fieldset>
              );
            })()}

            <div className="grid gap-5 md:grid-cols-2">
              {moneyField(form, "max_per_order", "Tối đa mỗi đơn (₫)")}
              {moneyField(form, "max_per_week", "Tối đa mỗi tuần (₫)")}
            </div>

            {(() => {
              const state = fieldState(form, "max_quantity_per_item");
              return (
                <div className="space-y-2" data-field="max_quantity_per_item">
                  <Label htmlFor="mandate-field-max_quantity_per_item">Số lượng tối đa mỗi món</Label>
                  <Input
                    id="mandate-field-max_quantity_per_item"
                    inputMode="numeric"
                    autoComplete="off"
                    value={form.values.max_quantity_per_item}
                    aria-invalid={state.invalid}
                    aria-describedby="mandate-help-max_quantity_per_item"
                    onChange={(event) => update({ max_quantity_per_item: event.target.value })}
                  />
                  <div className="flex flex-wrap gap-2">
                    {QUANTITY_CHIPS.map((n) =>
                      chipButton(String(n), form.values.max_quantity_per_item === String(n), () =>
                        update({ max_quantity_per_item: String(n) }),
                      ),
                    )}
                  </div>
                  {state.feedback}
                </div>
              );
            })()}

            {(() => {
              const state = fieldState(form, "merchant_policy");
              return (
                <fieldset
                  className="space-y-2"
                  data-field="merchant_policy"
                  data-invalid={state.unresolved || errors.merchant_policy ? "true" : undefined}
                >
                  <legend className="mb-2 text-sm font-medium">Cửa hàng được mua</legend>
                  <div className="flex flex-wrap gap-2">
                    {POLICIES.map((policy) => (
                      <Label key={policy} className="gap-2 rounded-lg border px-3 py-2 font-normal">
                        <input
                          type="radio"
                          name="mandate-merchant-policy"
                          className="size-4 accent-primary"
                          checked={form.values.merchant_policy === policy}
                          onChange={() => update({ merchant_policy: policy })}
                        />
                        {MERCHANT_POLICY_LABELS[policy]}
                      </Label>
                    ))}
                  </div>
                  {state.feedback}
                </fieldset>
              );
            })()}

            <div className="grid gap-5 md:grid-cols-2">{moneyField(form, "ask_above", "Hỏi lại tôi khi trên (₫)")}</div>

            {(() => {
              const state = fieldState(form, "expires_at");
              return (
                <div className="space-y-2" data-field="expires_at">
                  <Label htmlFor="mandate-field-expires_at">Có hiệu lực đến hết ngày</Label>
                  <Input
                    id="mandate-field-expires_at"
                    type="date"
                    min={vnToday(current)}
                    value={form.values.expires_at}
                    aria-invalid={state.invalid}
                    aria-describedby="mandate-help-expires_at"
                    onChange={(event) => update({ expires_at: event.target.value })}
                  />
                  <div className="flex flex-wrap gap-2">
                    {EXPIRY_CHIPS.map((days) =>
                      chipButton(`${days} ngày`, form.values.expires_at === vnDayFromToday(current, days), () =>
                        update({ expires_at: vnDayFromToday(current, days) }),
                      ),
                    )}
                  </div>
                  {state.feedback}
                </div>
              );
            })()}

            {submitError ? (
              <Alert variant="destructive">
                <AlertDescription>{submitError}</AlertDescription>
              </Alert>
            ) : null}

            <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
              <Button type="button" onClick={confirm} disabled={!confirmable || submitting} aria-busy={submitting} className="min-h-11 w-full bg-emerald-700 px-5 text-white hover:bg-emerald-800 sm:w-auto">
                {submitting ? <Loader2 aria-hidden="true" className="animate-spin" /> : <ShieldCheck aria-hidden="true" />}
                {submitting ? "Đang xác nhận…" : "Xác nhận ủy quyền"}
              </Button>
              <Button
                type="button"
                variant="outline"
                className="w-full sm:w-auto"
                onClick={() => update({ ...safeDefaults(current) })}
              >
                Dùng mặc định an toàn
              </Button>
              {onCancel ? (
                <Button type="button" variant="ghost" className="w-full sm:w-auto" onClick={onCancel}>
                  Hủy
                </Button>
              ) : null}
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
