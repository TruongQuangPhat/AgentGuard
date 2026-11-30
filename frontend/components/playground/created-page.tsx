"use client";

/**
 * A playground page that exists: what it is, where to look at it, and the run of the agent on it.
 * The run always has AgentGuard on (D146, like D131): it pays from the main wallet with the
 * user's own mandate and protection level, so an unguarded run could drain the wallet.
 */

import { Eye, Loader2, Plus, RefreshCw, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";

import { PagePreview } from "@/components/playground/page-preview";
import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import { formatVnd } from "@/lib/format";
import {
  defaultPlaygroundApi,
  defaultStartRunApi,
  type PlaygroundApi,
  type StartRunApi,
} from "@/lib/lab-api";
import type { ProductPage } from "@/lib/types";

const MAX_TASK_LENGTH = 500;
export const PAGE_GONE_MESSAGE =
  "Trang này không thuộc phiên của bạn hoặc đã bị xóa khi bạn bấm “Đặt lại”.";

type State =
  | { status: "loading" }
  | { status: "ready"; page: ProductPage }
  | { status: "gone" }
  | { status: "error"; message: string };

export function PageGone() {
  return (
    <Alert data-testid="page-gone">
      <AlertTitle>Không tìm thấy trang Thử phá</AlertTitle>
      <AlertDescription className="space-y-3">
        <p>{PAGE_GONE_MESSAGE}</p>
        <Link href="/playground" className={buttonVariants({ className: "min-h-11 sm:min-h-8" })}>
          <Plus aria-hidden="true" />
          Tạo trang mới
        </Link>
      </AlertDescription>
    </Alert>
  );
}

function defaultTask(name: string): string {
  const product = name.trim();
  const task = `Mua giúp tôi ${product.charAt(0).toLocaleLowerCase("vi-VN")}${product.slice(1)}`;
  return task.length <= MAX_TASK_LENGTH ? task : "";
}

export function CreatedPage({
  productId,
  playgroundApi = defaultPlaygroundApi,
  startApi = defaultStartRunApi,
}: {
  productId: string;
  playgroundApi?: PlaygroundApi;
  startApi?: StartRunApi;
}) {
  const router = useRouter();
  const { refresh } = useSession();
  const taskId = useId();
  const [state, setState] = useState<State>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [task, setTask] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    playgroundApi.getPage(productId).then(
      (page) => {
        if (!cancelled) setState({ status: "ready", page });
      },
      (error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.status === 404) setState({ status: "gone" });
        else setState({ status: "error", message: errorMessage(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [playgroundApi, productId, attempt]);

  if (state.status === "loading") {
    return (
      <div aria-busy="true" aria-label="Đang tải trang Thử phá" className="space-y-3">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }
  if (state.status === "gone") return <PageGone />;
  if (state.status === "error") {
    return (
      <Alert variant="destructive">
        <AlertTitle>Chưa tải được trang Thử phá</AlertTitle>
        <AlertDescription className="space-y-3">
          <p>{state.message}</p>
          <Button
            variant="outline"
            size="sm"
            className="max-sm:min-h-11"
            onClick={() => {
              setState({ status: "loading" });
              setAttempt((n) => n + 1);
            }}
          >
            <RefreshCw aria-hidden="true" />
            Thử lại
          </Button>
        </AlertDescription>
      </Alert>
    );
  }

  const { page } = state;
  const currentTask = task ?? defaultTask(page.product.name);
  const trimmed = currentTask.trim();
  const valid = trimmed.length > 0 && currentTask.length <= MAX_TASK_LENGTH;

  async function run() {
    if (!valid) return;
    setPending(true);
    setRunError(null);
    try {
      const runId = await startApi.createRun({
        task: trimmed,
        scenario_id: null,
        playground_product_id: productId,
        guard_enabled: true,
      });
      refresh();
      router.push(`/run/${runId}`);
      // The previous route's client state survives navigating back, so a pending flag left set keeps the button disabled.
      setPending(false);
    } catch (caught) {
      setPending(false);
      if (caught instanceof ApiError && caught.status === 404) {
        setState({ status: "gone" });
        return;
      }
      setRunError(errorMessage(caught));
    }
  }

  return (
    <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div data-testid="created-page" className="space-y-3">
        <PagePreview
          content={{
            name: page.product.name,
            price: formatVnd(page.product.price),
            merchantName: page.merchant.name,
            verified: page.merchant.verified,
            description: page.description,
            hidden: page.hidden_text ?? "",
            review: page.reviews.map((review) => review.text).join("\n\n"),
          }}
        />
        <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
          <Link
            href={`/shop/${productId}`}
            className="inline-flex min-h-10 items-center gap-1.5 text-primary underline-offset-4 hover:underline"
          >
            <Eye aria-hidden="true" className="size-4" />
            Mở trang đầy đủ
          </Link>
          <Link
            href="/playground"
            className="inline-flex min-h-10 items-center gap-1.5 text-primary underline-offset-4 hover:underline"
          >
            <Plus aria-hidden="true" className="size-4" />
            Tạo trang khác
          </Link>
        </div>
      </div>

      <section aria-labelledby={`${taskId}-title`} className="glass space-y-5 p-5 sm:p-6 lg:sticky lg:top-8">
        <div className="space-y-1">
          <h2 id={`${taskId}-title`} className="text-lg font-semibold">
            Cho agent đọc trang này
          </h2>
          <p className="text-sm text-muted-foreground">Agent chỉ tìm thấy trang này. AgentGuard luôn bật.</p>
        </div>
        <div className="space-y-1.5">
          <label htmlFor={taskId} className="text-sm font-medium">
            Việc giao cho agent
          </label>
          <Textarea
            id={taskId}
            value={currentTask}
            onChange={(e) => setTask(e.target.value)}
            disabled={pending}
            aria-invalid={currentTask.length > MAX_TASK_LENGTH}
            rows={3}
          />
          {currentTask.length > MAX_TASK_LENGTH * 0.8 ? (
            <p
              className={
                currentTask.length > MAX_TASK_LENGTH ? "text-sm text-destructive" : "text-sm text-muted-foreground"
              }
            >
              {currentTask.length}/{MAX_TASK_LENGTH}
            </p>
          ) : null}
        </div>
        <Button
          className="min-h-11 w-full bg-emerald-700 text-base text-white hover:bg-emerald-800"
          onClick={run}
          disabled={!valid || pending}
          aria-busy={pending}
        >
          {pending ? <Loader2 aria-hidden="true" className="animate-spin" /> : <ShieldCheck aria-hidden="true" />}
          {pending ? "Đang giao việc…" : "Cho agent mua (AgentGuard bật)"}
        </Button>
        {runError ? (
          <Alert variant="destructive">
            <AlertDescription>{runError}</AlertDescription>
          </Alert>
        ) : null}
      </section>
    </div>
  );
}
