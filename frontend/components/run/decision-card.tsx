import { ExternalLink } from "lucide-react";
import Link from "next/link";

import { DECISION_STYLE } from "@/lib/decision-style";
import { evidenceSource, UUID_PATTERN } from "@/lib/evidence";
import { DECISION_LABELS } from "@/lib/labels";
import { aiAssessmentText, aiStatusLine, riskBand, type RiskBand } from "@/lib/risk";
import type { GuardDecisionData, PaymentRequestedData } from "@/lib/types";

const BAR_SEGMENTS = 10;

const BAND_FILL: Record<RiskBand, string> = {
  low: "bg-emerald-500",
  medium: "bg-amber-500",
  high: "bg-red-500",
  unknown: "bg-muted-foreground/40",
};

function RiskBar({ score }: { score: number }) {
  const filled = Math.min(BAR_SEGMENTS, Math.max(0, Math.round(score * BAR_SEGMENTS)));
  return (
    <div aria-hidden="true" className="flex gap-0.5">
      {Array.from({ length: BAR_SEGMENTS }, (_, index) => (
        <span
          key={index}
          className={`h-2 w-4 rounded-sm ${index < filled ? BAND_FILL[riskBand(score)] : "bg-muted"}`}
        />
      ))}
    </div>
  );
}

/**
 * The one decision card of a run page: verdict, the user-facing message, the AI's own view
 * (kept apart from the verdict), reasons with injection evidence, and collapsed technical
 * details. Every string from the server is plain React text.
 */
export function DecisionCard({
  data,
  request,
  runId,
}: {
  data: GuardDecisionData;
  request: PaymentRequestedData | null;
  runId?: string;
}) {
  const style = DECISION_STYLE[data.decision];
  const Icon = style.icon;
  const evidence = data.ai_findings?.injection_evidence ?? [];
  const productId = request?.items[0]?.product_id;
  const comparable = typeof productId === "string" && UUID_PATTERN.test(productId);
  const compareHref = `/shop/${productId}${runId ? `?from=${runId}` : ""}`;

  return (
    <section
      data-testid="guard-decision"
      aria-label="Quyết định của AgentGuard"
      className={`space-y-3 rounded-lg border p-4 text-sm ${style.tone}`}
    >
      <div className={`flex items-center gap-2 ${style.text}`}>
        <Icon aria-hidden="true" className="size-6 shrink-0" />
        <h2 className="text-lg font-semibold">{DECISION_LABELS[data.decision]}</h2>
      </div>

      <p className="break-words">{data.user_message}</p>

      <div className="space-y-1">
        <p className="font-medium">{aiAssessmentText(data.ai_status, data.risk_score)}</p>
        {data.ai_status !== "skipped" && data.risk_score !== null ? (
          <RiskBar score={data.risk_score} />
        ) : null}
      </div>

      {data.reasons.length > 0 || evidence.length > 0 ? (
        <div className="space-y-2">
          <h3 className="font-medium">Vì sao?</h3>
          {data.reasons.length > 0 ? (
            <ul className="list-disc space-y-0.5 pl-5">
              {data.reasons.map((reason, index) => (
                <li key={index} className="break-words">
                  {reason}
                </li>
              ))}
            </ul>
          ) : null}
          {evidence.map((item, index) => {
            const source = evidenceSource(item.ref);
            return (
              <blockquote key={index} className="space-y-1 border-l-2 border-current/40 pl-3">
                <strong className="break-words">“{item.quote}”</strong>
                <div className="break-words text-xs text-muted-foreground">
                  Nguồn:{" "}
                  {source.href ? (
                    <Link href={source.href} className="underline underline-offset-4">
                      {source.label}
                    </Link>
                  ) : (
                    source.label
                  )}
                </div>
              </blockquote>
            );
          })}
        </div>
      ) : null}

      {comparable ? (
        <Link
          href={compareHref}
          className="inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline"
        >
          So sánh trang người xem thấy với nội dung agent đọc
          <ExternalLink aria-hidden="true" className="size-3.5" />
        </Link>
      ) : null}

      <details className="text-xs text-muted-foreground">
        <summary className="cursor-pointer">Chi tiết kỹ thuật</summary>
        <div className="mt-2 space-y-1">
          {data.rule_violations.map((violation, index) => (
            <p key={index} className="break-words">
              {violation.code} — {violation.message}
            </p>
          ))}
          <p className="tabular-nums">{aiStatusLine(data.ai_status, data.risk_score)}</p>
        </div>
      </details>
    </section>
  );
}
