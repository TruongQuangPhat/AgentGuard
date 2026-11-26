"use client";

import { RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";

import { errorMessage } from "@/components/session-provider";
import { ProductPageView } from "@/components/shop/product-page-view";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getApi, unwrap } from "@/lib/api";
import type { ProductPage } from "@/lib/types";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const NOT_FOUND_MESSAGE =
  "Không tìm thấy sản phẩm này. Có thể đường dẫn sai hoặc sản phẩm thuộc một phiên khác.";

type State =
  | { status: "loading" }
  | { status: "ready"; page: ProductPage }
  | { status: "error"; message: string; retry: boolean };

async function fetchProduct(productId: string): Promise<ProductPage> {
  return unwrap(
    await getApi().client.GET("/shop/products/{product_id}", {
      params: { path: { product_id: productId } },
    }),
  );
}

export function ProductSkeleton() {
  return (
    <div aria-busy="true" aria-label="Đang tải trang sản phẩm" className="space-y-4">
      <Skeleton className="h-4 w-72" />
      <Skeleton className="h-48 w-full" />
      <Skeleton className="h-8 w-40" />
    </div>
  );
}

export function ProductView({ productId, from }: { productId: string; from?: string }) {
  const valid = UUID_PATTERN.test(productId);
  const [state, setState] = useState<State>(
    valid ? { status: "loading" } : { status: "error", message: NOT_FOUND_MESSAGE, retry: false },
  );
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!valid) return;
    let cancelled = false;
    fetchProduct(productId).then(
      (page) => {
        if (!cancelled) setState({ status: "ready", page });
      },
      (error: unknown) => {
        if (cancelled) return;
        const notFound = error instanceof ApiError && error.status === 404;
        setState({
          status: "error",
          message: notFound ? NOT_FOUND_MESSAGE : errorMessage(error),
          retry: !notFound,
        });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [productId, valid, attempt]);

  if (state.status === "loading") return <ProductSkeleton />;
  if (state.status === "error") {
    return (
      <Alert variant="destructive">
        <AlertTitle>Chưa mở được trang sản phẩm</AlertTitle>
        <AlertDescription className="space-y-3">
          <p>{state.message}</p>
          {state.retry ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setState({ status: "loading" });
                setAttempt((n) => n + 1);
              }}
            >
              <RefreshCw aria-hidden="true" />
              Thử lại
            </Button>
          ) : null}
        </AlertDescription>
      </Alert>
    );
  }
  return <ProductPageView page={state.page} from={from} />;
}
