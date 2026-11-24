"use client";

/**
 * Shared session state for every page: the main wallet balance, runs left, protection level
 * (`GET /session`), plus the reset action (`POST /session/reset`). One fetch per page load;
 * pages call `refresh()` after anything that changes the session.
 */

import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { ApiError, getApi, UNEXPECTED_ERROR_MESSAGE, unwrap } from "@/lib/api";
import type { SessionInfo } from "@/lib/types";

export type SessionState =
  | { status: "loading" }
  | { status: "ready"; info: SessionInfo }
  | { status: "error"; message: string };

export interface SessionApi {
  getSession(): Promise<SessionInfo>;
  resetSession(): Promise<SessionInfo>;
}

export interface SessionContextValue {
  state: SessionState;
  /** Re-read the session; the current info stays on screen meanwhile. */
  refresh(): void;
  /** Reset the session. Resolves to an error message (Vietnamese) or null on success. */
  reset(): Promise<string | null>;
}

export const SessionContext = createContext<SessionContextValue | null>(null);

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : UNEXPECTED_ERROR_MESSAGE;
}

export const defaultSessionApi: SessionApi = {
  async getSession() {
    return unwrap(await getApi().client.GET("/session"));
  },
  async resetSession() {
    return unwrap(await getApi().client.POST("/session/reset"));
  },
};

export function SessionProvider({
  children,
  api = defaultSessionApi,
}: {
  children: ReactNode;
  api?: SessionApi;
}) {
  const [state, setState] = useState<SessionState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api.getSession().then(
      (info) => {
        if (!cancelled) setState({ status: "ready", info });
      },
      (error: unknown) => {
        if (!cancelled) setState({ status: "error", message: errorMessage(error) });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [api, attempt]);

  const refresh = useCallback(() => {
    setState((current) => (current.status === "error" ? { status: "loading" } : current));
    setAttempt((n) => n + 1);
  }, []);

  const reset = useCallback(async () => {
    try {
      const info = await api.resetSession();
      setState({ status: "ready", info });
      return null;
    } catch (error) {
      return errorMessage(error);
    }
  }, [api]);

  const value = useMemo(() => ({ state, refresh, reset }), [state, refresh, reset]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside <SessionProvider>");
  return value;
}
