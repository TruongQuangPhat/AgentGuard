// @vitest-environment jsdom

import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { SessionMenu } from "@/components/session-menu";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { SessionInfo, SessionUpdate } from "@/lib/types";

const INFO = { protection_level: "balanced", wallet_balance: 5_000_000 } as SessionInfo;

async function renderMenu(api: Partial<SessionApi> = {}) {
  const sessionApi: SessionApi = { getSession: async () => INFO, resetSession: async () => INFO, ...api };
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <SessionMenu />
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

  it("shows only the protection levels: no API key, Swagger link or session reset (D167)", async () => {
    await renderMenu();
    const text = menu().textContent ?? "";
    expect(text).not.toContain("session_key");
    expect(text).not.toContain("Swagger");
    expect(text).not.toContain("lập trình viên");
    expect(findButton(menu(), "Đặt lại phiên")).toBeNull();
  });
});
