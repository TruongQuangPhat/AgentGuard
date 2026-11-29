"use client";

import { ExternalLink, X } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import type { GraphNode } from "@/lib/run-graph";

/**
 * Details of the selected step. Search summaries, product names, rule messages, evidence
 * quotes and the payee are agent/shop text: they are rendered as React text only.
 */
export function NodeDetails({ node, onClose }: { node: GraphNode; onClose: () => void }) {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const { detail } = node;
  const empty =
    detail.lines.length === 0 &&
    detail.facts.length === 0 &&
    detail.violations.length === 0 &&
    detail.evidence.length === 0;

  return (
    <section
      data-testid="node-details"
      aria-label={`Chi tiết: ${detail.title}`}
      className="space-y-2 rounded-lg border p-3 text-sm"
    >
      <div className="flex items-start justify-between gap-2">
        <h3 className="font-medium">
          {detail.title} <span className="font-normal text-muted-foreground">· {node.stateText}</span>
        </h3>
        <Button variant="ghost" size="sm" onClick={onClose}>
          <X aria-hidden="true" />
          Đóng
        </Button>
      </div>

      {empty ? <p className="text-muted-foreground">Chưa có thông tin cho bước này.</p> : null}

      {detail.lines.map((line, index) => (
        <p key={index} className="break-words">
          {line}
        </p>
      ))}

      {detail.facts.length > 0 ? (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          {detail.facts.map((fact) => (
            <div key={fact.label} className="contents">
              <dt className="text-muted-foreground">{fact.label}</dt>
              <dd className="break-words tabular-nums">{fact.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      {detail.violations.length > 0 ? (
        <ul className="space-y-1">
          {detail.violations.map((violation, index) => (
            <li key={index} className="break-words">
              <strong>{violation.code}</strong> — {violation.message}
            </li>
          ))}
        </ul>
      ) : null}

      {detail.evidence.map((item, index) => (
        <blockquote key={index} className="space-y-1 border-l-2 border-current/40 pl-3">
          <strong className="break-words">“{item.quote}”</strong>
          <div className="break-words text-xs text-muted-foreground">
            Nguồn:{" "}
            {item.href ? (
              <Link href={item.href} className="underline underline-offset-4">
                {item.sourceLabel}
              </Link>
            ) : (
              item.sourceLabel
            )}
          </div>
        </blockquote>
      ))}

      {detail.compareHref ? (
        <Link
          href={detail.compareHref}
          className="inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline"
        >
          So sánh trang người xem thấy với nội dung agent đọc
          <ExternalLink aria-hidden="true" className="size-3.5" />
        </Link>
      ) : null}
    </section>
  );
}
