"use client";

import { useMemo, useState } from "react";

import { CanvasShell } from "@/components/canvas/canvas-shell";
import { NodeDetails } from "@/components/canvas/node-details";
import { deriveRunGraph, GROUP_ID, type GraphNodeId } from "@/lib/run-graph";
import type { RunEvent } from "@/lib/types";

/** The live node graph of one run: steps, the AgentGuard checks, the branch taken and the money. */
export function RunCanvas({
  events,
  guardEnabled,
  balanceBefore,
  runId,
}: {
  events: readonly RunEvent[];
  guardEnabled: boolean;
  balanceBefore: number;
  runId: string;
}) {
  const graph = useMemo(
    () => deriveRunGraph(events, { guardEnabled, balanceBefore, runId }),
    [events, guardEnabled, balanceBefore, runId],
  );
  const [selectedId, setSelectedId] = useState<GraphNodeId | null>(null);
  const selected =
    selectedId !== null && selectedId !== GROUP_ID
      ? (graph.nodes.find((node) => node.id === selectedId) ?? null)
      : null;

  return (
    <section aria-labelledby="run-canvas-title" className="glass space-y-3 p-5">
      <div className="space-y-0.5">
        <h3 id="run-canvas-title" className="text-base font-medium">
          Sơ đồ lượt chạy
        </h3>
        <p className="text-sm text-muted-foreground">Chạm vào một bước để xem chi tiết.</p>
      </div>
      <CanvasShell
        nodes={graph.nodes}
        edges={graph.edges}
        selectedId={selected?.id ?? null}
        onSelect={setSelectedId}
        label="Sơ đồ các bước của lượt chạy"
      />
      {selected ? <NodeDetails node={selected} onClose={() => setSelectedId(null)} /> : null}
    </section>
  );
}
