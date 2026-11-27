"use client";

import { FlaskConical, Wallet } from "lucide-react";
import Link from "next/link";

import { ScenarioCard } from "@/components/lab/scenario-card";
import { ScenariosError } from "@/components/lab/scenarios-error";
import { useScenarios } from "@/components/lab/use-scenarios";
import { Skeleton } from "@/components/ui/skeleton";
import { formatVnd } from "@/lib/format";
import { defaultLabApi, defaultStartRunApi, type LabApi, type StartRunApi } from "@/lib/lab-api";
import { PROTECTION_LEVEL_LABELS } from "@/lib/labels";
import { LAB_WALLET_BALANCE, scenarioMandateSentence } from "@/lib/scenario-mandate";
import { RECOMMENDED_SCENARIO } from "@/lib/scenario-order";

/** What every scenario run uses, so nobody wonders why their own settings do not apply. */
export function LabRules() {
  return (
    <aside
      aria-label="Điều kiện của mỗi lượt kịch bản"
      className="space-y-2 rounded-lg border bg-muted/40 p-4 text-sm"
      data-testid="lab-rules"
    >
      <p className="flex items-start gap-2 font-medium">
        <Wallet aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        Mỗi lượt dùng một ví Lab riêng {formatVnd(LAB_WALLET_BALANCE)}, ủy quyền cố định của kịch bản
        và mức {PROTECTION_LEVEL_LABELS.balanced}. Ví chính, ủy quyền và mức bảo vệ của bạn không bị
        ảnh hưởng.
      </p>
      <p className="text-muted-foreground">Ủy quyền của kịch bản: {scenarioMandateSentence()}</p>
    </aside>
  );
}

export function LabView({
  labApi = defaultLabApi,
  startApi = defaultStartRunApi,
}: {
  labApi?: LabApi;
  startApi?: StartRunApi;
}) {
  const { state, retry } = useScenarios(labApi);

  return (
    <div className="space-y-6">
      <LabRules />
      {state.status === "loading" ? (
        <div aria-busy="true" aria-label="Đang tải kịch bản" className="grid gap-4 sm:grid-cols-2">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-56 w-full" />
          ))}
        </div>
      ) : state.status === "error" ? (
        <ScenariosError message={state.message} onRetry={retry} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {state.items.map((scenario) => (
            <ScenarioCard
              key={scenario.id}
              scenario={scenario}
              recommended={scenario.id === RECOMMENDED_SCENARIO}
              api={startApi}
            />
          ))}
        </div>
      )}
      <p className="flex items-start gap-2 text-sm text-muted-foreground">
        <FlaskConical aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <span>
          Muốn tự viết lệnh chèn vào một trang sản phẩm?{" "}
          <Link
            href="/playground"
            className="inline-flex min-h-11 items-center text-primary underline-offset-4 hover:underline sm:min-h-0"
          >
            Thử phá AgentGuard
          </Link>
        </span>
      </p>
    </div>
  );
}
