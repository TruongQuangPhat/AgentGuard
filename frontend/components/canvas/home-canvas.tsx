"use client";

import { cn } from "cn";
import dynamic from "next/dynamic";
import { useEffect, useId, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";

import { AgentProducts } from "@/components/canvas/agent-products";
import { DecisionSummary } from "@/components/canvas/decision-summary";
import { HowItWorks } from "@/components/canvas/how-it-works";
import { SandboxToolbar } from "@/components/canvas/sandbox-toolbar";
import { ScenarioDetails, ScenarioList } from "@/components/canvas/scenario-list";
import { FreeTaskCard } from "@/components/run/free-task-card";
import {
  SCENARIOS,
  defaultStartRunApi,
  useStartScenario,
  type StartRunApi,
} from "@/components/run/start-run-card";
import { Skeleton } from "@/components/ui/skeleton";
import { scenarioGraph } from "@/lib/scenario-graph";
import type { ShopSearchApi } from "@/lib/scenario-products";
import type { ScenarioId } from "@/lib/types";
import { useWideLayout } from "@/lib/use-media-query";

const DEFAULT_SCENARIO: ScenarioId = "S2";
const NOOP = () => {};

// The list reads S1 to S6; SCENARIOS keeps S2 first for the other consumers.
const LIST_ORDER = [...SCENARIOS].sort((a, b) => a.id.localeCompare(b.id));

// From lg the toolbar (top) and the decision card (bottom) float over the canvas; the fitted graph
// stays clear of them and of the zoom controls (right). Below lg both sit outside the canvas.
const FIT_PADDING_WIDE = { top: "88px", bottom: "100px", left: "16px", right: "56px" } as const;
const FIT_PADDING_NARROW = { top: "16px", bottom: "16px", left: "16px", right: "56px" } as const;

type Tab = "scenarios" | "free-task";

const TABS: ReadonlyArray<{ id: Tab; label: string }> = [
  { id: "scenarios", label: "Kịch bản" },
  { id: "free-task", label: "Tự giao việc" },
];

// Links from other pages (`/#tu-giao-viec`, `/#kich-ban`) open the matching tab.
function tabFromHash(hash: string): Tab | null {
  if (hash === "#tu-giao-viec") return "free-task";
  if (hash === "#kich-ban") return "scenarios";
  return null;
}

// React Flow measures the DOM, so the canvas loads on the client only, after the page.
const CanvasShell = dynamic(() => import("@/components/canvas/canvas-shell").then((m) => m.CanvasShell), {
  ssr: false,
  loading: () => <Skeleton aria-busy="true" aria-label="Đang tải sơ đồ" className="h-full w-full rounded-none" />,
});

/**
 * The home sandbox: a glass panel with the scenario list or the free task (left), the canvas column with
 * toolbar and decision card (right). Owns the selection, the tab and the AgentGuard switch; `children`
 * render at the end of the panel.
 */
export function HomeCanvas({
  api = defaultStartRunApi,
  shopApi,
  children,
}: {
  api?: StartRunApi;
  shopApi?: ShopSearchApi;
  children?: ReactNode;
}) {
  const [selectedId, setSelectedId] = useState<ScenarioId>(DEFAULT_SCENARIO);
  const [guardEnabled, setGuardEnabled] = useState(true);
  const [fitSignal, setFitSignal] = useState(0);
  const [tab, setTab] = useState<Tab>("scenarios");
  // The scenario the user folded; picking another one opens that one again.
  const [foldedId, setFoldedId] = useState<ScenarioId | null>(null);
  const open = foldedId !== selectedId;
  const tabsId = useId();
  const { pending, error, start } = useStartScenario(api);
  const scenario = SCENARIOS.find((item) => item.id === selectedId) ?? SCENARIOS[0];
  const graph = useMemo(
    () => scenarioGraph(scenario.id, scenario.task, guardEnabled),
    [scenario, guardEnabled],
  );
  const message = error?.scenarioId === scenario.id ? error.message : null;
  const wide = useWideLayout();
  const toolbar = (
    <SandboxToolbar
      guardEnabled={guardEnabled}
      onGuardChange={setGuardEnabled}
      onRun={() => start(scenario, guardEnabled)}
      onReset={reset}
      pending={pending !== null}
      error={message}
    />
  );
  const summary = <DecisionSummary scenarioId={scenario.id} guardEnabled={guardEnabled} />;

  useEffect(() => {
    const open = () => {
      const target = tabFromHash(window.location.hash);
      if (target) setTab(target);
    };
    open();
    window.addEventListener("hashchange", open);
    return () => window.removeEventListener("hashchange", open);
  }, []);

  function reset() {
    setSelectedId(DEFAULT_SCENARIO);
    setFoldedId(null);
    setGuardEnabled(true);
    setFitSignal((value) => value + 1);
  }

  function moveTab(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const next = TABS[(TABS.findIndex((item) => item.id === tab) + 1) % TABS.length].id;
    setTab(next);
    document.getElementById(`${tabsId}-tab-${next}`)?.focus();
  }

  return (
    <div className="flex flex-col gap-5 p-4 sm:p-6 lg:grid lg:min-h-0 lg:flex-1 lg:grid-cols-[360px_minmax(0,1fr)] lg:grid-rows-[minmax(0,1fr)]">
      <section
        id="kich-ban"
        aria-label="Chọn kịch bản"
        className="glass flex min-w-0 scroll-mt-4 flex-col gap-6 p-5 lg:min-h-0 lg:overflow-y-auto"
      >
        <div
          role="tablist"
          aria-label="Chế độ"
          onKeyDown={moveTab}
          className="grid shrink-0 grid-cols-2 gap-1 rounded-xl bg-muted p-1"
        >
          {TABS.map((item) => (
            <button
              key={item.id}
              id={`${tabsId}-tab-${item.id}`}
              type="button"
              role="tab"
              aria-selected={tab === item.id}
              aria-controls={`${tabsId}-panel-${item.id}`}
              tabIndex={tab === item.id ? 0 : -1}
              onClick={() => setTab(item.id)}
              className={cn(
                "min-h-10 rounded-lg px-3 text-sm font-medium outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50",
                tab === item.id ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div
          id={`${tabsId}-panel-scenarios`}
          role="tabpanel"
          aria-labelledby={`${tabsId}-tab-scenarios`}
          hidden={tab !== "scenarios"}
          className="space-y-6"
        >
          <ScenarioList
            scenarios={LIST_ORDER}
            selectedId={selectedId}
            onSelect={setSelectedId}
            open={open}
            onToggleOpen={() => setFoldedId(open ? selectedId : null)}
            details={
              <>
                <ScenarioDetails scenario={scenario} />
                {/* Below lg the run button sits next to the task, inside the open scenario (D169). */}
                {wide ? null : <div data-testid="toolbar-inline">{toolbar}</div>}
                <AgentProducts key={scenario.id} scenario={scenario} api={shopApi} />
              </>
            }
          />
          {/* Folded below lg: the run button stays reachable under the list. */}
          {!wide && !open ? <div data-testid="toolbar-inline">{toolbar}</div> : null}
        </div>
        <div
          id={`${tabsId}-panel-free-task`}
          role="tabpanel"
          aria-labelledby={`${tabsId}-tab-free-task`}
          hidden={tab !== "free-task"}
        >
          <FreeTaskCard api={api} />
        </div>
        {children}
      </section>
      <section aria-label="Sơ đồ đường đi" className="flex min-w-0 flex-col gap-4 lg:min-h-0">
        <div className="flex items-center justify-between gap-3">
          <h1 className="text-xl font-semibold tracking-tight">Chạy thử</h1>
          <HowItWorks />
        </div>
        <div className="glass relative h-[560px] min-w-0 overflow-hidden sm:h-[600px] lg:h-auto lg:min-h-0 lg:flex-1">
          <CanvasShell
            nodes={graph.nodes}
            edges={graph.edges}
            selectedId={null}
            onSelect={NOOP}
            label={`Đường đi dự kiến của kịch bản ${scenario.id}`}
            className="h-full w-full min-w-0"
            dots
            glowGuard={guardEnabled}
            fitPadding={wide ? FIT_PADDING_WIDE : FIT_PADDING_NARROW}
            fitSignal={fitSignal}
            controlsPosition="top-right"
          />
          {wide ? (
            <>
              <div data-testid="toolbar-overlay" className="pointer-events-none absolute inset-x-4 top-4 right-16">
                {toolbar}
              </div>
              <div className="pointer-events-none absolute inset-x-4 bottom-4">{summary}</div>
            </>
          ) : null}
        </div>
        {wide ? null : summary}
      </section>
    </div>
  );
}
