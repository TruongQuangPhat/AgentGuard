/**
 * Minimal DOM rendering for component tests (jsdom + react-dom/client + React's `act`),
 * without a testing library (D101).
 */

import { act, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";

declare global {
  var IS_REACT_ACT_ENVIRONMENT: boolean | undefined;
}

export interface Rendered {
  container: HTMLElement;
  unmount(): void;
}

const mounted: Array<{ root: Root; container: HTMLElement }> = [];

export async function render(ui: ReactNode): Promise<Rendered> {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  document.body.appendChild(container);
  const root = createRoot(container);
  await act(async () => {
    root.render(ui);
  });
  mounted.push({ root, container });
  return {
    container,
    unmount: () => {
      act(() => root.unmount());
      container.remove();
    },
  };
}

/** Unmount everything rendered by `render`; call from `afterEach`. */
export function cleanup(): void {
  while (mounted.length) {
    const { root, container } = mounted.pop()!;
    act(() => root.unmount());
    container.remove();
  }
  document.body.replaceChildren();
}

export async function click(element: Element | null): Promise<void> {
  if (!element) throw new Error("click: element not found");
  await act(async () => {
    (element as HTMLElement).click();
  });
}

/** Let pending promises (mocked API calls) settle inside `act`. */
export async function flush(): Promise<void> {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

export function findButton(root: ParentNode, text: string): HTMLButtonElement | null {
  return (
    Array.from(root.querySelectorAll("button")).find((b) => b.textContent?.includes(text)) ?? null
  );
}
