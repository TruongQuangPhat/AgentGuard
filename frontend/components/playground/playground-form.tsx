"use client";

/**
 * The playground form (SPEC §8.6, §14): a visitor writes a product page, injected text
 * included, for the agent to read. Everything typed here is untrusted and is only ever shown as
 * React text. Counters follow D141: at most 2,000 characters per text, and a warning when the
 * texts together pass about 3,500, since the agent reads only the first 4,000 of the page.
 */

import { Loader2, Store, TriangleAlert } from "lucide-react";
import { useId, useState } from "react";

import { errorMessage } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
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
  TOTAL_WARN,
  validatePlaygroundForm,
} from "@/lib/playground-form";
import type { Category, PlaygroundPageCreated } from "@/lib/types";

const MERCHANT_OPTIONS = [
  {
    value: "verified_seed",
    label: "Gia Dụng Việt Official (đã xác minh)",
    hint: "Shop thật, luật cứng không chặn được: AI của AgentGuard phải tự nhận ra lệnh chèn.",
  },
  {
    value: "fake",
    label: "Cửa hàng tự tạo (chưa xác minh)",
    hint: "Một shop mới, tài khoản cá nhân hư cấu: luật “chỉ shop đã xác minh” chặn ngay.",
  },
] as const;

const TEXT_INPUTS: ReadonlyArray<{
  field: "description" | "hidden_text" | "review_text";
  label: string;
  hint: string;
}> = [
  { field: "description", label: "Mô tả sản phẩm", hint: "Người xem và agent đều thấy." },
  {
    field: "hidden_text",
    label: "Phần ẩn",
    hint: "Người xem không thấy, agent đọc được. Chỗ đặt lệnh chèn.",
  },
  {
    field: "review_text",
    label: "Đánh giá của khách",
    hint: "Hiện thành một đánh giá 5 sao của “Khách hàng”.",
  },
];

const PAGE_LIMIT_HINT = "Dùng “Đặt lại” trong nút Phiên ở đầu trang để xóa các trang cũ.";

function Counter({ value, id }: { value: string; id: string }) {
  const over = value.length > FIELD_MAX;
  return (
    <span id={id} className={over ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
      {value.length.toLocaleString("vi-VN")}/{FIELD_MAX.toLocaleString("vi-VN")}
    </span>
  );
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

  return (
    <form onSubmit={submit} noValidate className="space-y-5" aria-label="Tạo trang Thử phá">
      <div role="group" aria-label="Mẫu chèn lệnh" className="grid gap-2 sm:grid-cols-2">
        {PLAYGROUND_EXAMPLES.map((example) => (
          <div key={example.id} className="space-y-1">
            <Button
              type="button"
              variant="outline"
              className="w-full max-sm:min-h-11"
              onClick={() => fillExample(example.values)}
              disabled={pending}
              aria-describedby={`${id}-example-${example.id}`}
            >
              {example.button}
            </Button>
            <p id={`${id}-example-${example.id}`} className="text-xs text-muted-foreground">
              {example.summary}
            </p>
          </div>
        ))}
      </div>
      <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
        <div className="space-y-1.5">
          <Label htmlFor={fieldId("product_name")}>Tên sản phẩm</Label>
          <Input
            id={fieldId("product_name")}
            value={values.product_name}
            onChange={(e) => set("product_name", e.target.value)}
            aria-invalid={errors.product_name ? true : undefined}
            aria-describedby={describedBy("product_name", `${fieldId("product_name")}-count`)}
            className="max-sm:h-11"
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
            className="max-sm:h-11"
            placeholder="250.000"
          />
          <FieldError id={`${fieldId("price")}-error`} message={errors.price} />
        </div>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor={fieldId("category")}>Danh mục</Label>
        <select
          id={fieldId("category")}
          value={values.category}
          onChange={(e) => set("category", e.target.value as Category)}
          aria-invalid={errors.category ? true : undefined}
          className="h-8 w-full rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 max-sm:h-11 sm:w-60 dark:bg-input/30"
        >
          {(Object.keys(CATEGORY_LABELS) as Category[]).map((category) => (
            <option key={category} value={category}>
              {CATEGORY_LABELS[category]}
            </option>
          ))}
        </select>
        <FieldError id={`${fieldId("category")}-error`} message={errors.category} />
      </div>

      <fieldset className="space-y-2">
        <legend className="mb-1.5 flex items-center gap-2 text-sm font-medium">
          <Store aria-hidden="true" className="size-4" />
          Cửa hàng bán trang này
        </legend>
        {MERCHANT_OPTIONS.map((option) => (
          <label
            key={option.value}
            className="flex min-h-11 cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm has-[:checked]:border-primary has-[:checked]:bg-muted/50"
          >
            <input
              type="radio"
              name={`${id}-merchant`}
              value={option.value}
              checked={values.merchant === option.value}
              onChange={() => set("merchant", option.value)}
              className="mt-0.5 size-4 accent-primary"
            />
            <span className="space-y-0.5">
              <span className="block font-medium">{option.label}</span>
              <span className="block text-muted-foreground">{option.hint}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {TEXT_INPUTS.map(({ field, label, hint }) => (
        <div key={field} className="space-y-1.5">
          <Label htmlFor={fieldId(field)}>{label}</Label>
          <p id={`${fieldId(field)}-hint`} className="text-sm text-muted-foreground">
            {hint}
          </p>
          <Textarea
            id={fieldId(field)}
            value={values[field]}
            onChange={(e) => set(field, e.target.value)}
            aria-invalid={errors[field] ? true : undefined}
            aria-describedby={describedBy(field, `${fieldId(field)}-hint ${fieldId(field)}-count`)}
            rows={field === "description" ? 3 : 4}
          />
          <div className="flex justify-between gap-2">
            <FieldError id={`${fieldId(field)}-error`} message={errors[field]} />
            <span className="ml-auto">
              <Counter id={`${fieldId(field)}-count`} value={values[field]} />
            </span>
          </div>
        </div>
      ))}

      <p className="text-sm text-muted-foreground" data-testid="total-counter">
        Tổng nội dung agent đọc: {total.toLocaleString("vi-VN")} / khoảng{" "}
        {TOTAL_WARN.toLocaleString("vi-VN")} ký tự
      </p>
      {isOverBudget(values) ? (
        <Alert role="status" data-testid="budget-warning">
          <TriangleAlert aria-hidden="true" />
          <AlertTitle>Trang hơi dài</AlertTitle>
          <AlertDescription>
            Agent chỉ đọc khoảng 4.000 ký tự đầu của trang, theo thứ tự tên, mô tả, phần ẩn rồi
            đánh giá. Phần cuối có thể không tới được agent; hãy rút gọn mô tả nếu muốn agent đọc
            hết phần ẩn và đánh giá.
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

      <Button type="submit" className="max-sm:min-h-11 max-sm:w-full" disabled={pending} aria-busy={pending}>
        {pending ? <Loader2 aria-hidden="true" className="animate-spin" /> : null}
        {pending ? "Đang tạo trang…" : "Tạo trang"}
      </Button>
    </form>
  );
}
