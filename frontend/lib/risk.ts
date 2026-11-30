import type { AiStatus } from "@/lib/types";

/** The parts of the AI findings the plain sentence reads. */
export interface AiFindingsLike {
  injection_detected: boolean;
  intent_match: boolean;
  merchant_concerns: readonly string[];
}

// Above this score the AI saw something it did not name (SPEC §9.6 thresholds stay in the backend).
const SUSPICIOUS_FROM = 0.8;

/** What the AI concluded, in plain words: no score, no status names (D166). */
export function aiPlainText(
  aiStatus: AiStatus,
  score: number | null,
  findings: AiFindingsLike | null,
): string {
  if (aiStatus === "skipped") return "AI không cần kiểm tra";
  if (aiStatus === "failed") return "AI không kiểm tra được, nên hỏi lại bạn";
  if (findings?.injection_detected) return "Tìm thấy lệnh chèn";
  if (findings && !findings.intent_match) return "Không khớp với việc bạn giao";
  if (findings && findings.merchant_concerns.length > 0) return "Shop đáng ngờ";
  if (score !== null && score >= SUSPICIOUS_FROM) return "Thấy dấu hiệu đáng ngờ";
  return "Không thấy gì bất thường";
}
