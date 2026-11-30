// @vitest-environment jsdom

import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MandateApi } from "@/components/mandate/mandate-api";
import { MandateEditor } from "@/components/mandate/mandate-editor";
import { type SessionApi, SessionProvider } from "@/components/session-provider";
import { ApiError } from "@/lib/api";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type {
  Mandate,
  MandateCreate,
  MandateDraft,
  MandateParseResponse,
  SessionInfo,
} from "@/lib/types";

const NOW = new Date("2026-11-26T10:00:00+07:00");
const SENTENCE = "Mua đồ gia dụng, tối đa 500k mỗi đơn, 1tr một tuần";

const FULL_DRAFT: MandateDraft = {
  categories: ["household"],
  max_per_order: 500000,
  max_per_week: 1000000,
  max_quantity_per_item: 2,
  merchant_policy: "verified_only",
  ask_above: 300000,
  expires_at: "2026-12-26T16:59:59Z",
};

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

const getSession = vi.fn(async () => ({ wallet_balance: 5_000_000, weekly_spent: 0 }) as SessionInfo);
const sessionApi: SessionApi = { getSession, resetSession: async () => ({}) as SessionInfo };

function parsed(draft: MandateDraft, unclear: MandateParseResponse["unclear_fields"] = [], notes = ""): MandateParseResponse {
  return { draft, unclear_fields: unclear, notes };
}

function fakeApi(overrides: Partial<MandateApi> = {}): MandateApi & { created: MandateCreate[] } {
  const created: MandateCreate[] = [];
  return {
    created,
    getActive: async () => ACTIVE,
    parse: async () => parsed(FULL_DRAFT),
    create: async (body) => {
      created.push(body);
      return { ...ACTIVE, ...body, id: "0b8e9f0e-0000-4000-8000-0000000000bb" } as Mandate;
    },
    ...overrides,
  };
}

async function renderEditor(api: MandateApi, props: Partial<Parameters<typeof MandateEditor>[0]> = {}) {
  const rendered = await render(
    <SessionProvider api={sessionApi}>
      <MandateEditor api={api} now={() => NOW} {...props} />
    </SessionProvider>,
  );
  await flush();
  return rendered;
}

async function typeInto(element: HTMLInputElement | HTMLTextAreaElement | null, value: string) {
  if (!element) throw new Error("typeInto: element not found");
  const prototype = element instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(prototype, "value")!.set!;
  await act(async () => {
    setter.call(element, value);
    element.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

function field(container: HTMLElement, name: string): HTMLInputElement | null {
  return container.querySelector(`#mandate-field-${name}`);
}

async function draftFrom(container: HTMLElement, text = SENTENCE) {
  await typeInto(container.querySelector("textarea"), text);
  await click(findButton(container, "Tạo bản nháp"));
  await flush();
}

afterEach(() => {
  cleanup();
  getSession.mockClear();
});

describe("MandateEditor", () => {
  it("prefills the form from the parsed sentence and shows the notes", async () => {
    const api = fakeApi({ parse: async () => parsed(FULL_DRAFT, [], "Mình đã hiểu đủ các giới hạn.") });
    const { container } = await renderEditor(api);
    expect(field(container, "max_per_week")).toBeNull();

    await draftFrom(container);

    expect(field(container, "max_per_order")?.value).toBe("500.000");
    expect(field(container, "max_per_week")?.value).toBe("1.000.000");
    expect(field(container, "ask_above")?.value).toBe("300.000");
    expect(field(container, "max_quantity_per_item")?.value).toBe("2");
    expect(field(container, "expires_at")?.value).toBe("2026-12-26");
    expect(container.textContent).toContain("Mình đã hiểu đủ các giới hạn.");
    expect(findButton(container, "Xác nhận ủy quyền")?.disabled).toBe(false);
  });

  it("disables parsing for an empty or too long sentence", async () => {
    const parse = vi.fn(async () => parsed(FULL_DRAFT));
    const { container } = await renderEditor(fakeApi({ parse }));
    expect(findButton(container, "Tạo bản nháp")?.disabled).toBe(true);

    await typeInto(container.querySelector("textarea"), "a".repeat(1001));
    expect(findButton(container, "Tạo bản nháp")?.disabled).toBe(true);

    await click(findButton(container, "Tạo bản nháp"));
    expect(parse).not.toHaveBeenCalled();
  });

  it("marks unclear quantity and expiry, asks them, and fills the safe defaults", async () => {
    const draft = { ...FULL_DRAFT, max_quantity_per_item: null, expires_at: null };
    const api = fakeApi({ parse: async () => parsed(draft, ["max_quantity_per_item", "expires_at"]) });
    const { container } = await renderEditor(api);
    await draftFrom(container);

    expect(field(container, "max_quantity_per_item")?.getAttribute("aria-invalid")).toBe("true");
    expect(field(container, "expires_at")?.getAttribute("aria-invalid")).toBe("true");
    expect(field(container, "max_quantity_per_item")?.value).toBe("");
    expect(container.textContent).toContain("Mỗi món tối đa mấy cái?");
    expect(container.textContent).toContain("Ủy quyền này dùng đến khi nào?");
    expect(findButton(container, "Xác nhận ủy quyền")?.disabled).toBe(true);

    await click(findButton(container, "Dùng mặc định an toàn"));

    expect(field(container, "max_quantity_per_item")?.value).toBe("1");
    expect(field(container, "expires_at")?.value).toBe("2026-12-26");
    expect(field(container, "max_quantity_per_item")?.getAttribute("aria-invalid")).toBe("false");
    expect(field(container, "expires_at")?.getAttribute("aria-invalid")).toBe("false");
    expect(findButton(container, "Xác nhận ủy quyền")?.disabled).toBe(false);
  });

  it("clears the red state of the quantity when a suggestion chip is picked", async () => {
    const draft = { ...FULL_DRAFT, max_quantity_per_item: null, expires_at: null };
    const api = fakeApi({ parse: async () => parsed(draft, ["max_quantity_per_item", "expires_at"]) });
    const { container } = await renderEditor(api);
    await draftFrom(container);

    await click(findButton(container, "2"));
    expect(field(container, "max_quantity_per_item")?.value).toBe("2");
    expect(field(container, "max_quantity_per_item")?.getAttribute("aria-invalid")).toBe("false");
    expect(field(container, "expires_at")?.getAttribute("aria-invalid")).toBe("true");
    expect(findButton(container, "Xác nhận ủy quyền")?.disabled).toBe(true);

    await click(findButton(container, "7 ngày"));
    expect(field(container, "expires_at")?.value).toBe("2026-12-03");
    expect(findButton(container, "Xác nhận ủy quyền")?.disabled).toBe(false);
  });

  it("keeps a prefilled unclear category ticked and lets the user keep it as is", async () => {
    const api = fakeApi({ parse: async () => parsed(FULL_DRAFT, ["categories"]) });
    const { container } = await renderEditor(api);
    await draftFrom(container);

    const group = container.querySelector('[data-field="categories"]');
    expect(group?.getAttribute("data-invalid")).toBe("true");
    expect(group?.querySelector('[role="checkbox"][aria-checked="true"]')).not.toBeNull();
    expect(container.textContent).toContain("Agent được mua thuộc danh mục nào?");
    expect(findButton(container, "Xác nhận ủy quyền")?.disabled).toBe(true);

    await click(findButton(container, "Giữ nguyên"));

    expect(container.querySelector('[data-field="categories"]')?.getAttribute("data-invalid")).toBeNull();
    expect(findButton(container, "Giữ nguyên")).toBeNull();
    expect(findButton(container, "Xác nhận ủy quyền")?.disabled).toBe(false);
  });

  it("blocks confirmation with a message when ask above exceeds the per-order limit", async () => {
    const api = fakeApi({ parse: async () => parsed({ ...FULL_DRAFT, ask_above: 600000 }) });
    const { container } = await renderEditor(api);
    await draftFrom(container);

    expect(findButton(container, "Xác nhận ủy quyền")?.disabled).toBe(true);
    expect(container.textContent).toContain("không được lớn hơn hạn mức mỗi đơn");
    expect(field(container, "ask_above")?.getAttribute("aria-invalid")).toBe("true");
  });

  it("sends the typed sentence as raw_text when confirming a parsed draft", async () => {
    const api = fakeApi();
    const onConfirmed = vi.fn();
    const { container } = await renderEditor(api, { onConfirmed });
    await draftFrom(container);

    await click(findButton(container, "Xác nhận ủy quyền"));
    await flush();

    expect(api.created).toHaveLength(1);
    expect(api.created[0]).toMatchObject({
      raw_text: SENTENCE,
      max_per_order: 500000,
      expires_at: "2026-12-26T23:59:59+07:00",
    });
    expect(onConfirmed).toHaveBeenCalledOnce();
    expect(getSession).toHaveBeenCalledTimes(2);
  });

  it("shows the server's message and keeps the previous form when parsing is refused", async () => {
    let calls = 0;
    const api = fakeApi({
      parse: async () => {
        calls += 1;
        if (calls === 2) throw new ApiError(429, "RATE_LIMITED", "Bạn đã dùng hết lượt phân tích.");
        return parsed(FULL_DRAFT);
      },
    });
    const { container } = await renderEditor(api);
    await draftFrom(container);
    await click(findButton(container, "Tạo bản nháp"));
    await flush();

    expect(container.textContent).toContain("Bạn đã dùng hết lượt phân tích.");
    expect(field(container, "max_per_week")?.value).toBe("1.000.000");
  });

  it("shows the server's message and keeps the values when confirmation is rejected", async () => {
    const api = fakeApi({
      create: async () => {
        throw new ApiError(422, "VALIDATION_ERROR", "Ngày hết hạn phải ở tương lai.");
      },
    });
    const onConfirmed = vi.fn();
    const { container } = await renderEditor(api, { onConfirmed });
    await draftFrom(container);
    await click(findButton(container, "Xác nhận ủy quyền"));
    await flush();

    expect(container.textContent).toContain("Ngày hết hạn phải ở tương lai.");
    expect(field(container, "max_per_week")?.value).toBe("1.000.000");
    expect(onConfirmed).not.toHaveBeenCalled();
  });

  it("shows Đang tạo bản nháp… and aria-busy while the sentence is parsed", async () => {
    const api = fakeApi({ parse: () => new Promise<MandateParseResponse>(() => {}) });
    const { container } = await renderEditor(api);

    await typeInto(container.querySelector("textarea"), SENTENCE);
    await click(findButton(container, "Tạo bản nháp"));

    const busy = container.querySelectorAll('button[aria-busy="true"]');
    expect(busy).toHaveLength(1);
    expect(busy[0].textContent).toContain("Đang tạo bản nháp…");
  });

  it("shows Đang xác nhận… and aria-busy while the mandate is confirmed", async () => {
    const api = fakeApi({ create: () => new Promise<Mandate>(() => {}) });
    const { container } = await renderEditor(api);
    await draftFrom(container);

    await click(findButton(container, "Xác nhận ủy quyền"));

    const busy = container.querySelectorAll('button[aria-busy="true"]');
    expect(busy).toHaveLength(1);
    expect(busy[0].textContent).toContain("Đang xác nhận…");
  });

  it("fills the sentence box from an example chip without calling the parser", async () => {
    const parse = vi.fn(async () => parsed(FULL_DRAFT));
    const { container } = await renderEditor(fakeApi({ parse }));
    const chips = container.querySelectorAll<HTMLButtonElement>('[data-testid="mandate-example"]');
    expect(chips).toHaveLength(3);
    expect(findButton(container, "Tạo bản nháp")?.disabled).toBe(true);

    await click(chips[1]);

    // The chip shows a short label; the box gets the full sentence it stands for (D168).
    expect(chips[1].textContent).toBe("Đồ điện tử · 1tr/đơn");
    const sentence = chips[1].title;
    expect(sentence.length).toBeGreaterThan(chips[1].textContent!.length);
    expect(sentence.length).toBeLessThanOrEqual(1000);
    expect(container.querySelector("textarea")?.value).toBe(sentence);
    expect(findButton(container, "Tạo bản nháp")?.disabled).toBe(false);
    expect(parse).not.toHaveBeenCalled();
  });

  it("shows no example chips when editing the active mandate", async () => {
    const { container } = await renderEditor(fakeApi(), { initial: ACTIVE });
    expect(container.querySelector('[data-testid="mandate-example"]')).toBeNull();
  });

  it("edits the active mandate by its chip: focuses the field and sends a regenerated raw_text", async () => {
    const api = fakeApi();
    const onConfirmed = vi.fn();
    const { container } = await renderEditor(api, { initial: ACTIVE, focusField: "max_per_week", onConfirmed });

    expect(container.querySelector("textarea")).toBeNull();
    expect(document.activeElement).toBe(field(container, "max_per_week"));

    await typeInto(field(container, "max_per_week"), "1.500.000");
    await click(findButton(container, "Xác nhận ủy quyền"));
    await flush();

    expect(api.created).toHaveLength(1);
    expect(api.created[0].max_per_week).toBe(1500000);
    expect(api.created[0].raw_text).toContain("1.500.000 ₫/tuần");
    expect(onConfirmed).toHaveBeenCalledOnce();
  });
});
