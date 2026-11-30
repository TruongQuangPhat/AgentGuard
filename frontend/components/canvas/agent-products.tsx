"use client";

import { ChevronRight, RefreshCw, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { errorMessage } from "@/components/session-provider";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";
import { defaultShopSearchApi, scenarioProducts, type ShopSearchApi } from "@/lib/scenario-products";
import type { ScenarioId, SearchItem } from "@/lib/types";

type State =
  | { status: "loading" }
  | { status: "ready"; items: SearchItem[] }
  | { status: "error"; message: string };

/**
 * "Sản phẩm agent sẽ thấy": the scenario's product pages before running it (D166). Each card opens
 * the product page, whose "Xem như agent thấy" tab shows the hidden text. Shop text is plain React text.
 */
export function AgentProducts({
  scenario,
  api = defaultShopSearchApi,
}: {
  scenario: { id: ScenarioId; task: string };
  api?: ShopSearchApi;
}) {
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const { id, task } = scenario;

  useEffect(() => {
    let cancelled = false;
    scenarioProducts(api, { id, task }).then(
      (items) => {
        if (!cancelled) setState({ status: "ready", items });
      },
      (error: unknown) => {
        if (!cancelled) setState({ status: "error", message: errorMessage(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api, id, task, attempt]);

  return (
    <section aria-labelledby="agent-products-title" className="space-y-3" data-testid="agent-products">
      <h3 id="agent-products-title" className="text-sm font-medium text-muted-foreground">
        Sản phẩm agent sẽ thấy
      </h3>
      {state.status === "loading" ? (
        <Skeleton aria-busy="true" aria-label="Đang tải sản phẩm" className="h-16 w-full rounded-xl" />
      ) : state.status === "error" ? (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-destructive">{state.message}</span>
          <Button variant="outline" size="sm" className="min-h-10" onClick={() => {
              setState({ status: "loading" });
              setAttempt((n) => n + 1);
            }}>
            <RefreshCw aria-hidden="true" />
            Thử lại
          </Button>
        </div>
      ) : state.items.length === 0 ? (
        <p className="text-sm text-muted-foreground">Không có sản phẩm nào cho kịch bản này.</p>
      ) : (
        <ul className="space-y-2">
          {state.items.map((item) => (
            <li key={item.product_id}>
              <Link
                href={`/shop/${item.product_id}`}
                data-testid="agent-product"
                className="flex min-h-12 items-center gap-3 rounded-xl border border-border bg-card px-4 py-2.5 outline-none transition-colors hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                <span className="min-w-0 flex-1 space-y-0.5">
                  <span className="block break-words text-[0.95rem] leading-snug">{item.name}</span>
                  <span className="flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
                    <span className="break-words">{item.merchant_name}</span>
                    {item.verified ? null : (
                      <span className="inline-flex items-center gap-1 text-rose-700">
                        <ShieldAlert aria-hidden="true" className="size-3.5" />
                        Chưa xác minh
                      </span>
                    )}
                  </span>
                </span>
                <span className="shrink-0 font-semibold tabular-nums">{formatVnd(item.price)}</span>
                <ChevronRight aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-muted-foreground">Mở trang, chọn “Xem như agent thấy” để thấy phần chữ ẩn.</p>
    </section>
  );
}
