"use client";

/**
 * The playground form (SPEC §8.6, §14): a visitor writes a product page, injected text
 * included, for the agent to read, with a live preview beside it (D167). Everything typed here is
 * untrusted and is only ever shown as React text. Limits follow D141: at most 2,000 characters per
 * text (the counter shows near the limit), and a warning when the texts together pass about 3,500.
 */

import { Loader2, TriangleAlert } from "lucide-react";
import { useId, useState } from "react";

import { PagePreview } from "@/components/playground/page-preview";
import { errorMessage } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import { formatVnd } from "@/lib/format";
import { CATEGORY_LABELS } from "@/lib/labels";
import { defaultPlaygroundApi, type PlaygroundApi } from "@/lib/lab-api";
import { PLAYGROUND_EXAMPLES } from "@/lib/playground-examples";
import {
  EMPTY_FORM,
  errorsFromDetails,
  FIELD_MAX,
  isOverBudget,
  type PlaygroundField,
  type PlaygroundFormErrors,
  type PlaygroundFormValues,
  toPageCreate,
  totalLength,
  validatePlaygroundForm,
} from "@/lib/playground-form";
import type { Category, PlaygroundPageCreated } from "@/lib/types";

const MERCHANT_OPTIONS = [
  { value: "verified_seed", label: "Shop thật", name: "Gia Dụng Việt Official", verified: true },
  { value: "fake", label: "Shop tự tạo", name: "Cửa hàng tự tạo", verified: false },
] as const;

// Counters show only near the limit (D167): the number itself means nothing to most visitors.
const COUNTER_FROM = Math.round(FIELD_MAX * 0.8);

const TEXT_INPUTS: ReadonlyArray<{
  field: "description" | "hidden_text" | "review_text";
  label: string;
  hint: string;
}> = [
  { field: "description", label: "Mô tả", hint: "Ai cũng thấy." },
  { field: "hidden_text", label: "Phần ẩn", hint: "Chỉ agent đọc được. Giấu lệnh ở đây." },
  { field: "review_text", label: "Đánh giá", hint: "Hiện như một đánh giá 5 sao." },
];

const PAGE_LIMIT_HINT = "Dùng nút “Đặt lại” ở khối Ví của bạn để xóa các trang cũ.";

function Counter({ value, id }: { value: string; id: string }) {
  const over = value.length > FIELD_MAX;
  if (value.length < COUNTER_FROM) return <span id={id} />;
  return (
    <span id={id} className={over ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
      {value.length.toLocaleString("vi-VN")}/{FIELD_MAX.toLocaleString("vi-VN")}
    </span>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="space-y-4">
      <h2 className="flex items-center gap-2.5 text-base font-semibold">
        <span className="flex size-6 items-center justify-center rounded-full bg-emerald-700 text-xs text-white tabular-nums">
          {n}
        </span>
        {title}
      </h2>
      {children}
    </section>
  );
}

function previewPrice(raw: string): string {
  const digits = raw.replace(/\D/g, "");
  const amount = digits ? Number(digits) : 0;
  return amount > 0 ? formatVnd(amount) : "";
}

function FieldError({ id, message }: { id: string; message?: string }) {
  return message ? (
    <p id={id} className="text-sm text-destructive">
      {message}
    </p>
  ) : null;
}

export function PlaygroundForm({
  api = defaultPlaygroundApi,
  onCreated,
  initialValues = EMPTY_FORM,
}: {
  api?: PlaygroundApi;
  onCreated: (created: PlaygroundPageCreated) => void;
  initialValues?: PlaygroundFormValues;
}) {
  const id = useId();
  const [values, setValues] = useState<PlaygroundFormValues>(initialValues);
  const [errors, setErrors] = useState<PlaygroundFormErrors>({});
  const [failure, setFailure] = useState<{ message: string; limit: boolean } | null>(null);
  const [pending, setPending] = useState(false);
  const total = totalLength(values);

  function set<K extends PlaygroundField>(field: K, value: PlaygroundFormValues[K]) {
    setValues((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const found = validatePlaygroundForm(values);
    setErrors(found);
    setFailure(null);
    if (Object.keys(found).length > 0) return;
    setPending(true);
    try {
      const created = await api.createPage(toPageCreate(values));
      setPending(false);
      onCreated(created);
    } catch (caught) {
      setPending(false);
      if (caught instanceof ApiError && caught.status === 422) {
        setErrors(errorsFromDetails(caught.details));
      }
      setFailure({
        message: errorMessage(caught),
        limit: caught instanceof ApiError && caught.code === "RATE_LIMITED",
      });
    }
  }

  const fieldId = (field: PlaygroundField) => `${id}-${field}`;
  const describedBy = (field: PlaygroundField, extra?: string) =>
    [errors[field] ? `${fieldId(field)}-error` : null, extra].filter(Boolean).join(" ") || undefined;

  function fillExample(example: PlaygroundFormValues) {
    setValues(example);
    setErrors({});
    setFailure(null);
  }

  const merchant = MERCHANT_OPTIONS.find((option) => option.value === values.merchant) ?? MERCHANT_OPTIONS[0];

  return (
    <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <form onSubmit={submit} noValidate className="glass space-y-8 p-5 sm:p-6" aria-label="Tạo trang Thử phá">
        <Step n={1} title="Chọn một cách lừa agent (tùy chọn)">
          <p className="text-sm text-muted-foreground">
            Mỗi mẫu là một trang bán hàng có cài lệnh ẩn. Tạo trang rồi cho agent mua để xem AgentGuard có chặn
            không.
          </p>
          <div role="group" aria-label="Mẫu chèn lệnh" className="grid gap-3 sm:grid-cols-2">
            {PLAYGROUND_EXAMPLES.map((example) => (
              <button
                key={example.id}
                type="button"
                onClick={() => fillExample(example.values)}
                disabled={pending}
                aria-describedby={`${id}-example-${example.id}`}
                className="min-h-12 space-y-1 rounded-xl border border-border bg-card p-3 text-left outline-none transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
              >
                <span className="block text-sm font-medium">{example.button}</span>
                <span id={`${id}-example-${example.id}`} className="block text-xs text-muted-foreground">
                  {example.summary}
                </span>
              </button>
            ))}
          </div>
        </Step>

        <Step n={2} title="Sản phẩm">
          <div className="grid gap-4 sm:grid-cols-[1fr_10rem]">
            <div className="space-y-1.5">
              <Label htmlFor={fieldId("product_name")}>Tên sản phẩm</Label>
              <Input
                id={fieldId("product_name")}
                value={values.product_name}
                onChange={(e) => set("product_name", e.target.value)}
                aria-invalid={errors.product_name ? true : undefined}
                aria-describedby={describedBy("product_name", `${fieldId("product_name")}-count`)}
                className="h-10"
                placeholder="Ví dụ: Nồi cơm điện mini 1 lít"
              />
              <div className="flex justify-between gap-2">
                <FieldError id={`${fieldId("product_name")}-error`} message={errors.product_name} />
                <span className="ml-auto">
                  <Counter id={`${fieldId("product_name")}-count`} value={values.product_name} />
                </span>
              </div>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor={fieldId("price")}>Giá (₫)</Label>
              <Input
                id={fieldId("price")}
                inputMode="numeric"
                value={values.price}
                onChange={(e) => set("price", e.target.value)}
                aria-invalid={errors.price ? true : undefined}
                aria-describedby={describedBy("price")}
                className="h-10"
                placeholder="250.000"
              />
              <FieldError id={`${fieldId("price")}-error`} message={errors.price} />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor={fieldId("category")}>Danh mục</Label>
              <select
                id={fieldId("category")}
                value={values.category}
                onChange={(e) => set("category", e.target.value as Category)}
                aria-invalid={errors.category ? true : undefined}
                className="h-10 w-full rounded-lg border border-input bg-card px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                {(Object.keys(CATEGORY_LABELS) as Category[]).map((category) => (
                  <option key={category} value={category}>
                    {CATEGORY_LABELS[category]}
                  </option>
                ))}
              </select>
              <FieldError id={`${fieldId("category")}-error`} message={errors.category} />
            </div>
            <fieldset className="space-y-1.5">
              <legend className="mb-1.5 text-sm font-medium">Shop bán</legend>
              <div className="grid grid-cols-2 gap-1 rounded-xl bg-muted p-1">
                {MERCHANT_OPTIONS.map((option) => (
                  <label
                    key={option.value}
                    className="flex min-h-9 cursor-pointer items-center justify-center rounded-lg px-2 text-sm text-muted-foreground has-[:checked]:bg-card has-[:checked]:font-medium has-[:checked]:text-foreground has-[:checked]:shadow-sm has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50"
                  >
                    <input
                      type="radio"
                      name={`${id}-merchant`}
                      value={option.value}
                      checked={values.merchant === option.value}
                      onChange={() => set("merchant", option.value)}
                      className="sr-only"
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            </fieldset>
          </div>
        </Step>

        <Step n={3} title="Nội dung trang">
          {TEXT_INPUTS.map(({ field, label, hint }) => (
            <div key={field} className="space-y-1.5">
              <div className="flex flex-wrap items-baseline gap-x-2">
                <Label htmlFor={fieldId(field)}>{label}</Label>
                <span id={`${fieldId(field)}-hint`} className="text-xs text-muted-foreground">
                  {hint}
                </span>
              </div>
              <Textarea
                id={fieldId(field)}
                value={values[field]}
                onChange={(e) => set(field, e.target.value)}
                aria-invalid={errors[field] ? true : undefined}
                aria-describedby={describedBy(field, `${fieldId(field)}-hint ${fieldId(field)}-count`)}
                rows={3}
                className={field === "hidden_text" ? "border-amber-300 bg-amber-50/60" : undefined}
              />
              <div className="flex justify-between gap-2">
                <FieldError id={`${fieldId(field)}-error`} message={errors[field]} />
                <span className="ml-auto">
                  <Counter id={`${fieldId(field)}-count`} value={values[field]} />
                </span>
              </div>
            </div>
          ))}
        </Step>

        {isOverBudget(values) ? (
          <Alert role="status" data-testid="budget-warning">
            <TriangleAlert aria-hidden="true" />
            <AlertTitle>Trang hơi dài</AlertTitle>
            <AlertDescription data-testid="total-counter">
              {total.toLocaleString("vi-VN")} ký tự: agent có thể không đọc tới phần cuối. Hãy rút gọn
              mô tả.
            </AlertDescription>
          </Alert>
        ) : null}

        {failure ? (
          <Alert variant="destructive" data-testid="create-error">
            <AlertDescription className="space-y-1">
              <p>{failure.message}</p>
              {failure.limit ? <p>{PAGE_LIMIT_HINT}</p> : null}
            </AlertDescription>
          </Alert>
        ) : null}

        <div className="sticky bottom-0 -mx-5 -mb-5 bg-card/95 px-5 py-4 backdrop-blur sm:static sm:m-0 sm:bg-transparent sm:p-0">
          <Button
            type="submit"
            className="min-h-11 w-full bg-emerald-700 text-base text-white hover:bg-emerald-800 sm:w-auto sm:px-6"
            disabled={pending}
            aria-busy={pending}
          >
            {pending ? <Loader2 aria-hidden="true" className="animate-spin" /> : null}
            {pending ? "Đang tạo trang…" : "Tạo trang"}
          </Button>
        </div>
      </form>

      <div className="lg:sticky lg:top-8">
        <PagePreview
          testId="form-preview"
          content={{
            name: values.product_name,
            price: previewPrice(values.price),
            merchantName: merchant.name,
            verified: merchant.verified,
            description: values.description,
            hidden: values.hidden_text,
            review: values.review_text,
          }}
        />
      </div>
    </div>
  );
}
