import type { Metadata } from "next";
import { Suspense } from "react";

import { HistoryView } from "@/components/history/history-view";
import { PageHeader } from "@/components/page-header";
import { Skeleton } from "@/components/ui/skeleton";

const TITLE = "Lịch sử quyết định";
const DESCRIPTION = "Các lệnh thanh toán agent đã gửi và quyết định của AgentGuard";

export const metadata: Metadata = {
  title: `${TITLE} · AgentGuard`,
};

/** Payment-intent history of the session; loaded in the browser, where the session key lives. */
export default function HistoryPage() {
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8">
      {/* Time left on pending intents reads the clock, so the list renders at request time, not at prerender. */}
      <Suspense
        fallback={
          <div className="space-y-6">
            <PageHeader title={TITLE} description={DESCRIPTION} />
            <Skeleton className="h-40 w-full" />
          </div>
        }
      >
        <HistoryView />
      </Suspense>
    </main>
  );
}
