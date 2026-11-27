/** API adapter for the mandate page; injectable so components can be tested without a backend. */

import { getApi, unwrap } from "@/lib/api";
import type { Mandate, MandateCreate, MandateParseResponse } from "@/lib/types";

export interface MandateApi {
  getActive(): Promise<Mandate>;
  parse(text: string): Promise<MandateParseResponse>;
  create(body: MandateCreate): Promise<Mandate>;
}

export const defaultMandateApi: MandateApi = {
  async getActive() {
    return unwrap(await getApi().client.GET("/v1/mandates/active"));
  },
  async parse(text) {
    return unwrap(await getApi().client.POST("/v1/mandates/parse", { body: { text } }));
  },
  async create(body) {
    return unwrap(await getApi().client.POST("/v1/mandates", { body }));
  },
};
