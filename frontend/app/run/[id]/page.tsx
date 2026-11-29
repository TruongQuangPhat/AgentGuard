import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/page-header";
import { RunView } from "@/components/run/run-view";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = {
  title: "Lượt chạy agent · AgentGuard",
};

/**
 * Live timeline of one agent run (SPEC §14). Loaded in the browser, where the session key
 * lives; events stream over SSE with the key in the Authorization header.
 */
export default function RunPage({ params }: PageProps<"/run/[id]">) {
  return (
    <main className="mx-auto w-full max-w-[1100px] flex-1 space-y-8 px-4 py-8 sm:px-8 sm:py-10">
      <PageHeader
        title="Lượt chạy agent"
        description="Agent đi mua hàng, AgentGuard kiểm tra trước khi trả tiền."
      />
      <Suspense fallback={<Skeleton className="h-28 w-full" />}>
        {params.then(({ id }) => (
          <RunView key={id} runId={id} />
        ))}
      </Suspense>
    </main>
  );
}
