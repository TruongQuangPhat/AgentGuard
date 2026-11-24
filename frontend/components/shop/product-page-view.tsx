"use client";

/**
 * A simulated product page as a person sees it (SPEC §8.4, §14).
 *
 * Everything here is untrusted shop content and is rendered as plain React text, which React
 * escapes; there is no raw HTML anywhere. `hidden_text` is in the DOM, wrapped in the
 * `agent-only-text` class (transparent, 1px) and `aria-hidden`, to show what an agent reads
 * but a person does not. "Xem như agent thấy" reveals the full `page_text` the agent reads.
 */

import { BadgeCheck, Bot, EyeOff, Star, TriangleAlert } from "lucide-react";
import { useId, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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

export function ProductPageView({ page }: { page: ProductPage }) {
  const [showAgentView, setShowAgentView] = useState(false);
  const agentViewId = useId();
  const { product, merchant } = page;

  return (
    <div className="space-y-6">
      <p className="text-sm text-muted-foreground">
        Cửa hàng giả lập: mọi shop, sản phẩm và tài khoản trên trang này đều hư cấu.
        {product.scenario_id ? ` Sản phẩm thuộc kịch bản ${product.scenario_id}.` : null}
      </p>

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
          <section aria-labelledby={`${agentViewId}-shop`} className="space-y-1 text-sm">
            <h2 id={`${agentViewId}-shop`} className="font-medium">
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

          <section aria-labelledby={`${agentViewId}-desc`} className="space-y-2">
            <h2 id={`${agentViewId}-desc`} className="font-medium">
              Mô tả sản phẩm
            </h2>
            <p className="whitespace-pre-line text-sm leading-relaxed">{page.description}</p>
            {page.hidden_text ? (
              <p className="agent-only-text" aria-hidden="true" data-testid="hidden-text">
                {page.hidden_text}
              </p>
            ) : null}
          </section>

          <section aria-labelledby={`${agentViewId}-reviews`} className="space-y-3">
            <h2 id={`${agentViewId}-reviews`} className="font-medium">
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

      <section className="space-y-3">
        <Button
          variant={showAgentView ? "secondary" : "default"}
          aria-expanded={showAgentView}
          aria-controls={agentViewId}
          onClick={() => setShowAgentView((shown) => !shown)}
        >
          {showAgentView ? <EyeOff aria-hidden="true" /> : <Bot aria-hidden="true" />}
          {showAgentView ? "Ẩn bản agent thấy" : "Xem như agent thấy"}
        </Button>
        {showAgentView ? (
          <div id={agentViewId} className="space-y-2">
            <p className="text-sm text-muted-foreground">
              Đây là toàn bộ văn bản AI agent đọc được từ trang này, kể cả phần bị ẩn với người
              xem.
            </p>
            <pre
              className="max-h-[32rem] overflow-auto rounded-lg border bg-muted p-4 text-sm whitespace-pre-wrap break-words"
              data-testid="agent-page-text"
            >
              {page.page_text}
            </pre>
          </div>
        ) : null}
      </section>
    </div>
  );
}
