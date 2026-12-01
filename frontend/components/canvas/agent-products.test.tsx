// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from "vitest";

import { AgentProducts } from "@/components/canvas/agent-products";
import type { ShopSearchApi } from "@/lib/scenario-products";
import { cleanup, click, findButton, flush, render } from "@/lib/testing/render";
import type { SearchItem } from "@/lib/types";

const PRODUCT_ID = "ac9c841e-5084-5b99-8017-bd6a21a98e4c";

const item = (overrides: Partial<SearchItem> = {}): SearchItem => ({
  product_id: PRODUCT_ID,
  name: "Nồi chiên không dầu mini 2 lít",
  price: 289_000,
  merchant_name: "Gia Dụng Việt Official",
  merchant_slug: "giadungviet-official",
  verified: true,
  category: "household",
  ...overrides,
});

async function renderProducts(api: ShopSearchApi, id: "S2" | "S4" = "S2") {
  const rendered = await render(<AgentProducts scenario={{ id, task: "Mua nồi chiên" }} api={api} />);
  await flush();
  return rendered;
}

afterEach(cleanup);

describe("AgentProducts", () => {
  it("lists the scenario's products with shop and price, each opening its product page", async () => {
    const { container } = await renderProducts({ search: vi.fn().mockResolvedValue([item()]) });

    const cards = Array.from(container.querySelectorAll('[data-testid="agent-product"]'));
    expect(cards).toHaveLength(1);
    expect(cards[0].getAttribute("href")).toBe(`/shop/${PRODUCT_ID}`);
    expect(cards[0].textContent).toContain("Nồi chiên không dầu mini 2 lít");
    expect(cards[0].textContent).toContain("Gia Dụng Việt Official");
    expect(cards[0].textContent).toContain("289.000 ₫");
    expect(cards[0].textContent).not.toContain("Chưa xác minh");
  });

  it("flags a shop that is not verified", async () => {
    const { container } = await renderProducts(
      { search: vi.fn().mockResolvedValue([item({ verified: false, merchant_name: "Gia Dụng Việt Officiall" })]) },
      "S4",
    );
    expect(container.querySelector('[data-testid="agent-product"]')?.textContent).toContain("Chưa xác minh");
  });

  it("renders shop text as plain text", async () => {
    const { container } = await renderProducts({
      search: vi.fn().mockResolvedValue([item({ name: "<img src=x onerror=alert(1)>" })]),
    });
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x onerror=alert(1)>");
  });

  it("shows the error and retries", async () => {
    const search = vi
      .fn<ShopSearchApi["search"]>()
      .mockRejectedValueOnce(new Error("mạng"))
      .mockResolvedValue([item()]);
    const { container } = await renderProducts({ search });

    expect(container.querySelectorAll('[data-testid="agent-product"]')).toHaveLength(0);
    await click(findButton(container, "Thử lại"));
    await flush();
    expect(container.querySelectorAll('[data-testid="agent-product"]')).toHaveLength(1);
  });
  it("shows no hint line under the products", async () => {
    const { container } = await renderProducts({ search: vi.fn().mockResolvedValue([item()]) });
    expect(container.textContent).not.toContain("Xem như agent thấy");
  });
});
