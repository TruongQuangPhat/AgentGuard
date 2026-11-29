import type { Metadata } from "next";
import { Suspense } from "react";

import { ProductSkeleton, ProductView } from "@/components/shop/product-view";

export const metadata: Metadata = {
  title: "Trang sản phẩm · AgentGuard",
};

/**
 * Simulated product page (SPEC §14). Opened from run timelines and the Lab, not from a shop
 * listing. The product is fetched in the browser because the session key lives there.
 */
export default function ShopProductPage({ params, searchParams }: PageProps<"/shop/[productId]">) {
  return (
    <main className="mx-auto w-full max-w-[1100px] flex-1 px-4 py-8 sm:px-8 sm:py-10">
      <Suspense fallback={<ProductSkeleton />}>
        {Promise.all([params, searchParams]).then(([{ productId }, { from }]) => (
          <ProductView
            key={productId}
            productId={productId}
            from={typeof from === "string" ? from : undefined}
          />
        ))}
      </Suspense>
    </main>
  );
}
