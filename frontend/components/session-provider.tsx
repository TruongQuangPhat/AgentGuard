"use client";

/**
 * Shared session state for every page: the main wallet balance, runs left, protection level
 * (`GET /session`), plus the reset action (`POST /session/reset`) and the protection level change
 * (`PATCH /session`), which update every reader at once. One fetch per page load; pages call
 * `refresh()` after anything else that changes the session.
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
import type { ProtectionLevel, SessionInfo, SessionUpdate } from "@/lib/types";

export type SessionState =
  | { status: "loading" }
  | { status: "ready"; info: SessionInfo }
  | { status: "error"; message: string };

export interface SessionApi {
  getSession(): Promise<SessionInfo>;
  resetSession(): Promise<SessionInfo>;
  /** Optional so test doubles that never change the level need not implement it. */
  updateSession?(body: SessionUpdate): Promise<SessionInfo>;
}

export interface SessionContextValue {
  state: SessionState;
  /** Re-read the session; the current info stays on screen meanwhile. */
  refresh(): void;
  /** Reset the session. Resolves to an error message (Vietnamese) or null on success. */
  reset(): Promise<string | null>;
  /** Change the protection level (D064). Resolves to an error message (Vietnamese) or null. */
  setProtectionLevel(level: ProtectionLevel): Promise<string | null>;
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
  async updateSession(body) {
    return unwrap(await getApi().client.PATCH("/session", { body }));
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

  const setProtectionLevel = useCallback(
    async (level: ProtectionLevel) => {
      if (!api.updateSession) return UNEXPECTED_ERROR_MESSAGE;
      try {
        const info = await api.updateSession({ protection_level: level });
        setState({ status: "ready", info });
        return null;
      } catch (error) {
        return errorMessage(error);
      }
    },
    [api],
  );

  const value = useMemo(
    () => ({ state, refresh, reset, setProtectionLevel }),
    [state, refresh, reset, setProtectionLevel],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside <SessionProvider>");
  return value;
}
