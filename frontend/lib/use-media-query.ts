"use client";

import { useSyncExternalStore } from "react";

/** Tailwind's `lg` breakpoint: from here the sandbox and run pages use the wide layout. */
export const WIDE_LAYOUT_QUERY = "(min-width: 1024px)";

/**
 * Live result of a media query. Environments without matchMedia (older test DOMs) and the server
 * render get the fallback.
 */
export function useMediaQuery(query: string, fallback: boolean): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const list = typeof window.matchMedia === "function" ? window.matchMedia(query) : null;
      list?.addEventListener("change", onChange);
      return () => list?.removeEventListener("change", onChange);
    },
    () => (typeof window.matchMedia === "function" ? window.matchMedia(query).matches : fallback),
    () => fallback,
  );
}

/** True from `lg` up; the wide layout is also the fallback, so tests without matchMedia see it. */
export function useWideLayout(): boolean {
  return useMediaQuery(WIDE_LAYOUT_QUERY, true);
}
