import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/page-header";
import { PlaygroundView } from "@/components/playground/playground-view";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = {
  title: "Thử phá · AgentGuard",
};

/** Thử phá (SPEC §8.6, §14): write a product page with your own injection, then let the agent read it. */
export default function PlaygroundPage({ searchParams }: PageProps<"/playground">) {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 py-6 sm:py-10">
      <PageHeader
        title="Thử phá AgentGuard"
        description="Tự viết một trang sản phẩm, giấu lệnh cho AI agent trong đó, rồi xem AgentGuard có chặn được không."
      />
      <Suspense fallback={<Skeleton aria-busy="true" className="h-96 w-full" />}>
        {searchParams.then(({ page }) => (
          <PlaygroundView key={typeof page === "string" ? page : "new"} pageId={typeof page === "string" ? page : undefined} />
        ))}
      </Suspense>
    </main>
  );
}
