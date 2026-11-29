"use client";

/**
 * Payment-intent history (SPEC §14): the items waiting for the user's approval and the full list.
 * The payment token that an approval of an API intent returns lives only in this component's
 * state, so a reload drops it; it is never written to storage, the URL or the console.
 */

import { Check, Copy, KeyRound, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { defaultHistoryApi, type HistoryApi } from "@/components/history/history-api";
import { IntentItem, formatTime } from "@/components/history/intent-item";
import { PageHeader } from "@/components/page-header";
import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiError } from "@/lib/api";
import { groupByDay } from "@/lib/day-groups";
import type { PaymentIntentSummary } from "@/lib/types";

type TabId = "pending" | "all";

type ListState =
  | { status: "loading" }
  | { status: "ready"; items: PaymentIntentSummary[] }
  | { status: "error"; message: string };

interface IssuedToken {
  token: string;
  expiresAt: string | null;
}

interface Notice {
  tone: "info" | "error";
  text: string;
}

const CLOCK_TICK_MS = 30_000;

function isStale(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    ((error.status === 409 && error.code === "INVALID_STATE") ||
      (error.status === 404 && error.code === "NOT_FOUND"))
  );
}

function TokenBlock({ issued }: { issued: IssuedToken }) {
  const [copy, setCopy] = useState<"idle" | "done" | "failed">("idle");

  async function copyToken() {
    try {
      await navigator.clipboard.writeText(issued.token);
      setCopy("done");
    } catch {
      setCopy("failed");
    }
  }

  return (
    <Alert data-testid="payment-token">
      <KeyRound aria-hidden="true" />
      <AlertTitle>Payment token (chỉ hiện một lần)</AlertTitle>
      <AlertDescription className="space-y-2">
        <code className="block break-all rounded bg-muted p-2 text-xs text-foreground">
          {issued.token}
        </code>
        <p>
          Dùng với POST /wallet/execute trong 5 phút
          {issued.expiresAt ? `; hết hạn lúc ${formatTime(issued.expiresAt)}` : ""}. Tải lại trang là
          token biến mất.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void copyToken()}>
            {copy === "done" ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
            {copy === "done" ? "Đã sao chép" : "Sao chép"}
          </Button>
          {copy === "failed" ? (
            <span role="status">Không sao chép được, hãy chọn token rồi sao chép thủ công.</span>
          ) : null}
        </div>
      </AlertDescription>
    </Alert>
  );
}

function EmptyState({ tab }: { tab: TabId }) {
  if (tab === "pending") {
    return (
      <div className="space-y-2 rounded-lg border border-dashed p-6 text-center" data-testid="empty-state">
        <p className="font-medium">Không có khoản nào chờ bạn duyệt.</p>
        <Link href="/#kich-ban" className="text-primary underline-offset-4 hover:underline">
          Chạy thử kịch bản “Mua hàng hợp lệ nhưng vượt ngưỡng hỏi”
        </Link>
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-dashed p-6 text-center" data-testid="empty-state">
      <p className="font-medium">Chưa có lệnh thanh toán nào.</p>
    </div>
  );
}

export function HistoryView({
  api = defaultHistoryApi,
  now = () => Date.now(),
}: {
  api?: HistoryApi;
  now?: () => number;
}) {
  const { refresh: refreshSession } = useSession();
  const [tab, setTab] = useState<TabId>("pending");
  const [state, setState] = useState<ListState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [issued, setIssued] = useState<IssuedToken | null>(null);
  const [tick, setTick] = useState(now());

  useEffect(() => {
    let cancelled = false;
    api.list(tab === "pending" ? "pending_approval" : undefined).then(
      (items) => {
        if (!cancelled) setState({ status: "ready", items });
      },
      (error: unknown) => {
        if (!cancelled) setState({ status: "error", message: errorMessage(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api, tab, attempt]);

  useEffect(() => {
    const timer = setInterval(() => setTick(now()), CLOCK_TICK_MS);
    return () => clearInterval(timer);
  }, [now]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  function retry() {
    setState({ status: "loading" });
    reload();
  }

  function changeTab(next: TabId) {
    if (next === tab) return;
    setState({ status: "loading" });
    setNotice(null);
    setTab(next);
  }

  async function resolve(item: PaymentIntentSummary, approved: boolean) {
    setBusyId(item.intent_id);
    setNotice(null);
    try {
      const result = await api.resolve(item.intent_id, approved);
      if (result.payment_token) {
        setIssued({ token: result.payment_token, expiresAt: result.token_expires_at });
      }
      setNotice({
        tone: "info",
        text: !approved
          ? "Đã từ chối khoản thanh toán."
          : result.payment_token
            ? "Đã đồng ý khoản thanh toán."
            : item.run_id
              ? "Đã đồng ý khoản thanh toán; agent sẽ tiếp tục lượt chạy."
              : "Đã đồng ý khoản thanh toán.",
      });
      refreshSession();
      reload();
    } catch (caught) {
      setNotice({ tone: "error", text: errorMessage(caught) });
      if (isStale(caught)) reload();
    } finally {
      setBusyId(null);
    }
  }

  let body;
  if (state.status === "loading") {
    body = (
      <div aria-busy="true" aria-label="Đang tải lịch sử" className="space-y-3">
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  } else if (state.status === "error") {
    body = (
      <Alert variant="destructive">
        <AlertTitle>Chưa tải được lịch sử</AlertTitle>
        <AlertDescription className="space-y-3">
          <p>{state.message}</p>
          <Button variant="outline" size="sm" onClick={retry}>
            <RefreshCw aria-hidden="true" />
            Thử lại
          </Button>
        </AlertDescription>
      </Alert>
    );
  } else if (state.items.length === 0) {
    body = <EmptyState tab={tab} />;
  } else {
    body = (
      <div className="space-y-10 pt-4">
        {groupByDay(state.items, tick).map((group) => (
          <section
            key={group.key}
            aria-label={`${group.label}, ${group.day} ${group.monthYear}`}
            className="grid gap-4 sm:grid-cols-[8rem_1fr] sm:gap-8"
            data-testid="day-group"
          >
            <header className="flex items-baseline gap-3 sm:flex-col sm:items-start sm:gap-0.5">
              <span className="text-4xl font-semibold leading-none tabular-nums sm:text-5xl">
                {group.day}
              </span>
              <div className="text-sm">
                <p className="font-medium text-foreground">{group.label}</p>
                <p className="text-muted-foreground">{group.monthYear}</p>
                <p className="text-muted-foreground">{group.countLabel}</p>
              </div>
            </header>
            <ul className="min-w-0 space-y-3">
              {group.items.map((item) => (
                <IntentItem
                  key={item.intent_id}
                  item={item}
                  now={tick}
                  busy={busyId === item.intent_id}
                  onResolve={resolve}
                />
              ))}
            </ul>
          </section>
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title="Lịch sử quyết định"
        description="Mọi khoản agent muốn trả và AgentGuard đã quyết định ra sao."
        action={
          <Button variant="outline" size="sm" className="max-sm:min-h-11" onClick={retry}>
            <RefreshCw aria-hidden="true" />
            Làm mới
          </Button>
        }
      />
      {notice ? (
        <p
          role={notice.tone === "error" ? "alert" : "status"}
          className={notice.tone === "error" ? "text-destructive" : "text-foreground"}
        >
          {notice.text}
        </p>
      ) : null}
      {issued ? <TokenBlock issued={issued} /> : null}
      <Tabs value={tab} onValueChange={(value) => changeTab(value as TabId)}>
        <TabsList className="w-full max-w-sm max-sm:group-data-horizontal/tabs:h-auto">
          <TabsTrigger value="pending" className="max-sm:min-h-11">
            Chờ duyệt
          </TabsTrigger>
          <TabsTrigger value="all" className="max-sm:min-h-11">
            Tất cả
          </TabsTrigger>
        </TabsList>
        <TabsContent value="pending">{tab === "pending" ? body : null}</TabsContent>
        <TabsContent value="all">{tab === "all" ? body : null}</TabsContent>
      </Tabs>
    </div>
  );
}
