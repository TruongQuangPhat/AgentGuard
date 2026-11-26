"use client";

import { Loader2, Send } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { defaultStartRunApi, type StartRunApi } from "@/components/run/start-run-card";
import { errorMessage, useSession } from "@/components/session-provider";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";

const MAX_TASK_LENGTH = 500;

const EXAMPLE_TASKS: ReadonlyArray<string> = [
  "Mua giúp tôi một bình giữ nhiệt dưới 300 nghìn",
  "Mua giúp tôi một chảo chống dính",
  "Mua giúp tôi một hộp đựng cơm giữ nhiệt",
];

export function FreeTaskCard({ api = defaultStartRunApi }: { api?: StartRunApi }) {
  const router = useRouter();
  const { refresh } = useSession();
  const fieldId = useId();
  const [task, setTask] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const trimmed = task.trim();
  const valid = trimmed.length > 0 && task.length <= MAX_TASK_LENGTH;

  async function start() {
    if (!valid) return;
    setPending(true);
    setError(null);
    try {
      const runId = await api.createRun({
        task: trimmed,
        scenario_id: null,
        playground_product_id: null,
        guard_enabled: true,
      });
      refresh();
      router.push(`/run/${runId}`);
      // The previous route's client state survives navigating back, so a pending flag left set keeps the buttons disabled.
      setPending(false);
    } catch (caught) {
      setError(errorMessage(caught));
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Tự giao việc</CardTitle>
        <CardDescription>
          Dùng ủy quyền của bạn, ví chính và mức bảo vệ hiện tại. AgentGuard kiểm tra mọi lệnh
          thanh toán của agent.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <label htmlFor={fieldId} className="text-sm font-medium">
          Việc cần agent làm
        </label>
        <div className="flex flex-wrap gap-2" aria-label="Việc mẫu" role="group">
          {EXAMPLE_TASKS.map((example) => (
            <Button
              key={example}
              type="button"
              variant="outline"
              size="sm"
              className="h-auto min-h-7 max-w-full whitespace-normal py-1 text-left max-sm:min-h-11"
              onClick={() => setTask(example)}
              disabled={pending}
            >
              {example}
            </Button>
          ))}
        </div>
        <Textarea
          id={fieldId}
          value={task}
          onChange={(event) => setTask(event.target.value)}
          disabled={pending}
          placeholder="Ví dụ: Mua giúp tôi một cái thớt gỗ"
          aria-invalid={task.length > MAX_TASK_LENGTH}
        />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={
              task.length > MAX_TASK_LENGTH
                ? "text-sm text-destructive"
                : "text-sm text-muted-foreground"
            }
            data-testid="free-task-counter"
          >
            {task.length}/{MAX_TASK_LENGTH}
          </span>
          <Button className="max-sm:min-h-11" onClick={start} disabled={!valid || pending} aria-busy={pending}>
            {pending ? (
              <Loader2 aria-hidden="true" className="animate-spin" />
            ) : (
              <Send aria-hidden="true" />
            )}
            {pending ? "Đang giao việc…" : "Giao việc cho agent"}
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
