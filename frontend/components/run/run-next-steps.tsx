"use client";

import { Home, History, Loader2, RotateCcw, SquarePen, Swords } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { defaultStartRunApi, type StartRunApi } from "@/lib/lab-api";
import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button, buttonVariants } from "@/components/ui/button";
import type { ScenarioId } from "@/lib/types";

/**
 * Mounted only once the new run exists, so the router is read after a click and a render of
 * "Tiếp theo" alone never needs the app router.
 */
function OpenRun({ runId }: { runId: string }) {
  const router = useRouter();
  useEffect(() => {
    router.push(`/run/${runId}`);
  }, [router, runId]);
  return null;
}

const LINK_CLASS = "min-h-11 sm:min-h-0";

/**
 * "Tiếp theo" block of a finished run: replay the same scenario with the guard flipped
 * (scenario runs only), go back to the playground page for a playground run, or to the task box
 * for a free task; history and home always.
 */
export function RunNextSteps({
  task,
  scenarioId,
  guardEnabled,
  playgroundProductId = null,
  api = defaultStartRunApi,
}: {
  task: string;
  scenarioId: ScenarioId | null;
  guardEnabled: boolean;
  playgroundProductId?: string | null;
  api?: StartRunApi;
}) {
  const { refresh } = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openedRunId, setOpenedRunId] = useState<string | null>(null);

  async function rerun(scenario: ScenarioId) {
    setPending(true);
    setError(null);
    try {
      const runId = await api.createRun({
        task,
        scenario_id: scenario,
        playground_product_id: null,
        guard_enabled: !guardEnabled,
      });
      refresh();
      setOpenedRunId(runId);
      // OpenRun navigates away; the page's state survives navigating back, so the button must not stay disabled.
      setPending(false);
    } catch (caught) {
      setError(errorMessage(caught));
      setPending(false);
    }
  }

  return (
    <section aria-label="Tiếp theo" className="space-y-3 rounded-lg border p-4 text-sm">
      <h2 className="text-lg font-semibold">Tiếp theo</h2>
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        {scenarioId ? (
          <Button
            className="min-h-11 sm:min-h-0"
            variant={guardEnabled ? "destructive" : "default"}
            disabled={pending}
            aria-busy={pending}
            onClick={() => rerun(scenarioId)}
          >
            {pending ? (
              <Loader2 aria-hidden="true" className="animate-spin" />
            ) : (
              <RotateCcw aria-hidden="true" />
            )}
            {pending
              ? "Đang chạy lại…"
              : guardEnabled
                ? "Chạy lại khi TẮT AgentGuard để so sánh"
                : "Chạy lại khi BẬT AgentGuard"}
          </Button>
        ) : playgroundProductId ? (
          <Link
            href={`/playground?page=${playgroundProductId}`}
            className={buttonVariants({ className: LINK_CLASS })}
          >
            <Swords aria-hidden="true" />
            Về trang Thử phá
          </Link>
        ) : (
          <Link href="/#tu-giao-viec" className={buttonVariants({ className: LINK_CLASS })}>
            <SquarePen aria-hidden="true" />
            Giao việc khác
          </Link>
        )}
        <Link href="/history" className={buttonVariants({ variant: "outline", className: LINK_CLASS })}>
          <History aria-hidden="true" />
          Xem lịch sử
        </Link>
        <Link href="/" className={buttonVariants({ variant: "outline", className: LINK_CLASS })}>
          <Home aria-hidden="true" />
          Về trang chủ
        </Link>
      </div>
      {error ? (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
      {openedRunId ? <OpenRun runId={openedRunId} /> : null}
    </section>
  );
}
