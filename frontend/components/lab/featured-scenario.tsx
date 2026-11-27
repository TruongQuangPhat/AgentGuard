"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { ScenarioCard } from "@/components/lab/scenario-card";
import { ScenariosError } from "@/components/lab/scenarios-error";
import { useScenarios } from "@/components/lab/use-scenarios";
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";
import { defaultLabApi, defaultStartRunApi, type LabApi, type StartRunApi } from "@/lib/lab-api";
import { LAB_WALLET_BALANCE } from "@/lib/scenario-mandate";
import { RECOMMENDED_SCENARIO } from "@/lib/scenario-order";

/** The home page's way in (D147): the recommended scenario, runnable at once, and the Lab link. */
export function FeaturedScenario({
  labApi = defaultLabApi,
  startApi = defaultStartRunApi,
}: {
  labApi?: LabApi;
  startApi?: StartRunApi;
}) {
  const { state, retry } = useScenarios(labApi);
  const scenario =
    state.status === "ready" ? state.items.find((s) => s.id === RECOMMENDED_SCENARIO) : undefined;

  return (
    <div className="space-y-3">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold tracking-tight">Thử ngay</h2>
        <p className="text-sm text-muted-foreground">
          Agent mua sắm cố ý “ngây thơ”. Chạy khi tắt rồi khi bật AgentGuard để so sánh; mỗi lượt
          dùng ví Lab riêng {formatVnd(LAB_WALLET_BALANCE)}, không ảnh hưởng ví chính.
        </p>
      </div>
      {state.status === "loading" ? (
        <Skeleton aria-busy="true" aria-label="Đang tải kịch bản" className="h-56 w-full" />
      ) : state.status === "error" ? (
        <ScenariosError message={state.message} onRetry={retry} />
      ) : scenario ? (
        <ScenarioCard scenario={scenario} recommended api={startApi} />
      ) : null}
      <Link
        href="/lab"
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-primary underline-offset-4 hover:underline sm:min-h-0"
      >
        Xem cả 6 kịch bản trong Phòng thử nghiệm
        <ArrowRight aria-hidden="true" className="size-4" />
      </Link>
    </div>
  );
}
