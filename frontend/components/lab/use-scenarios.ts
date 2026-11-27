"use client";

import { useCallback, useEffect, useState } from "react";

import { errorMessage } from "@/components/session-provider";
import { defaultLabApi, type LabApi } from "@/lib/lab-api";
import { orderScenarios } from "@/lib/scenario-order";
import type { ScenarioInfo } from "@/lib/types";

export type ScenariosState =
  | { status: "loading" }
  | { status: "ready"; items: ScenarioInfo[] }
  | { status: "error"; message: string };

/** `GET /lab/scenarios` once per mount, in display order (S2 first), with a retry. */
export function useScenarios(api: LabApi = defaultLabApi): {
  state: ScenariosState;
  retry: () => void;
} {
  const [state, setState] = useState<ScenariosState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api.listScenarios().then(
      (items) => {
        if (!cancelled) setState({ status: "ready", items: orderScenarios(items) });
      },
      (error: unknown) => {
        if (!cancelled) setState({ status: "error", message: errorMessage(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api, attempt]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  return { state, retry };
}
