import { ExternalLink } from "lucide-react";
import Link from "next/link";

import { DECISION_STYLE } from "@/lib/decision-style";
import { evidenceSource, UUID_PATTERN } from "@/lib/evidence";
import { DECISION_LABELS } from "@/lib/labels";
import { maskNumbers } from "@/lib/step-label";
import type { GuardDecisionData, PaymentRequestedData } from "@/lib/types";

/** Longer lists read as noise; the full list stays in the API response. */
const MAX_REASONS = 3;

/**
 * The one decision card of a run page: verdict, the user-facing message, up to three reasons and
 * the injection evidence. No codes, scores or status names (D166). Every string from the server is
 * plain React text.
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

      <p className="break-words">{maskNumbers(data.user_message)}</p>

      {data.reasons.length > 0 || evidence.length > 0 ? (
        <div className="space-y-2">
          <h3 className="font-medium">Vì sao?</h3>
          {data.reasons.length > 0 ? (
            <ul className="list-disc space-y-0.5 pl-5">
              {data.reasons.slice(0, MAX_REASONS).map((reason, index) => (
                <li key={index} className="break-words">
                  {maskNumbers(reason)}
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

    </section>
  );
}
