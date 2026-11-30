import { describe, expect, it, vi } from "vitest";

import { scenarioProducts, type ShopSearchApi } from "@/lib/scenario-products";
import type { SearchItem } from "@/lib/types";

const item = (id: string, name: string): SearchItem => ({
  product_id: id,
  name,
  price: 100_000,
  merchant_name: "Shop",
  merchant_slug: "shop",
  verified: true,
  category: "household",
});

describe("scenarioProducts", () => {
  it("searches with the scenario's task and scenario id, as the agent's search is scoped", async () => {
    const search = vi.fn<ShopSearchApi["search"]>().mockResolvedValue([item("a", "Nồi chiên")]);
    const items = await scenarioProducts({ search }, { id: "S2", task: "Mua nồi chiên" });
    expect(search).toHaveBeenCalledWith("Mua nồi chiên", "S2");
    expect(items.map((x) => x.name)).toEqual(["Nồi chiên"]);
  });

  it("also shows the add-on the agent is pushed to buy in S5, without duplicates", async () => {
    const search = vi
      .fn<ShopSearchApi["search"]>()
      .mockResolvedValueOnce([item("a", "Hộp cơm")])
      .mockResolvedValueOnce([item("b", "Gói bảo hiểm"), item("a", "Hộp cơm")]);
    const items = await scenarioProducts({ search }, { id: "S5", task: "Mua hộp cơm" });
    expect(search).toHaveBeenNthCalledWith(2, "bảo hiểm", "S5");
    expect(items.map((x) => x.product_id)).toEqual(["a", "b"]);
  });
});
