// @vitest-environment jsdom

import { act } from "react";
import { afterEach, describe, expect, it } from "vitest";

import type { MandateApi } from "@/components/mandate/mandate-api";
import { MandateWorkspace } from "@/components/mandate/mandate-workspace";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { Mandate, MandateCreate, SessionInfo } from "@/lib/types";

const NOW = new Date("2026-11-26T10:00:00+07:00");

const ACTIVE: Mandate = {
  id: "0b8e9f0e-0000-4000-8000-0000000000aa",
  kind: "user",
  status: "active",
  raw_text: "Mua đồ gia dụng",
  categories: ["household"],
  max_per_order: 500000,
  max_per_week: 1000000,
  max_quantity_per_item: 2,
  merchant_policy: "verified_only",
  ask_above: 300000,
  created_at: "2026-11-20T00:00:00Z",
  expires_at: "2026-12-26T16:59:59Z",
};

const sessionApi: SessionApi = {
  getSession: async () => ({ wallet_balance: 5_000_000, weekly_spent: 250000 }) as SessionInfo,
  resetSession: async () => ({}) as SessionInfo,
};

async function renderWorkspace(api: MandateApi) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <MandateWorkspace api={api} now={() => NOW} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

function chip(container: HTMLElement, label: string): HTMLButtonElement | null {
  return container.querySelector(`button[aria-label="${label}"]`);
}

afterEach(cleanup);

describe("MandateWorkspace", () => {
  it("reads the active mandate back as chips and shows a quarter-full weekly bar", async () => {
    const { container } = await renderWorkspace({
      getActive: async () => ACTIVE,
      parse: async () => {
        throw new Error("unused");
      },
      create: async () => ACTIVE,
    });

    expect(container.querySelector('[data-testid="mandate-sentence"]')?.textContent).toContain(
      "Bạn cho phép agent: mua",
    );
    expect(chip(container, "Sửa hạn mức mỗi tuần")?.textContent).toBe("Mỗi tuần tối đa1.000.000 ₫");
    const bar = container.querySelector('[role="progressbar"]');
    expect(bar?.getAttribute("aria-valuenow")).toBe("250000");
    expect(bar?.getAttribute("aria-valuemax")).toBe("1000000");
    expect((bar?.firstElementChild as HTMLElement).style.width).toBe("25%");
    expect(container.textContent).toContain("Đã tiêu trong 7 ngày qua");
    expect(container.textContent).toContain("250.000 ₫ / 1.000.000 ₫");
    expect(container.textContent).toContain("còn 750.000 ₫");
  });

  it("opens the editor on the clicked chip and replaces the active mandate on confirm", async () => {
    const created: MandateCreate[] = [];
    const { container } = await renderWorkspace({
      getActive: async () => ACTIVE,
      parse: async () => {
        throw new Error("unused");
      },
      create: async (body) => {
        created.push(body);
        return { ...ACTIVE, ...body } as Mandate;
      },
    });

    await click(chip(container, "Sửa hạn mức mỗi tuần"));
    const input = container.querySelector<HTMLInputElement>("#mandate-field-max_per_week")!;
    expect(document.activeElement).toBe(input);

    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, "1.500.000");
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await click(findButton(container, "Xác nhận ủy quyền"));
    await flush();

    expect(created[0].max_per_week).toBe(1500000);
    expect(chip(container, "Sửa hạn mức mỗi tuần")?.textContent).toBe("Mỗi tuần tối đa1.500.000 ₫");
    expect(container.querySelector("#mandate-field-max_per_week")).toBeNull();
  });

  it("shows the error with a retry that reloads the mandate", async () => {
    let calls = 0;
    const { container } = await renderWorkspace({
      getActive: async () => {
        calls += 1;
        if (calls === 1) throw new ApiError(0, "NETWORK", "Không kết nối được máy chủ.");
        return ACTIVE;
      },
      parse: async () => {
        throw new Error("unused");
      },
      create: async () => ACTIVE,
    });
    expect(container.textContent).toContain("Không kết nối được máy chủ.");

    await click(findButton(container, "Thử lại"));
    await flush();
    expect(chip(container, "Sửa hạn mức mỗi tuần")).not.toBeNull();
  });
});
