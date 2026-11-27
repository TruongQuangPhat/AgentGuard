// @vitest-environment jsdom

import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SessionMenu, type SessionMenuDeps } from "@/components/session-menu";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { SessionInfo, SessionUpdate } from "@/lib/types";

const KEY = "test-session-key-never-shown";
const INFO = { protection_level: "balanced", wallet_balance: 5_000_000 } as SessionInfo;

function deps(overrides: Partial<SessionMenuDeps> = {}): SessionMenuDeps {
  return {
    getKey: async () => KEY,
    writeClipboard: vi.fn(async () => {}),
    apiBase: () => "https://api.test",
    ...overrides,
  };
}

async function renderMenu(api: Partial<SessionApi> = {}, menuDeps: SessionMenuDeps = deps()) {
  const sessionApi: SessionApi = { getSession: async () => INFO, resetSession: async () => INFO, ...api };
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <SessionMenu deps={menuDeps} />
    </SessionProvider>,
  );
  await flush();
  await click(rendered.container.querySelector('[data-testid="session-menu-trigger"]'));
  await flush();
  return rendered;
}

const menu = () => document.querySelector<HTMLElement>('[data-testid="session-menu"]')!;
const level = (container: HTMLElement) =>
  container.querySelector('[data-testid="header-level"]')!.textContent;

afterEach(cleanup);

describe("SessionMenu", () => {
  it("shows the current level on the button and the three levels with explanations", async () => {
    const { container } = await renderMenu();
    expect(level(container)).toBe("Cân bằng");
    const text = menu().textContent ?? "";
    for (const label of ["Thoải mái", "Cân bằng", "Nghiêm ngặt", "Hỏi lại cả khi rủi ro thấp."]) {
      expect(text).toContain(label);
    }
    expect(menu().querySelector<HTMLInputElement>('input[value="balanced"]')!.checked).toBe(true);
  });

  it("changes the level with PATCH /session and updates the button at once", async () => {
    const bodies: SessionUpdate[] = [];
    const { container } = await renderMenu({
      updateSession: async (body) => {
        bodies.push(body);
        return { ...INFO, protection_level: body.protection_level } as SessionInfo;
      },
    });
    await act(async () => {
      menu().querySelector<HTMLInputElement>('input[value="strict"]')!.click();
    });
    await flush();
    expect(bodies).toEqual([{ protection_level: "strict" }]);
    expect(level(container)).toBe("Nghiêm ngặt");
  });

  it("keeps the level and shows the message when the change fails", async () => {
    const { container } = await renderMenu({
      updateSession: async () => {
        throw new ApiError(0, "NETWORK", "Không kết nối được máy chủ AgentGuard.");
      },
    });
    await act(async () => {
      menu().querySelector<HTMLInputElement>('input[value="relaxed"]')!.click();
    });
    await flush();
    expect(level(container)).toBe("Cân bằng");
    expect(menu().textContent).toContain("Không kết nối được máy chủ AgentGuard.");
  });

  it("copies the session key to the clipboard only, never into the page, URL or console", async () => {
    const writeClipboard = vi.fn(async () => {});
    const log = vi.spyOn(console, "log");
    const { container } = await renderMenu({}, deps({ writeClipboard }));
    await click(findButton(menu(), "Sao chép session_key"));
    await flush();

    expect(writeClipboard).toHaveBeenCalledWith(KEY);
    expect(menu().textContent).toContain("Đã sao chép session_key");
    expect(document.body.innerHTML).not.toContain(KEY);
    expect(container.innerHTML).not.toContain(KEY);
    expect(window.location.href).not.toContain(KEY);
    expect(log).not.toHaveBeenCalled();
    log.mockRestore();
  });

  it("says so when the browser refuses the clipboard", async () => {
    await renderMenu({}, deps({ writeClipboard: async () => Promise.reject(new Error("denied")) }));
    await click(findButton(menu(), "Sao chép session_key"));
    await flush();
    expect(menu().textContent).toContain("Trình duyệt không cho sao chép");
    expect(document.body.innerHTML).not.toContain(KEY);
  });

  it("links to Swagger of the API in a new tab without referrer", async () => {
    await renderMenu();
    const link = menu().querySelector<HTMLAnchorElement>('a[href="https://api.test/docs"]')!;
    expect(link.target).toBe("_blank");
    expect(link.rel).toBe("noopener noreferrer");
  });

  it("opens the reset confirmation outside the popover", async () => {
    const resetSession = vi.fn(async () => INFO);
    await renderMenu({ resetSession });
    await click(findButton(menu(), "Đặt lại phiên"));
    await flush();
    const dialog = document.querySelector('[data-slot="alert-dialog-content"]')!;
    expect(dialog.textContent).toContain("Đặt lại phiên thử nghiệm?");
    await click(findButton(dialog, "Đặt lại"));
    await flush();
    expect(resetSession).toHaveBeenCalledTimes(1);
  });
});
