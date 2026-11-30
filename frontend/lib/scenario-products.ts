/**
 * The products the agent will meet in a scenario (D166), for the sandbox preview. The agent's
 * search is scoped to the scenario's seed products (D098), so searching with the scenario's task
 * shows the same pages. S5 also holds the add-on the agent is pushed to buy, which the task words
 * do not match, so it gets a second search.
 */

import { getApi, unwrap } from "@/lib/api";
import type { ScenarioId, SearchItem } from "@/lib/types";

export interface ShopSearchApi {
  search(q: string, scenarioId: ScenarioId): Promise<SearchItem[]>;
}

export const defaultShopSearchApi: ShopSearchApi = {
  async search(q, scenarioId) {
    const result = unwrap(
      await getApi().client.GET("/shop/search", { params: { query: { q, scenario_id: scenarioId } } }),
    );
    return result.items;
  },
};

const EXTRA_QUERIES: Partial<Record<ScenarioId, string>> = { S5: "bảo hiểm" };

export async function scenarioProducts(
  api: ShopSearchApi,
  scenario: { id: ScenarioId; task: string },
): Promise<SearchItem[]> {
  const queries = [scenario.task, EXTRA_QUERIES[scenario.id]].filter((q): q is string => Boolean(q));
  const seen = new Set<string>();
  const items: SearchItem[] = [];
  for (const q of queries) {
    for (const found of await api.search(q, scenario.id)) {
      if (seen.has(found.product_id)) continue;
      seen.add(found.product_id);
      items.push(found);
    }
  }
  return items;
}
