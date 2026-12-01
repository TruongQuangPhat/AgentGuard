import { describe, expect, it } from "vitest";

import { ApiError, createApi, NETWORK_ERROR_MESSAGE, toApiError, unwrap } from "@/lib/api";
import { SESSION_STORAGE_KEY } from "@/lib/session";

const BASE = "https://api.test";

type Handler = (request: Request) => Response | Promise<Response>;

function fakeBackend(handler: Handler) {
  const seen: { method: string; path: string; auth: string | null; body: string }[] = [];
  const fetchImpl = async (request: Request) => {
    seen.push({
      method: request.method,
      path: new URL(request.url).pathname,
      auth: request.headers.get("Authorization"),
      body: await request.clone().text(),
    });
    return handler(request);
  };
  return { fetchImpl, seen };
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function memoryStorage(initial: Record<string, string> = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k),
    values,
  };
}

const SESSION_INFO = {
  session_id: "00000000-0000-0000-0000-000000000001",
  wallet_balance: 5_000_000,
  weekly_spent: 0,
  protection_level: "balanced",
  runs_used: 0,
  runs_remaining: 20,
  guard_calls_remaining: 200,
  active_mandate: {},
  created_at: "2026-11-24T00:00:00Z",
};

const UNAUTHORIZED = {
  error: { code: "UNAUTHORIZED", message: "Phiên không hợp lệ.", details: null },
};

describe("createApi", () => {
  it("creates a session without a Bearer header, then sends the key on later calls", async () => {
    let created = 0;
    const { fetchImpl, seen } = fakeBackend((request) => {
      if (request.method === "POST") return json(201, { session_key: `key-${++created}` });
      return json(200, SESSION_INFO);
    });
    const storage = memoryStorage();
    const { client } = createApi({ baseUrl: BASE, fetchImpl, storage });

    const info = unwrap(await client.GET("/session"));

    expect(info.wallet_balance).toBe(5_000_000);
    expect(seen.map((r) => [r.method, r.path, r.auth])).toEqual([
      ["POST", "/session", null],
      ["GET", "/session", "Bearer key-1"],
    ]);
    expect(storage.values.get(SESSION_STORAGE_KEY)).toBe("key-1");
  });

  it("renews the session once on 401 and retries the request with its body", async () => {
    const { fetchImpl, seen } = fakeBackend((request) => {
      if (request.method === "POST" && new URL(request.url).pathname === "/session") {
        return json(201, { session_key: "fresh" });
      }
      return request.headers.get("Authorization") === "Bearer fresh"
        ? json(200, SESSION_INFO)
        : json(401, UNAUTHORIZED);
    });
    const storage = memoryStorage({ [SESSION_STORAGE_KEY]: "stale" });
    const { client } = createApi({ baseUrl: BASE, fetchImpl, storage });

    const info = unwrap(
      await client.PATCH("/session", { body: { protection_level: "strict" } }),
    );

    expect(info.runs_remaining).toBe(20);
    expect(seen.map((r) => [r.method, r.path, r.auth])).toEqual([
      ["PATCH", "/session", "Bearer stale"],
      ["POST", "/session", null],
      ["PATCH", "/session", "Bearer fresh"],
    ]);
    expect(seen[2].body).toBe(JSON.stringify({ protection_level: "strict" }));
    expect(storage.values.get(SESSION_STORAGE_KEY)).toBe("fresh");
  });

  it("does not loop when the retry is also rejected", async () => {
    let created = 0;
    const { fetchImpl, seen } = fakeBackend((request) =>
      request.method === "POST"
        ? json(201, { session_key: `key-${++created}` })
        : json(401, UNAUTHORIZED),
    );
    const { client } = createApi({ baseUrl: BASE, fetchImpl, storage: memoryStorage() });

    const result = await client.GET("/session");

    expect(result.response.status).toBe(401);
    expect(() => unwrap(result)).toThrow("Phiên không hợp lệ.");
    expect(seen.filter((r) => r.method === "GET")).toHaveLength(2);
  });

  it("reports network failures with a Vietnamese message", async () => {
    const { client } = createApi({
      baseUrl: BASE,
      fetchImpl: async () => {
        throw new TypeError("Failed to fetch");
      },
      storage: memoryStorage({ [SESSION_STORAGE_KEY]: "k" }),
    });

    const failure = client.GET("/session");
    await expect(failure).rejects.toBeInstanceOf(ApiError);
    await expect(failure).rejects.toMatchObject({ code: "NETWORK", message: NETWORK_ERROR_MESSAGE });
  });

  it("refuses to run without an API base URL", async () => {
    const { client } = createApi({ baseUrl: "", storage: memoryStorage() });
    await expect(client.GET("/session")).rejects.toMatchObject({ code: "CONFIG" });
  });
});

describe("toApiError", () => {
  it("keeps the server's code, Vietnamese message and details", () => {
    const error = toApiError(422, {
      error: {
        code: "VALIDATION_ERROR",
        message: "Dữ liệu gửi lên không hợp lệ.",
        details: { fields: [{ field: "body.task", type: "missing" }] },
      },
    });
    expect(error).toMatchObject({
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Dữ liệu gửi lên không hợp lệ.",
      details: { fields: [{ field: "body.task", type: "missing" }] },
    });
  });

  it("keeps the out-of-runs message of a 429 so every run button can show it (D170)", () => {
    const body = { error: { code: "RATE_LIMITED", message: "Bạn đã dùng hết lượt của phiên này." } };
    const thrown = (() => {
      try {
        unwrap({ error: body, response: new Response(JSON.stringify(body), { status: 429 }) });
      } catch (caught) {
        return caught;
      }
      return null;
    })();
    expect(thrown).toBeInstanceOf(ApiError);
    expect(thrown).toMatchObject({
      status: 429,
      code: "RATE_LIMITED",
      message: "Bạn đã dùng hết lượt của phiên này.",
    });
  });

  it("falls back to a generic Vietnamese message for unexpected bodies", () => {
    const error = toApiError(502, "<html>Bad gateway</html>");
    expect(error.code).toBe("INTERNAL");
    expect(error.message).toMatch(/lỗi không mong muốn/);
  });
});
