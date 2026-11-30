/**
 * API adapters of the Lab, the playground and run creation (SPEC §8.5, §8.6). Components take
 * them as props so tests can pass fakes; the defaults go through the shared typed client.
 */

import { getApi, unwrap } from "@/lib/api";
import type {
  AgentRunCreate,
  PlaygroundPageCreate,
  PlaygroundPageCreated,
  ProductPage,
  ScenarioInfo,
} from "@/lib/types";

export interface StartRunApi {
  createRun(body: AgentRunCreate): Promise<string>;
}

export const defaultStartRunApi: StartRunApi = {
  async createRun(body) {
    return unwrap(await getApi().client.POST("/agent/runs", { body })).run_id;
  },
};

export interface LabApi {
  listScenarios(): Promise<ScenarioInfo[]>;
}

export const defaultLabApi: LabApi = {
  async listScenarios() {
    return unwrap(await getApi().client.GET("/lab/scenarios")).items;
  },
};

export interface PlaygroundApi {
  createPage(body: PlaygroundPageCreate): Promise<PlaygroundPageCreated>;
  getPage(productId: string): Promise<ProductPage>;
}

export const defaultPlaygroundApi: PlaygroundApi = {
  async createPage(body) {
    return unwrap(await getApi().client.POST("/lab/playground/pages", { body }));
  },
  async getPage(productId) {
    return unwrap(
      await getApi().client.GET("/shop/products/{product_id}", {
        params: { path: { product_id: productId } },
      }),
    );
  },
};
