/**
 * Typed API client (openapi-fetch over the types generated from contracts/openapi.json).
 *
 * - Every request except `POST /session` carries `Authorization: Bearer <session_key>`.
 * - On 401 the session is renewed once and the request retried once (stale or reset key).
 * - Errors use the common `{ error: { code, message } }` format; `ApiError.message` is the server's Vietnamese
 *   message, or a Vietnamese fallback for network failures.
 */

import createClient from "openapi-fetch";

import { browserStorage, SessionManager } from "@/lib/session";
import type { ErrorCode, paths, SessionCreated } from "@/lib/types";

export const NETWORK_ERROR_MESSAGE =
  "Không kết nối được máy chủ AgentGuard. Vui lòng kiểm tra mạng rồi thử lại.";
export const UNEXPECTED_ERROR_MESSAGE = "Đã có lỗi không mong muốn xảy ra. Vui lòng thử lại sau.";
export const MISSING_CONFIG_MESSAGE = "Ứng dụng chưa được cấu hình địa chỉ máy chủ.";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: ErrorCode | "NETWORK" | "CONFIG",
    message: string,
    readonly details: Record<string, unknown> | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function apiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_BASE ?? "").replace(/\/+$/, "");
}

type FetchImpl = (input: Request) => Promise<Response>;

const UNCONFIGURED_BASE_URL = "https://api-base-not-configured.invalid";

const SESSION_PATH = "/session";

function isCreateSession(request: Request): boolean {
  return request.method === "POST" && new URL(request.url).pathname.replace(/\/+$/, "") === SESSION_PATH;
}

async function send(fetchImpl: FetchImpl, request: Request): Promise<Response> {
  try {
    return await fetchImpl(request);
  } catch {
    throw new ApiError(0, "NETWORK", NETWORK_ERROR_MESSAGE);
  }
}

/** Wraps fetch with the Bearer header and a single renew-and-retry on 401. */
export function createAuthFetch(session: SessionManager, fetchImpl: FetchImpl): FetchImpl {
  return async (request: Request) => {
    if (isCreateSession(request)) return send(fetchImpl, request);

    const retryCopy = request.clone();
    const key = await session.getKey();
    const first = new Request(request, { headers: withBearer(request.headers, key) });
    const response = await send(fetchImpl, first);
    if (response.status !== 401) return response;

    const renewed = await session.renew(key);
    return send(fetchImpl, new Request(retryCopy, { headers: withBearer(retryCopy.headers, renewed) }));
  };
}

function withBearer(headers: Headers, key: string): Headers {
  const result = new Headers(headers);
  result.set("Authorization", `Bearer ${key}`);
  return result;
}

/** Turn a non-2xx response body into an ApiError. */
export function toApiError(status: number, body: unknown): ApiError {
  if (body && typeof body === "object" && "error" in body) {
    const error = (body as { error?: { code?: unknown; message?: unknown; details?: unknown } }).error;
    if (error && typeof error.code === "string" && typeof error.message === "string") {
      const details =
        error.details && typeof error.details === "object"
          ? (error.details as Record<string, unknown>)
          : null;
      return new ApiError(status, error.code as ErrorCode, error.message, details);
    }
  }
  return new ApiError(status, "INTERNAL", UNEXPECTED_ERROR_MESSAGE);
}

/** Unwrap an openapi-fetch result: return data or throw ApiError. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.response.ok && result.data !== undefined) return result.data;
  throw toApiError(result.response.status, result.error);
}

export function createApi(options: {
  baseUrl: string;
  fetchImpl?: FetchImpl;
  storage?: ReturnType<typeof browserStorage>;
}) {
  const baseFetch: FetchImpl = options.fetchImpl ?? ((request) => fetch(request));

  const createSession = async (): Promise<string> => {
    if (!options.baseUrl) throw new ApiError(0, "CONFIG", MISSING_CONFIG_MESSAGE);
    const response = await send(
      baseFetch,
      new Request(`${options.baseUrl}${SESSION_PATH}`, { method: "POST" }),
    );
    const body: unknown = await response.json().catch(() => null);
    if (!response.ok) throw toApiError(response.status, body);
    return (body as SessionCreated).session_key;
  };

  const session = new SessionManager(createSession, options.storage ?? null);
  const authFetch = createAuthFetch(session, baseFetch);
  const client = createClient<paths>({
    // Without a base URL, requests would silently go to the frontend's own origin.
    baseUrl: options.baseUrl || UNCONFIGURED_BASE_URL,
    fetch: async (request: Request) => {
      if (!options.baseUrl) throw new ApiError(0, "CONFIG", MISSING_CONFIG_MESSAGE);
      return authFetch(request);
    },
  });
  return { client, session };
}

let browserApi: ReturnType<typeof createApi> | null = null;

/** The shared client for the browser (one session per tab and origin). */
export function getApi(): ReturnType<typeof createApi> {
  if (!browserApi) {
    browserApi = createApi({ baseUrl: apiBaseUrl(), storage: browserStorage() });
  }
  return browserApi;
}
