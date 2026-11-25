/**
 * Run events over Server-Sent Events, read with `fetch` + `ReadableStream` (D112) so the
 * session key travels in the `Authorization` header, never in the URL (SPEC §6).
 *
 * Server contract (SPEC §10.3): every connection replays the run from idx 0, then follows it
 * live; `: ping` comments arrive every 15 seconds; the stream ends once the run has finished.
 * The client keeps events by `idx` (duplicates from a replay are dropped) and reconnects when
 * the connection drops before `run_finished`, or when the tab becomes visible again.
 */

import { ApiError, apiBaseUrl, getApi, NETWORK_ERROR_MESSAGE, toApiError } from "@/lib/api";
import type { RunEvent } from "@/lib/types";

export interface SseMessage {
  id: string | null;
  event: string;
  data: string;
}

/** Incremental parser for the `text/event-stream` format (WHATWG HTML §9.2). */
export class SseParser {
  private buffer = "";
  private data: string[] = [];
  private event = "";
  private id: string | null = null;

  /** Feed a decoded chunk; returns the messages completed by it. */
  feed(chunk: string): SseMessage[] {
    this.buffer += chunk;
    const messages: SseMessage[] = [];
    let newline: number;
    while ((newline = this.nextLineEnd()) !== -1) {
      let line = this.buffer.slice(0, newline);
      // CRLF counts as one line ending; a lone CR is a line ending too.
      const skip = this.buffer[newline] === "\r" && this.buffer[newline + 1] === "\n" ? 2 : 1;
      this.buffer = this.buffer.slice(newline + skip);
      if (line.endsWith("\r")) line = line.slice(0, -1);
      const message = this.processLine(line);
      if (message) messages.push(message);
    }
    return messages;
  }

  private nextLineEnd(): number {
    const lf = this.buffer.indexOf("\n");
    const cr = this.buffer.indexOf("\r");
    if (cr === -1) return lf;
    // A CR at the very end may be the first half of a CRLF split across chunks.
    if (cr === this.buffer.length - 1) return lf === -1 ? -1 : Math.min(lf, cr);
    return lf === -1 ? cr : Math.min(lf, cr);
  }

  private processLine(line: string): SseMessage | null {
    if (line === "") {
      if (this.data.length === 0) {
        this.event = "";
        return null;
      }
      const message = { id: this.id, event: this.event || "message", data: this.data.join("\n") };
      this.data = [];
      this.event = "";
      return message;
    }
    if (line.startsWith(":")) return null; // comment, e.g. the `: ping` heartbeat
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "data") this.data.push(value);
    else if (field === "event") this.event = value;
    else if (field === "id" && !value.includes("\0")) this.id = value;
    return null;
  }
}

/** Merge events by idx: keeps the first copy of each idx, sorted. */
export function mergeEvents(current: readonly RunEvent[], incoming: readonly RunEvent[]): RunEvent[] {
  if (incoming.length === 0) return current as RunEvent[];
  const byIdx = new Map<number, RunEvent>();
  for (const event of current) byIdx.set(event.idx, event);
  let changed = false;
  for (const event of incoming) {
    if (!byIdx.has(event.idx)) {
      byIdx.set(event.idx, event);
      changed = true;
    }
  }
  if (!changed) return current as RunEvent[];
  return [...byIdx.values()].sort((a, b) => a.idx - b.idx);
}

export function isFinished(events: readonly RunEvent[]): boolean {
  return events.some((event) => event.type === "run_finished");
}

export interface StreamOptions {
  url: string;
  getKey: () => Promise<string>;
  onEvent: (event: RunEvent) => void;
  signal: AbortSignal;
  fetchImpl?: (input: Request) => Promise<Response>;
}

/**
 * Open one SSE connection and deliver its events until the server closes it. Resolves on a
 * normal end, rejects with ApiError on an HTTP error or a network failure; an abort resolves.
 */
export async function streamOnce(options: StreamOptions): Promise<void> {
  const fetchImpl = options.fetchImpl ?? ((request: Request) => fetch(request));
  const key = await options.getKey();
  const request = new Request(options.url, {
    headers: { Authorization: `Bearer ${key}`, Accept: "text/event-stream" },
    cache: "no-store",
    signal: options.signal,
  });

  let response: Response;
  try {
    response = await fetchImpl(request);
  } catch (error) {
    if (options.signal.aborted) return;
    throw new ApiError(0, "NETWORK", NETWORK_ERROR_MESSAGE, { cause: String(error) });
  }
  if (!response.ok || !response.body) {
    const body: unknown = await response.json().catch(() => null);
    throw toApiError(response.status, body);
  }

  const parser = new SseParser();
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) return;
      for (const message of parser.feed(value)) {
        let event: RunEvent;
        try {
          event = JSON.parse(message.data) as RunEvent;
        } catch {
          continue; // never break the timeline on one bad line
        }
        options.onEvent(event);
      }
    }
  } catch (error) {
    if (options.signal.aborted) return;
    throw new ApiError(0, "NETWORK", NETWORK_ERROR_MESSAGE, { cause: String(error) });
  } finally {
    reader.releaseLock();
  }
}

export interface FollowOptions {
  runId: string;
  onEvent: (event: RunEvent) => void;
  /** Called with a Vietnamese message while reconnecting, and with null once connected. */
  onConnectionChange?: (problem: string | null) => void;
  /** True once the run is known to be finished: no more reconnects. */
  isDone: () => boolean;
  getKey?: () => Promise<string>;
  fetchImpl?: (input: Request) => Promise<Response>;
  baseUrl?: string;
  /** Waits between reconnects, in ms (grows up to the last value). */
  backoffMs?: readonly number[];
  sleep?: (ms: number) => Promise<void>;
  /** For tests: where to listen for `visibilitychange`. */
  documentRef?: Pick<Document, "addEventListener" | "removeEventListener" | "visibilityState">;
}

export const RECONNECTING_MESSAGE = "Mất kết nối với máy chủ, đang kết nối lại…";

const DEFAULT_BACKOFF_MS = [1000, 2000, 5000, 10000];

/**
 * Follow a run until `run_finished`: connect, and reconnect after drops (with backoff) or
 * when the tab becomes visible again. Returns a function that stops following.
 */
export function followRun(options: FollowOptions): () => void {
  const baseUrl = options.baseUrl ?? apiBaseUrl();
  const url = `${baseUrl}/agent/runs/${encodeURIComponent(options.runId)}/events`;
  const getKey = options.getKey ?? (() => getApi().session.getKey());
  const backoff = options.backoffMs ?? DEFAULT_BACKOFF_MS;
  const sleep = options.sleep ?? ((ms: number) => new Promise<void>((r) => setTimeout(r, ms)));
  const doc = options.documentRef ?? (typeof document === "undefined" ? null : document);

  let stopped = false;
  let controller: AbortController | null = null;
  let failures = 0;
  let wake: (() => void) | null = null;

  const onVisibility = () => {
    if (doc?.visibilityState !== "visible") return;
    if (wake) {
      wake(); // skip the remaining backoff
    } else if (controller && !options.isDone()) {
      controller.abort(); // a hidden tab may have a stale connection: start a fresh one
    }
  };
  doc?.addEventListener("visibilitychange", onVisibility);

  const loop = async () => {
    while (!stopped && !options.isDone()) {
      controller = new AbortController();
      try {
        await streamOnce({
          url,
          getKey,
          onEvent: (event) => {
            failures = 0;
            options.onConnectionChange?.(null);
            options.onEvent(event);
          },
          signal: controller.signal,
          fetchImpl: options.fetchImpl,
        });
      } catch (error) {
        // 404 or 401 will not get better by retrying.
        if (error instanceof ApiError && (error.status === 404 || error.status === 401)) {
          options.onConnectionChange?.(error.message);
          return;
        }
      }
      if (stopped || options.isDone()) return;
      options.onConnectionChange?.(RECONNECTING_MESSAGE);
      const wait = backoff[Math.min(failures, backoff.length - 1)];
      failures += 1;
      await Promise.race([sleep(wait), new Promise<void>((resolve) => (wake = resolve))]);
      wake = null;
    }
  };
  void loop();

  return () => {
    stopped = true;
    controller?.abort();
    wake?.();
    doc?.removeEventListener("visibilitychange", onVisibility);
  };
}
