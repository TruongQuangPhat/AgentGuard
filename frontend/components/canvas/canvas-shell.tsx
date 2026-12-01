"use client";

import "@xyflow/react/dist/style.css";

import {
  Background,
  BackgroundVariant,
  Controls,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type NodeTypes,
  type FitViewOptions,
  type PanelPosition,
} from "@xyflow/react";
import { Component, useEffect, useMemo, useRef, type ReactNode } from "react";

import { GuardGroupNode, StepNode, type RfGraphNode } from "@/components/canvas/graph-node";
import {
  GROUP_ID,
  edgeSides,
  layout,
  type EdgeStatus,
  type GraphEdge,
  type GraphNode,
  type GraphNodeId,
  type Orientation,
} from "@/lib/run-graph";
import { useMediaQuery } from "@/lib/use-media-query";

const WIDE_QUERY = "(min-width: 640px)";
const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";
const FIT_PADDING = 0.06;
const FIT_MS = 250;

const GUARD_GLOW = "rounded-xl shadow-[0_0_0_4px] shadow-emerald-500/10";

const NODE_TYPES: NodeTypes = { step: StepNode, guard: GuardGroupNode };

// Controls and node descriptions would otherwise speak English.
const ARIA_LABELS = {
  "controls.ariaLabel": "Điều khiển sơ đồ",
  "controls.zoomIn.ariaLabel": "Phóng to",
  "controls.zoomOut.ariaLabel": "Thu nhỏ",
  "controls.fitView.ariaLabel": "Vừa khung nhìn",
};

// The edge colour is set on the path so token utilities (no raw colours) can drive it. React
// Flow's stylesheet is unlayered and would beat Tailwind's layered utilities, hence `!`; the
// path is targeted by tag because `_` in an arbitrary variant means a space. Written out in
// full: Tailwind only generates classes it can read as whole strings.
const EDGE_CLASS: Record<EdgeStatus, string> = {
  pending: "[&_path]:stroke-muted-foreground/60!",
  taken: "[&_path]:stroke-foreground! [&_path]:stroke-[2.5]!",
  allow: "[&_path]:stroke-emerald-500! [&_path]:stroke-[2.5]!",
  block: "[&_path]:stroke-rose-500! [&_path]:stroke-[2.5]!",
  faded: "[&_path]:stroke-muted-foreground/25!",
};

export function usePrefersReducedMotion(): boolean {
  return useMediaQuery(REDUCED_MOTION_QUERY, false);
}

export interface CanvasShellProps {
  nodes: readonly GraphNode[];
  edges: readonly GraphEdge[];
  selectedId: GraphNodeId | null;
  onSelect: (id: GraphNodeId | null) => void;
  label: string;
  className?: string;
  /** Dot-grid background (home sandbox). */
  dots?: boolean;
  /** Emerald glow around the AgentGuard group while it is active. */
  glowGuard?: boolean;
  /** Space kept free around the fitted graph, e.g. for overlays. */
  fitPadding?: FitViewOptions["padding"];
  /** Changing this value refits the view even when nothing else changed. */
  fitSignal?: number;
  controlsPosition?: PanelPosition;
}

function toFlowNodes(
  nodes: readonly GraphNode[],
  orientation: Orientation,
  selectedId: GraphNodeId | null,
  reduced: boolean,
  glowGuard: boolean,
): RfGraphNode[] {
  const boxes = layout(orientation);
  const group = boxes[GROUP_ID];
  // React Flow positions a child relative to its parent, so the group comes first.
  return [...nodes]
    .sort((a, b) => Number(b.id === GROUP_ID) - Number(a.id === GROUP_ID))
    .map((node): RfGraphNode => {
      const box = boxes[node.id];
      const inGroup = node.parent === GROUP_ID;
      return {
        id: node.id,
        type: node.id === GROUP_ID ? "guard" : "step",
        position: inGroup ? { x: box.x - group.x, y: box.y - group.y } : { x: box.x, y: box.y },
        ...(inGroup ? { parentId: GROUP_ID } : {}),
        width: box.width,
        height: box.height,
        draggable: false,
        connectable: false,
        selectable: false,
        focusable: false,
        ...(glowGuard && node.id === GROUP_ID && !node.dimmed ? { className: GUARD_GLOW } : {}),
        data: { node, selected: node.id === selectedId, reduced, orientation },
      };
    });
}

function toFlowEdges(
  edges: readonly GraphEdge[],
  orientation: Orientation,
  reduced: boolean,
): Edge[] {
  return edges.map((edge) => {
    const sides = edgeSides(orientation, edge.id);
    return {
      id: edge.id,
      source: edge.source,
      target: edge.target,
      sourceHandle: `s-${sides.source}`,
      targetHandle: `t-${sides.target}`,
      type: "smoothstep",
      className: EDGE_CLASS[edge.status],
      animated: edge.active && !reduced,
      selectable: false,
      focusable: false,
    };
  });
}

function Flow({
  nodes,
  edges,
  selectedId,
  onSelect,
  label,
  className,
  dots = false,
  glowGuard = false,
  fitPadding = FIT_PADDING,
  fitSignal = 0,
  controlsPosition = "top-left",
}: CanvasShellProps) {
  const orientation: Orientation = useMediaQuery(WIDE_QUERY, true) ? "horizontal" : "vertical";
  const reduced = usePrefersReducedMotion();
  const { fitView } = useReactFlow();

  const flowNodes = useMemo(
    () => toFlowNodes(nodes, orientation, selectedId, reduced, glowGuard),
    [nodes, orientation, selectedId, reduced, glowGuard],
  );
  const flowEdges = useMemo(() => toFlowEdges(edges, orientation, reduced), [edges, orientation, reduced]);

  // Fit on load, on orientation change and whenever a step changes state.
  const stage = `${orientation}:${fitSignal}:${nodes.map((node) => node.state).join(",")}`;
  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      void fitView({ padding: fitPadding, duration: reduced ? 0 : FIT_MS });
    });
    return () => cancelAnimationFrame(frame);
  }, [stage, fitView, reduced, fitPadding]);

  // The first fit can run before the page settles (the session and product list load and the
  // column resizes), which left the graph small; refit whenever the canvas box changes size.
  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = boxRef.current;
    if (!element || typeof ResizeObserver !== "function") return;
    let frame = 0;
    let last = "";
    const observer = new ResizeObserver(([entry]) => {
      const size = `${Math.round(entry.contentRect.width)}x${Math.round(entry.contentRect.height)}`;
      if (size === last) return;
      last = size;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => void fitView({ padding: fitPadding, duration: 0 }));
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [fitView, fitPadding]);

  return (
    <div
      ref={boxRef}
      role="group"
      aria-label={label}
      data-testid="canvas"
      data-orientation={orientation}
      className={
        className ??
        "h-[620px] w-full min-w-0 overflow-hidden rounded-lg border bg-muted/20 sm:h-[480px] lg:h-[560px]"
      }
    >
      <ReactFlow
        nodes={flowNodes}
        edges={flowEdges}
        nodeTypes={NODE_TYPES}
        nodesDraggable={false}
        nodesConnectable={false}
        nodesFocusable={false}
        edgesFocusable={false}
        elementsSelectable={false}
        colorMode="light"
        disableKeyboardA11y
        ariaLabelConfig={ARIA_LABELS}
        fitView
        fitViewOptions={{ padding: fitPadding }}
        minZoom={0.2}
        maxZoom={1.5}
        onNodeClick={(_, node) =>
          onSelect(node.id === GROUP_ID ? null : node.id === selectedId ? null : (node.id as GraphNodeId))
        }
        onPaneClick={() => onSelect(null)}
      >
        {dots ? <Background variant={BackgroundVariant.Dots} gap={20} size={1.5} color="var(--border)" /> : null}
        <Controls showInteractive={false} position={controlsPosition} />
      </ReactFlow>
    </div>
  );
}

// The canvas only draws what the page already says in text, so a failure to draw it
// (e.g. a browser without ResizeObserver) must not take the run page down with it.
class CanvasBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error) {
    console.error("Run canvas failed to render", error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <p className="rounded-lg border p-3 text-sm text-muted-foreground">
        Không hiển thị được sơ đồ trên thiết bị này.
      </p>
    );
  }
}

/** Read-only React Flow canvas: pan, zoom, fit; orientation and motion follow the device. */
export function CanvasShell(props: CanvasShellProps) {
  return (
    <CanvasBoundary>
      <ReactFlowProvider>
        <Flow {...props} />
      </ReactFlowProvider>
    </CanvasBoundary>
  );
}
