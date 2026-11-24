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
export default function ShopProductPage({ params }: PageProps<"/shop/[productId]">) {
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8">
      <Suspense fallback={<ProductSkeleton />}>
        {params.then(({ productId }) => (
          <ProductView key={productId} productId={productId} />
        ))}
      </Suspense>
    </main>
  );
}
