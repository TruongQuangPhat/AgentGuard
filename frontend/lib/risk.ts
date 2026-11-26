import { AI_STATUS_LABELS } from "@/lib/labels";
import type { AiStatus } from "@/lib/types";

export type RiskBand = "low" | "medium" | "high" | "unknown";

const MEDIUM_FROM = 0.4;
const HIGH_FROM = 0.8;

const BAND_TEXT = {
  low: "rủi ro thấp",
  medium: "rủi ro trung bình",
  high: "rủi ro cao",
} as const;

/** Fixed display bands of the AI's risk score: below 0,4 low; below 0,8 medium; otherwise high. */
export function riskBand(score: number | null): RiskBand {
  if (score === null) return "unknown";
  if (score < MEDIUM_FROM) return "low";
  if (score < HIGH_FROM) return "medium";
  return "high";
}

/** The AI's own view, worded apart from the verdict of the rules. */
export function aiAssessmentText(aiStatus: AiStatus, score: number | null): string {
  if (aiStatus === "skipped") return "AI không cần kiểm tra";
  const band = riskBand(score);
  return band === "unknown"
    ? "Đánh giá AI: không đánh giá được"
    : `Đánh giá AI: ${BAND_TEXT[band]}`;
}

/** Technical-details line: AI status plus the numeric score when there is one. */
export function aiStatusLine(aiStatus: AiStatus, score: number | null): string {
  const status = AI_STATUS_LABELS[aiStatus];
  return score === null ? status : `${status} · rủi ro ${score.toFixed(2)}`;
}
