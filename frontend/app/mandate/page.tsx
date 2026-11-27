import type { Metadata } from "next";
import { Suspense } from "react";

import { MandateWorkspace } from "@/components/mandate/mandate-workspace";
import { PageHeader } from "@/components/page-header";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = {
  title: "Ủy quyền · AgentGuard",
};

/** Spending mandate (SPEC §9.4): read back as a sentence, edited by chip or rewritten in words. */
export default function MandatePage() {
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 space-y-6 px-4 py-8">
      <PageHeader
        title="Ủy quyền chi tiêu"
        description="Quy định agent được mua gì, tối đa bao nhiêu và khi nào phải hỏi lại bạn. AgentGuard kiểm tra mọi khoản thanh toán theo ủy quyền này."
      />
      {/* The editor reads the current time for expiry checks, so it renders at request time, not at prerender. */}
      <Suspense fallback={<Skeleton className="h-40 w-full" />}>
        <MandateWorkspace />
      </Suspense>
    </main>
  );
}
