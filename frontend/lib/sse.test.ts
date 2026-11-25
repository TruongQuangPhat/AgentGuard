import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";
import { followRun, isFinished, mergeEvents, SseParser, streamOnce } from "@/lib/sse";
import type { RunEvent } from "@/lib/types";

const RUN_ID = "0b8e9f0e-0000-4000-8000-0000000000aa";
const BASE = "https://api.test";

function thinking(idx: number, text = `bước ${idx}`): RunEvent {
  return {
    idx,
    run_id: RUN_ID,
    type: "thinking",
    label_vi: "Agent ghi chú",
    ts: "2026-11-24T10:00:00Z",
    data: { text },
  };
}

function finished(idx: number): RunEvent {
  return {
    idx,
    run_id: RUN_ID,
    type: "run_finished",
    label_vi: "Lượt chạy hoàn tất",
    ts: "2026-11-24T10:00:05Z",
    data: { status: "completed", final_message: null, balance_after: 4_750_000 },
  };
}

function frame(event: RunEvent): string {
  return `id: ${event.idx}\nevent: ${event.type}\ndata: ${JSON.stringify(event)}\n\n`;
}

/** A Response whose body delivers the given chunks, then ends (or errors). */
function streamResponse(chunks: string[], { fail = false } = {}): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      if (fail) controller.error(new Error("connection reset"));
      else controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

describe("SseParser", () => {
  it("parses events split anywhere across chunks", () => {
    const text = `: connected\n\n${frame(thinking(0))}: ping\n\n${frame(thinking(1))}`;
    const parser = new SseParser();
    const messages = [];
    for (let i = 0; i < text.length; i += 7) messages.push(...parser.feed(text.slice(i, i + 7)));

    expect(messages.map((m) => [m.id, m.event])).toEqual([
      ["0", "thinking"],
      ["1", "thinking"],
    ]);
    expect(JSON.parse(messages[1].data)).toEqual(thinking(1));
  });

  it("handles CRLF (also split between chunks), multi-line data and fields without a space", () => {
    const parser = new SseParser();
    const out = [
      ...parser.feed("id:7\r"),
      ...parser.feed("\nevent: x\r\ndata: a\r\ndata:b\r\n\r"),
      ...parser.feed("\n"),
    ];
    expect(out).toEqual([{ id: "7", event: "x", data: "a\nb" }]);
  });

  it("ignores comments and blocks without data", () => {
    const parser = new SseParser();
    expect(parser.feed(": ping\n\nevent: only\n\n")).toEqual([]);
    expect(parser.feed("data: x\n\n")).toEqual([{ id: null, event: "message", data: "x" }]);
  });
});

describe("mergeEvents", () => {
  it("keeps one copy per idx, sorted, and returns the same array when nothing is new", () => {
    const current = [thinking(0), thinking(1)];
    const merged = mergeEvents(current, [thinking(1, "lặp"), thinking(3), thinking(2)]);
    expect(merged.map((e) => e.idx)).toEqual([0, 1, 2, 3]);
    expect(merged[1]).toBe(current[1]);
    expect(mergeEvents(merged, [thinking(0), thinking(2)])).toBe(merged);
  });

  it("knows when a run has finished", () => {
    expect(isFinished([thinking(0)])).toBe(false);
    expect(isFinished([thinking(0), finished(1)])).toBe(true);
  });
});

describe("streamOnce", () => {
  it("sends the key as a Bearer header, never in the URL, and delivers events", async () => {
    const seen: Request[] = [];
    const events: RunEvent[] = [];
    await streamOnce({
      url: `${BASE}/agent/runs/${RUN_ID}/events`,
      getKey: async () => "secret-key",
      onEvent: (event) => events.push(event),
      signal: new AbortController().signal,
      fetchImpl: async (request) => {
        seen.push(request);
        return streamResponse([": connected\n\n", frame(thinking(0)), frame(finished(1))]);
      },
    });

    expect(seen[0].headers.get("Authorization")).toBe("Bearer secret-key");
    expect(seen[0].headers.get("Accept")).toBe("text/event-stream");
    expect(seen[0].url).toBe(`${BASE}/agent/runs/${RUN_ID}/events`);
    expect(seen[0].url).not.toContain("secret-key");
    expect(events.map((e) => e.type)).toEqual(["thinking", "run_finished"]);
  });

  it("turns an error response into an ApiError with the server's message", async () => {
    const promise = streamOnce({
      url: `${BASE}/x`,
      getKey: async () => "k",
      onEvent: () => undefined,
      signal: new AbortController().signal,
      fetchImpl: async () =>
        new Response(
          JSON.stringify({ error: { code: "NOT_FOUND", message: "Không tìm thấy.", details: null } }),
          { status: 404 },
        ),
    });
    await expect(promise).rejects.toMatchObject({ status: 404, code: "NOT_FOUND" });
  });
});

describe("followRun", () => {
  it("reconnects after a drop, and the replay does not duplicate events", async () => {
    const responses = [
      () => streamResponse([frame(thinking(0)), frame(thinking(1))], { fail: true }),
      () => streamResponse([frame(thinking(0)), frame(thinking(1)), frame(thinking(2)), frame(finished(3))]),
    ];
    let events: RunEvent[] = [];
    const problems: (string | null)[] = [];
    let calls = 0;

    await new Promise<void>((resolve) => {
      followRun({
        runId: RUN_ID,
        baseUrl: BASE,
        getKey: async () => "k",
        isDone: () => isFinished(events),
        onEvent: (event) => {
          events = mergeEvents(events, [event]);
          if (event.type === "run_finished") resolve();
        },
        onConnectionChange: (problem) => problems.push(problem),
        fetchImpl: async () => responses[calls++](),
        sleep: async () => undefined,
        documentRef: { addEventListener: () => undefined, removeEventListener: () => undefined, visibilityState: "visible" },
      });
    });

    expect(calls).toBe(2);
    expect(events.map((e) => e.idx)).toEqual([0, 1, 2, 3]);
    expect(problems).toContain("Mất kết nối với máy chủ, đang kết nối lại…");
    expect(problems.at(-1)).toBeNull();
  });

  it("stops on 404 and reports the message", async () => {
    let calls = 0;
    const problem = await new Promise<string | null>((resolve) => {
      followRun({
        runId: RUN_ID,
        baseUrl: BASE,
        getKey: async () => "k",
        isDone: () => false,
        onEvent: () => undefined,
        onConnectionChange: resolve,
        fetchImpl: async () => {
          calls += 1;
          return new Response(
            JSON.stringify({ error: { code: "NOT_FOUND", message: "Không tìm thấy.", details: null } }),
            { status: 404 },
          );
        },
        sleep: async () => undefined,
        documentRef: { addEventListener: () => undefined, removeEventListener: () => undefined, visibilityState: "visible" },
      });
    });
    expect(problem).toBe("Không tìm thấy.");
    expect(calls).toBe(1);
  });

  it("reconnects right away when the tab becomes visible again", async () => {
    const listeners: Array<() => void> = [];
    const doc = {
      visibilityState: "visible" as DocumentVisibilityState,
      addEventListener: (_: string, listener: () => void) => listeners.push(listener),
      removeEventListener: () => undefined,
    };
    let calls = 0;
    let events: RunEvent[] = [];
    const neverEndingSleep = () => new Promise<void>(() => undefined);

    const done = new Promise<void>((resolve) => {
      followRun({
        runId: RUN_ID,
        baseUrl: BASE,
        getKey: async () => "k",
        isDone: () => isFinished(events),
        onEvent: (event) => {
          events = mergeEvents(events, [event]);
          if (event.type === "run_finished") resolve();
        },
        fetchImpl: async () => {
          calls += 1;
          if (calls === 1) throw new TypeError("Failed to fetch");
          return streamResponse([frame(finished(0))]);
        },
        sleep: neverEndingSleep,
        documentRef: doc as unknown as Pick<Document, "addEventListener" | "removeEventListener" | "visibilityState">,
      });
    });

    // The backoff never ends on its own: only the visibility change can wake the loop.
    await new Promise((r) => setTimeout(r, 10));
    expect(calls).toBe(1);
    listeners.forEach((listener) => listener());
    await done;
    expect(calls).toBe(2);
  });

  it("can be stopped", async () => {
    let aborted = false;
    const stop = followRun({
      runId: RUN_ID,
      baseUrl: BASE,
      getKey: async () => "k",
      isDone: () => false,
      onEvent: () => undefined,
      fetchImpl: (request) =>
        new Promise((_, reject) => {
          request.signal.addEventListener("abort", () => {
            aborted = true;
            reject(new DOMException("aborted", "AbortError"));
          });
        }),
      sleep: async () => undefined,
      documentRef: { addEventListener: () => undefined, removeEventListener: () => undefined, visibilityState: "visible" },
    });
    await new Promise((r) => setTimeout(r, 5));
    stop();
    await new Promise((r) => setTimeout(r, 5));
    expect(aborted).toBe(true);
  });
});

it("ApiError is exported for callers", () => {
  expect(new ApiError(0, "NETWORK", "x")).toBeInstanceOf(Error);
});
