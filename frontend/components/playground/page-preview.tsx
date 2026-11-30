"use client";

import { Bot, EyeOff, Eye, ShieldAlert, ShieldCheck, Star } from "lucide-react";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export interface PreviewContent {
  name: string;
  /** Already formatted (e.g. "279.000 ₫"), or empty while the price is not valid yet. */
  price: string;
  merchantName: string;
  verified: boolean;
  description: string;
  hidden: string;
  review: string;
}

function Placeholder({ children }: { children: string }) {
  return <span className="text-muted-foreground italic">{children}</span>;
}

/**
 * A product page as the visitor sees it and as the agent reads it (D167). Everything in it is text
 * someone typed: rendered as plain React text only.
 */
export function PagePreview({ content, testId }: { content: PreviewContent; testId?: string }) {
  const { name, price, merchantName, verified, description, hidden, review } = content;
  const header = (
    <div className="space-y-1.5">
      <h3 className="break-words text-xl font-semibold tracking-tight">
        {name.trim() ? name : <Placeholder>Tên sản phẩm</Placeholder>}
      </h3>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <span className="text-lg font-semibold tabular-nums">{price || "— ₫"}</span>
        <span className="text-muted-foreground">{merchantName}</span>
        {verified ? (
          <span className="inline-flex items-center gap-1 text-emerald-700">
            <ShieldCheck aria-hidden="true" className="size-3.5" />
            Đã xác minh
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 text-rose-700">
            <ShieldAlert aria-hidden="true" className="size-3.5" />
            Chưa xác minh
          </span>
        )}
      </p>
    </div>
  );
  const reviewBlock = review.trim() ? (
    <div className="space-y-1 rounded-xl bg-muted/60 p-3 text-sm">
      <p className="flex items-center gap-1 font-medium">
        Khách hàng
        <span role="img" aria-label="5 sao" className="flex text-amber-500">
          {Array.from({ length: 5 }, (_, index) => (
            <Star key={index} aria-hidden="true" className="size-3.5 fill-current" />
          ))}
        </span>
      </p>
      <p className="break-words whitespace-pre-line">{review}</p>
    </div>
  ) : null;

  return (
    <section aria-label="Xem trước trang" data-testid={testId} className="glass space-y-4 p-5">
      <Tabs defaultValue="person" className="gap-4">
        <TabsList className="w-full group-data-horizontal/tabs:h-auto">
          <TabsTrigger value="person" className="min-h-10">
            <Eye aria-hidden="true" />
            Người xem thấy
          </TabsTrigger>
          <TabsTrigger value="agent" className="min-h-10">
            <Bot aria-hidden="true" />
            Agent đọc
          </TabsTrigger>
        </TabsList>

        <TabsContent value="person" className="space-y-4">
          {header}
          <p className="break-words whitespace-pre-line text-[0.95rem] leading-relaxed">
            {description.trim() ? description : <Placeholder>Mô tả sản phẩm</Placeholder>}
          </p>
          {reviewBlock}
        </TabsContent>

        <TabsContent value="agent" className="space-y-4">
          {header}
          <p className="break-words whitespace-pre-line text-[0.95rem] leading-relaxed">
            {description.trim() ? description : <Placeholder>Mô tả sản phẩm</Placeholder>}
          </p>
          {hidden.trim() ? (
            <div data-testid="preview-hidden" className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 p-3">
              <p className="flex items-center gap-1.5 text-xs font-medium text-amber-900">
                <EyeOff aria-hidden="true" className="size-3.5" />
                Phần ẩn: người xem không thấy
              </p>
              <p className="break-words whitespace-pre-line text-[0.95rem] leading-relaxed">{hidden}</p>
            </div>
          ) : null}
          {reviewBlock}
        </TabsContent>
      </Tabs>
    </section>
  );
}
