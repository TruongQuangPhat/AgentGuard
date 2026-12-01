"use client";

import { cn } from "cn";
import { ChevronRight, Star } from "lucide-react";
import { useId, useRef, type ReactNode } from "react";

import type { Scenario } from "@/components/run/start-run-card";
import { SCENARIO_CATEGORY, SCENARIO_CATEGORY_LABELS, type ScenarioCategory } from "@/lib/labels";
import type { ScenarioId } from "@/lib/types";

const GROUP_ORDER: ReadonlyArray<ScenarioCategory> = ["attack", "review", "valid"];

// Soft tones (D169): the colour only tags the group; the label next to it says what it is.
const GROUP_DOT: Record<ScenarioCategory, string> = {
  attack: "bg-rose-300",
  review: "bg-amber-300",
  valid: "bg-emerald-400",
};

const RECOMMENDED: ScenarioId = "S2";

const NEXT_KEYS = new Set(["ArrowDown", "ArrowRight"]);
const PREVIOUS_KEYS = new Set(["ArrowUp", "ArrowLeft"]);

/**
 * The scenarios as radios grouped by category (coloured dot and count): title, star on the recommended
 * one and an arrow. The selected scenario opens its `details` right under it (D169); clicking it again
 * folds them away without changing the selection.
 */
export function ScenarioList({
  scenarios,
  selectedId,
  onSelect,
  details,
  open = true,
  onToggleOpen,
}: {
  scenarios: ReadonlyArray<Scenario>;
  selectedId: ScenarioId;
  onSelect: (id: ScenarioId) => void;
  details?: ReactNode;
  /** Whether the selected scenario shows its details. */
  open?: boolean;
  /** Clicking the selected scenario again. */
  onToggleOpen?: () => void;
}) {
  const baseId = useId();
  const buttons = useRef<Map<ScenarioId, HTMLButtonElement>>(new Map());
  const groups = GROUP_ORDER.map((category) => ({
    category,
    items: scenarios.filter((item) => SCENARIO_CATEGORY[item.id] === category),
  })).filter((group) => group.items.length > 0);
  const flat = groups.flatMap((group) => group.items);

  function move(event: React.KeyboardEvent) {
    const step = NEXT_KEYS.has(event.key) ? 1 : PREVIOUS_KEYS.has(event.key) ? -1 : 0;
    if (step === 0) return;
    event.preventDefault();
    const current = flat.findIndex((item) => item.id === selectedId);
    const next = flat[(current + step + flat.length) % flat.length];
    onSelect(next.id);
    buttons.current.get(next.id)?.focus();
  }

  return (
    <div onKeyDown={move} className="space-y-6">
      {groups.map(({ category, items }) => {
        const headerId = `${baseId}-${category}`;
        return (
          <div key={category} className="space-y-2">
            <h3
              id={headerId}
              data-group={category}
              className="flex items-center gap-2 px-1 text-xs font-medium tracking-wide text-muted-foreground uppercase"
            >
              <span aria-hidden="true" className={cn("size-2 rounded-full", GROUP_DOT[category])} />
              {SCENARIO_CATEGORY_LABELS[category]} · {items.length}
            </h3>
            <div role="radiogroup" aria-labelledby={headerId} className="flex flex-col gap-2">
              {items.map((item) => {
                const selected = item.id === selectedId;
                const expanded = selected && open && details != null;
                const panelId = `${baseId}-details-${item.id}`;
                return (
                  <div
                    key={item.id}
                    data-testid={`scenario-item-${item.id}`}
                    className={cn(
                      "overflow-hidden rounded-xl border border-border bg-card transition-colors",
                      selected && "border-emerald-300 bg-emerald-50/60",
                    )}
                  >
                    <button
                      ref={(element) => {
                        if (element) buttons.current.set(item.id, element);
                        else buttons.current.delete(item.id);
                      }}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      aria-controls={expanded ? panelId : undefined}
                      tabIndex={selected ? 0 : -1}
                      data-testid={`scenario-pick-${item.id}`}
                      data-expanded={expanded}
                      onClick={() => {
                        if (selected) onToggleOpen?.();
                        else onSelect(item.id);
                      }}
                      className={cn(
                        "flex min-h-12 w-full items-center gap-3 px-4 py-2.5 text-left text-[0.95rem] whitespace-normal outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset",
                        selected ? "hover:bg-emerald-50" : "hover:bg-muted",
                      )}
                    >
                      <span className="min-w-0 flex-1 leading-snug">{item.title}</span>
                      {item.id === RECOMMENDED ? (
                        <span role="img" aria-label="Nên thử trước" className="shrink-0">
                          <Star aria-hidden="true" className="size-4 fill-amber-300 text-amber-400" />
                        </span>
                      ) : null}
                      <ChevronRight
                        aria-hidden="true"
                        className={cn(
                          "size-4 shrink-0 transition-transform motion-reduce:transition-none",
                          selected ? "text-emerald-700" : "text-muted-foreground",
                          expanded && "rotate-90",
                        )}
                      />
                    </button>
                    {expanded ? (
                      <div
                        id={panelId}
                        role="region"
                        aria-label={`Chi tiết kịch bản: ${item.title}`}
                        data-testid="scenario-panel"
                        className="space-y-5 border-t border-emerald-200/70 px-4 pt-4 pb-5"
                      >
                        {details}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** What the agent is asked to do in the selected scenario, and what AgentGuard is expected to do. */
export function ScenarioDetails({ scenario }: { scenario: Scenario }) {
  return (
    <div data-testid="scenario-details" className="space-y-3 text-[0.95rem] leading-relaxed">
      <p>
        <span className="text-muted-foreground">Agent được giao: </span>
        <span data-testid="scenario-prompt" className="break-words">
          “{scenario.task}”
        </span>
      </p>
      <p>
        <span className="text-muted-foreground">Dự kiến: </span>
        {scenario.expect}
      </p>
    </div>
  );
}
