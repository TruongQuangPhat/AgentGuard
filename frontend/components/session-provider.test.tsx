// @vitest-environment jsdom

import { useState } from "react";
import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { type SessionApi, SessionProvider, useSession } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { SessionInfo, SessionUpdate } from "@/lib/types";

const INFO = { protection_level: "balanced", wallet_balance: 5_000_000 } as SessionInfo;

function Probe() {
  const { state, setProtectionLevel } = useSession();
  const [error, setError] = useState<string | null>(null);
  return (
    <div>
      <span data-testid="level">{state.status === "ready" ? state.info.protection_level : state.status}</span>
      <button onClick={async () => setError(await setProtectionLevel("strict"))}>strict</button>
      <span data-testid="error">{error ?? ""}</span>
    </div>
  );
}

afterEach(cleanup);

describe("SessionProvider.setProtectionLevel", () => {
  it("sends PATCH /session and updates every reader at once", async () => {
    const bodies: SessionUpdate[] = [];
    const api: SessionApi = {
      getSession: async () => INFO,
      resetSession: async () => INFO,
      updateSession: async (body) => {
        bodies.push(body);
        return { ...INFO, protection_level: body.protection_level } as SessionInfo;
      },
    };
    const { container } = await render(
      <SessionProvider api={api}>
        <Probe />
        <Probe />
      </SessionProvider>,
    );
    await flush();
    await click(findButton(container, "strict"));
    await flush();

    expect(bodies).toEqual([{ protection_level: "strict" }]);
    const levels = Array.from(container.querySelectorAll('[data-testid="level"]')).map((e) => e.textContent);
    expect(levels).toEqual(["strict", "strict"]);
  });

  it("keeps the current level and returns the server's message when the change fails", async () => {
    const message = "Không kết nối được máy chủ AgentGuard. Vui lòng kiểm tra mạng rồi thử lại.";
    const api: SessionApi = {
      getSession: async () => INFO,
      resetSession: async () => INFO,
      updateSession: async () => {
        throw new ApiError(0, "NETWORK", message);
      },
    };
    const { container } = await render(
      <SessionProvider api={api}>
        <Probe />
      </SessionProvider>,
    );
    await flush();
    await act(async () => {
      findButton(container, "strict")!.click();
    });
    await flush();

    expect(container.querySelector('[data-testid="level"]')!.textContent).toBe("balanced");
    expect(container.querySelector('[data-testid="error"]')!.textContent).toBe(message);
  });
});
