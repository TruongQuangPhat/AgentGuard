/**
 * Fixed first reason of the P3 stub judge (backend `STUB_REASON`, D118, D123). The guard
 * decision event carries no model name, so the stub is recognised by this sentence; a
 * backend test checks both copies stay identical. Unused once P4 ships the real judge.
 */
export const STUB_JUDGE_REASON =
  "Bản thử: chưa bật đánh giá bằng AI, AgentGuard mới chỉ kiểm tra bằng luật cứng.";

export function isStubJudge(reasons: readonly string[]): boolean {
  return reasons.includes(STUB_JUDGE_REASON);
}
