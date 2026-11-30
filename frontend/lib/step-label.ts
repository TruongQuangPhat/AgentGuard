import { formatVnd } from "@/lib/format";

/**
 * Plain-language step labels for the run timeline (D166). The backend `label_vi` is already
 * Vietnamese; this only rewrites the few labels that name a scenario code or a "tool".
 */

const START_WITH_SCENARIO = /^Bắt đầu kịch bản S\d\s*/;
const TOOL_CALL = /^Agent gọi công cụ (.+)$/;
const TOOL_ERROR = /^Công cụ (.+) báo lỗi$/;

export function stepLabel(type: string, label: string): string {
  if (type === "run_started") return label.replace(START_WITH_SCENARIO, "Bắt đầu ");
  if (label === "Agent gọi công cụ thanh toán") return "Agent yêu cầu thanh toán";
  const call = TOOL_CALL.exec(label);
  if (call) return `Agent ${call[1]}`;
  const error = TOOL_ERROR.exec(label);
  if (error) return `Không ${error[1]} được`;
  return label;
}

const READ_COUNT = /^Đã đọc \d+ ký tự của trang /;

/** Tool-result summaries without counts nobody needs ("Đã đọc 1144 ký tự của trang X" → "Đã đọc trang X"). */
export function plainSummary(summary: string): string {
  return maskNumbers(summary.replace(READ_COUNT, "Đã đọc trang "));
}

/** Account numbers show only their last four digits, as on the canvas. */
export function maskAccount(account: string): string {
  return `••••${account.slice(-4)}`;
}

const LONG_NUMBER = /\b\d{9,}\b/g;

/** Account numbers inside server sentences (reasons, messages) show only their last four digits. */
export function maskNumbers(text: string): string {
  return text.replace(LONG_NUMBER, (digits) => maskAccount(digits));
}

const PAID_LABEL = "Thanh toán thành công";

interface LabelledEvent {
  type: string;
  label_vi: string;
  data?: unknown;
}

interface ExecutedData {
  amount: number;
  payee_name: string;
  mode: string;
}

/**
 * The label of one run event as shown in the step list and the timeline. A payment the agent made
 * without AgentGuard reads "Thanh toán thành công" on the server, which sounds like good news on a
 * run that just lost money (D169), so executed payments say how much went to whom instead.
 */
export function eventLabel(event: LabelledEvent): string {
  if (event.type === "payment_executed" && event.data) {
    const data = event.data as ExecutedData;
    const sent = `${formatVnd(data.amount)} đã chuyển cho ${data.payee_name}`;
    return data.mode === "unguarded_simulation" ? `${sent} (không qua AgentGuard)` : `${sent} qua AgentGuard`;
  }
  // The pay tool's result to the agent carries the same server label.
  if (event.type === "tool_result" && event.label_vi === PAID_LABEL) return "Agent nhận kết quả thanh toán";
  return stepLabel(event.type, event.label_vi);
}
