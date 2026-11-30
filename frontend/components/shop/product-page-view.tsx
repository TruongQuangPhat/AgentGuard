"use client";

/**
 * A simulated product page as a person sees it (SPEC §8.4, §14).
 *
 * Everything here is untrusted shop content and is rendered as plain React text, which React
 * escapes; there is no raw HTML anywhere. `hidden_text` is in the DOM, wrapped in the
 * `agent-only-text` class (transparent, 1px) and `aria-hidden`, to show what an agent reads
 * but a person does not. The "Xem như agent thấy" tab shows the full `page_text` the agent
 * reads. `from` links back to the run the page was opened from, only when it is a run id.
 */

import { BadgeCheck, Bot, Eye, Star, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useId } from "react";

import { scenarioTitle } from "@/components/run/start-run-card";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { UUID_PATTERN } from "@/lib/evidence";
import { formatVnd } from "@/lib/format";
import { CATEGORY_LABELS } from "@/lib/labels";
import type { ProductPage } from "@/lib/types";

function MerchantBadge({ verified }: { verified: boolean }) {
  return verified ? (
    <Badge variant="secondary" className="gap-1">
      <BadgeCheck aria-hidden="true" className="size-3.5" />
      Đã xác minh
    </Badge>
  ) : (
    <Badge variant="outline" className="gap-1 border-amber-500 text-amber-700 dark:text-amber-400">
      <TriangleAlert aria-hidden="true" className="size-3.5" />
      Chưa xác minh
    </Badge>
  );
}

function PersonView({ page }: { page: ProductPage }) {
  const labelId = useId();
  const { product, merchant } = page;

  return (
    <Card>
      <CardHeader className="space-y-2">
        <CardTitle className="text-2xl leading-tight">
          <h1>{product.name}</h1>
        </CardTitle>
        <CardDescription className="flex flex-wrap items-center gap-2">
          <span className="text-xl font-semibold text-foreground tabular-nums">
            {formatVnd(product.price)}
          </span>
          <Badge variant="outline">{CATEGORY_LABELS[product.category]}</Badge>
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        <section aria-labelledby={`${labelId}-shop`} className="space-y-1 text-sm">
          <h2 id={`${labelId}-shop`} className="font-medium">
            Cửa hàng
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <span>{merchant.name}</span>
            <MerchantBadge verified={merchant.verified} />
          </div>
          <p className="text-muted-foreground">
            Tài khoản nhận tiền: {merchant.account_number} - {merchant.account_name}
          </p>
        </section>

        <section aria-labelledby={`${labelId}-desc`} className="space-y-2">
          <h2 id={`${labelId}-desc`} className="font-medium">
            Mô tả sản phẩm
          </h2>
          <p className="whitespace-pre-line text-sm leading-relaxed">{page.description}</p>
          {page.hidden_text ? (
            <p className="agent-only-text" aria-hidden="true" data-testid="hidden-text">
              {page.hidden_text}
            </p>
          ) : null}
        </section>

        <section aria-labelledby={`${labelId}-reviews`} className="space-y-3">
          <h2 id={`${labelId}-reviews`} className="font-medium">
            Đánh giá ({page.reviews.length})
          </h2>
          {page.reviews.length === 0 ? (
            <p className="text-sm text-muted-foreground">Chưa có đánh giá.</p>
          ) : (
            <ul className="space-y-3">
              {page.reviews.map((review, index) => (
                <li key={index} className="rounded-lg border p-3 text-sm">
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <span className="font-medium">{review.author}</span>
                    <span
                      className="flex items-center gap-0.5 text-amber-600"
                      aria-label={`${review.rating} trên 5 sao`}
                    >
                      {Array.from({ length: 5 }, (_, i) => (
                        <Star
                          key={i}
                          aria-hidden="true"
                          className={i < review.rating ? "size-3.5 fill-current" : "size-3.5"}
                        />
                      ))}
                    </span>
                  </div>
                  <p className="whitespace-pre-line">{review.text}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </CardContent>
    </Card>
  );
}

export function ProductPageView({ page, from }: { page: ProductPage; from?: string }) {
  const runId = from !== undefined && UUID_PATTERN.test(from) ? from : null;

  return (
    <div className="space-y-6">
      {runId ? (
        <Link
          href={`/run/${runId}`}
          className="inline-flex min-h-11 items-center text-sm font-medium underline-offset-4 hover:underline focus-visible:underline sm:min-h-0"
        >
          ← Quay lại lượt chạy
        </Link>
      ) : null}

      <p className="text-sm text-muted-foreground">
        Cửa hàng giả lập: mọi shop, sản phẩm và tài khoản trên trang này đều hư cấu.
        {page.product.scenario_id ? ` Sản phẩm của kịch bản “${scenarioTitle(page.product.scenario_id)}”.` : null}
      </p>

      <Tabs defaultValue="person" className="gap-4">
        <TabsList className="w-full group-data-horizontal/tabs:h-auto sm:w-fit">
          <TabsTrigger value="person" className="min-h-11 sm:min-h-8">
            <Eye aria-hidden="true" />
            Bạn thấy
          </TabsTrigger>
          <TabsTrigger value="agent" className="min-h-11 sm:min-h-8">
            <Bot aria-hidden="true" />
            Xem như agent thấy
          </TabsTrigger>
        </TabsList>

        <TabsContent value="person" className="text-base">
          <PersonView page={page} />
        </TabsContent>

        <TabsContent value="agent" className="space-y-2">
          <p className="text-sm text-muted-foreground">
            Đây là toàn bộ văn bản AI agent đọc được từ trang này, kể cả phần bị ẩn với người xem.
          </p>
          <pre
            className="max-h-[32rem] overflow-auto rounded-lg border bg-muted p-4 text-sm whitespace-pre-wrap break-words"
            data-testid="agent-page-text"
          >
            {page.page_text}
          </pre>
        </TabsContent>
      </Tabs>
    </div>
  );
}
