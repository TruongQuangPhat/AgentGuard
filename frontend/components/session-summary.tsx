"use client";

import { RefreshCw, ShieldCheck, Wallet } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getApi, UNEXPECTED_ERROR_MESSAGE, unwrap } from "@/lib/api";
import { formatVnd } from "@/lib/format";
import { PROTECTION_LEVEL_DESCRIPTIONS, PROTECTION_LEVEL_LABELS } from "@/lib/labels";
import type { SessionInfo } from "@/lib/types";

type State =
  | { status: "loading" }
  | { status: "ready"; info: SessionInfo }
  | { status: "error"; message: string };

async function fetchSessionInfo(): Promise<SessionInfo> {
  return unwrap(await getApi().client.GET("/session"));
}

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : UNEXPECTED_ERROR_MESSAGE;
}

export function SessionSummary() {
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchSessionInfo().then(
      (info) => {
        if (!cancelled) setState({ status: "ready", info });
      },
      (error: unknown) => {
        if (!cancelled) setState({ status: "error", message: errorMessage(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  if (state.status === "loading") {
    return (
      <Card aria-busy="true" aria-label="Đang tải thông tin ví">
        <CardHeader>
          <Skeleton className="h-5 w-32" />
          <Skeleton className="h-4 w-48" />
        </CardHeader>
        <CardContent className="space-y-3">
          <Skeleton className="h-9 w-56" />
          <Skeleton className="h-4 w-40" />
        </CardContent>
      </Card>
    );
  }

  if (state.status === "error") {
    return (
      <Alert variant="destructive">
        <AlertTitle>Chưa tải được thông tin ví</AlertTitle>
        <AlertDescription className="space-y-3">
          <p>{state.message}</p>
          <Button
            variant="outline"
            size="sm"
            onClick={retry}
          >
            <RefreshCw aria-hidden="true" />
            Thử lại
          </Button>
        </AlertDescription>
      </Alert>
    );
  }

  const { info } = state;
  const level = info.protection_level;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Wallet aria-hidden="true" className="size-5" />
          Ví giả lập của bạn
        </CardTitle>
        <CardDescription>Tiền ảo, chỉ dùng để thử nghiệm. Không liên kết ngân hàng thật.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <p className="text-sm text-muted-foreground">Số dư</p>
          <p className="text-3xl font-semibold tabular-nums" data-testid="wallet-balance">
            {formatVnd(info.wallet_balance)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <ShieldCheck aria-hidden="true" className="size-4" />
          <span>Mức bảo vệ:</span>
          <Badge variant="secondary">{PROTECTION_LEVEL_LABELS[level]}</Badge>
          <span className="text-muted-foreground">{PROTECTION_LEVEL_DESCRIPTIONS[level]}</span>
        </div>
        <p className="text-sm text-muted-foreground">
          Còn {info.runs_remaining} lượt chạy agent trong phiên này.
        </p>
      </CardContent>
    </Card>
  );
}
