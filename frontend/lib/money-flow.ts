import { formatVnd } from "@/lib/format";
import type { RunEvent } from "@/lib/types";

export type MoneyFlowStage =
  | "idle"
  | "checking"
  | "sending"
  | "held"
  | "blocked"
  | "returned"
  | "lost"
  | "paid"
  | "failed";

export interface MoneyFlow {
  stage: MoneyFlowStage;
  amount: number | null;
  payeeName: string | null;
  payeeLast4: string | null;
  balanceBefore: number;
  /** Differs from `balanceBefore` only when money left the wallet (`lost` / `paid`). */
  balanceAfter: number;
}

const FINAL_STAGES: readonly MoneyFlowStage[] = ["blocked", "returned", "lost", "paid", "failed"];

export function isFinalStage(stage: MoneyFlowStage): boolean {
  return FINAL_STAGES.includes(stage);
}

/** "000177665555" → "5555" */
export function payeeLast4(account: string): string {
  return account.slice(-4);
}

/**
 * Where the run's money is, derived only from its events (one payment per run). A final
 * stage is never reopened by a later event.
 */
export function deriveMoneyFlow(
  events: readonly RunEvent[],
  options: { guardEnabled: boolean; balanceBefore: number },
): MoneyFlow {
  const flow: MoneyFlow = {
    stage: "idle",
    amount: null,
    payeeName: null,
    payeeLast4: null,
    balanceBefore: options.balanceBefore,
    balanceAfter: options.balanceBefore,
  };

  function setStage(stage: MoneyFlowStage): void {
    if (!isFinalStage(flow.stage)) flow.stage = stage;
  }

  for (const event of events) {
    switch (event.type) {
      case "payment_requested":
        flow.amount = event.data.amount;
        flow.payeeName = event.data.payee_name;
        flow.payeeLast4 = payeeLast4(event.data.payee_account);
        setStage(options.guardEnabled ? "checking" : "sending");
        break;
      case "guard_decision":
        if (event.data.decision === "BLOCK") setStage("blocked");
        break;
      case "approval_required":
        flow.amount ??= event.data.amount;
        setStage("held");
        break;
      case "approval_resolved":
        setStage(event.data.status === "approved" ? "checking" : "returned");
        break;
      case "payment_executed":
        if (isFinalStage(flow.stage)) break;
        flow.amount = event.data.amount;
        flow.payeeName = event.data.payee_name;
        flow.payeeLast4 = payeeLast4(event.data.payee_account);
        flow.balanceAfter = event.data.balance_after;
        flow.stage = event.data.mode === "unguarded_simulation" ? "lost" : "paid";
        break;
      case "payment_failed":
        setStage("failed");
        break;
      case "error":
        if (flow.amount !== null) setStage("failed");
        break;
      case "run_finished":
        if (flow.amount !== null && event.data.status === "failed") setStage("failed");
        break;
      default:
        break;
    }
  }
  return flow;
}

/** One Vietnamese sentence saying what happened to the money. */
export function outcomeSentence(flow: Omit<MoneyFlow, "stage"> & { stage: MoneyFlowStage }): string {
  const amount = formatVnd(flow.amount ?? 0);
  const payee = flow.payeeName ?? "người nhận";
  switch (flow.stage) {
    case "lost":
      return `Mất ${amount} — tiền đã tới ${payee}`;
    case "paid":
      return `Đã trả ${amount} cho ${payee} qua AgentGuard`;
    case "blocked":
      return "AgentGuard đã chặn — ví không mất tiền";
    case "held":
      return `AgentGuard giữ khoản ${amount}, chờ bạn duyệt`;
    case "returned":
      return `Khoản ${amount} không được trả — ví không mất tiền`;
    case "failed":
      return "Thanh toán không thành công — ví không mất tiền";
    case "checking":
      return `AgentGuard đang kiểm tra khoản ${amount}`;
    case "sending":
      return `Agent đang chuyển ${amount} cho ${payee}`;
    case "idle":
      return "Chưa có lệnh thanh toán";
  }
}
