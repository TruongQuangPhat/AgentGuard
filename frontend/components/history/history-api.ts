import { getApi, unwrap } from "@/lib/api";
import type { ApprovalResult, PaymentIntentSummary } from "@/lib/types";

const PAGE_SIZE = 50;

export interface HistoryApi {
  /** Newest first; `pending_approval` narrows to the items waiting for the user. */
  list(status?: "pending_approval"): Promise<PaymentIntentSummary[]>;
  resolve(intentId: string, approved: boolean): Promise<ApprovalResult>;
}

export const defaultHistoryApi: HistoryApi = {
  async list(status) {
    const result = unwrap(
      await getApi().client.GET("/v1/payment-intents", {
        params: { query: { ...(status ? { status } : {}), limit: PAGE_SIZE } },
      }),
    );
    return result.items;
  },
  async resolve(intentId, approved) {
    return unwrap(
      await getApi().client.POST("/v1/payment-intents/{intent_id}/approval", {
        params: { path: { intent_id: intentId } },
        body: { approved },
      }),
    );
  },
};
