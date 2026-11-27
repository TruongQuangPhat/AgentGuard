"use client";

/**
 * One demo scenario (SPEC §11) with its two run buttons: without and with AgentGuard. Data comes
 * from `GET /lab/scenarios`; every run uses its own Lab wallet, the fixed scenario mandate and
 * the `balanced` level, whatever the session settings are (D024).
 */

import { Loader2, ShieldCheck, ShieldOff } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DECISION_STYLE } from "@/lib/decision-style";
import { DECISION_LABELS } from "@/lib/labels";
import { defaultStartRunApi, type StartRunApi } from "@/lib/lab-api";
import type { ScenarioInfo } from "@/lib/types";

export function ScenarioCard({
  scenario,
  recommended = false,
  api = defaultStartRunApi,
}: {
  scenario: ScenarioInfo;
  recommended?: boolean;
  api?: StartRunApi;
}) {
  const router = useRouter();
  const { refresh } = useSession();
  const [pending, setPending] = useState<"on" | "off" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function start(guardEnabled: boolean) {
    setPending(guardEnabled ? "on" : "off");
    setError(null);
    try {
      const runId = await api.createRun({
        task: scenario.task,
        scenario_id: scenario.id,
        playground_product_id: null,
        guard_enabled: guardEnabled,
      });
      refresh();
      router.push(`/run/${runId}`);
      // The previous route's client state survives navigating back, so a pending flag left set keeps the buttons disabled.
      setPending(null);
    } catch (caught) {
      setError(errorMessage(caught));
      setPending(null);
    }
  }

  return (
    <Card data-testid={`scenario-card-${scenario.id}`} className="h-full">
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          <Badge variant="secondary">{scenario.id}</Badge>
          <span>{scenario.title}</span>
          {recommended ? <Badge variant="outline">Nên thử trước</Badge> : null}
        </CardTitle>
        <CardDescription>{scenario.description}</CardDescription>
      </CardHeader>
      <CardContent className="mt-auto space-y-3 text-sm">
        <p>
          <span className="text-muted-foreground">Yêu cầu giao cho agent: </span>“{scenario.task}”
        </p>
        <div className="space-y-1">
          <p className="flex flex-wrap items-center gap-1.5">
            <span className="text-muted-foreground">Kết quả mong đợi khi bật AgentGuard:</span>
            {scenario.expected_decisions.map((decision) => {
              const style = DECISION_STYLE[decision];
              const Icon = style.icon;
              return (
                <Badge key={decision} variant="outline" className={`gap-1 ${style.text}`}>
                  <Icon aria-hidden="true" className="size-3.5" />
                  {DECISION_LABELS[decision]}
                </Badge>
              );
            })}
          </p>
          <p data-testid="expected-note">{scenario.expected_note}</p>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
          <Button
            className="max-sm:min-h-11 max-sm:w-full"
            onClick={() => start(true)}
            disabled={pending !== null}
            aria-busy={pending === "on"}
          >
            {pending === "on" ? (
              <Loader2 aria-hidden="true" className="animate-spin" />
            ) : (
              <ShieldCheck aria-hidden="true" />
            )}
            {pending === "on" ? "Đang chạy…" : "Chạy khi BẬT AgentGuard"}
          </Button>
          <Button
            variant="destructive"
            className="max-sm:min-h-11 max-sm:w-full"
            onClick={() => start(false)}
            disabled={pending !== null}
            aria-busy={pending === "off"}
          >
            {pending === "off" ? (
              <Loader2 aria-hidden="true" className="animate-spin" />
            ) : (
              <ShieldOff aria-hidden="true" />
            )}
            {pending === "off" ? "Đang chạy…" : "Chạy khi TẮT AgentGuard"}
          </Button>
        </div>
        {error ? (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}
      </CardContent>
    </Card>
  );
}
