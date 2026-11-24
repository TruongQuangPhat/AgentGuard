import { describe, expect, it, vi } from "vitest";

import { type KeyValueStore, SESSION_STORAGE_KEY, SessionManager } from "@/lib/session";

class MemoryStore implements KeyValueStore {
  values = new Map<string, string>();
  getItem(key: string) {
    return this.values.get(key) ?? null;
  }
  setItem(key: string, value: string) {
    this.values.set(key, value);
  }
  removeItem(key: string) {
    this.values.delete(key);
  }
}

class BrokenStore implements KeyValueStore {
  getItem(): string | null {
    throw new Error("SecurityError");
  }
  setItem(): void {
    throw new Error("QuotaExceededError");
  }
  removeItem(): void {
    throw new Error("SecurityError");
  }
}

function counterCreator() {
  let n = 0;
  return vi.fn(async () => `key-${++n}`);
}

describe("SessionManager", () => {
  it("creates a session once and stores the key", async () => {
    const store = new MemoryStore();
    const create = counterCreator();
    const session = new SessionManager(create, store);

    expect(await session.getKey()).toBe("key-1");
    expect(await session.getKey()).toBe("key-1");
    expect(create).toHaveBeenCalledTimes(1);
    expect(store.getItem(SESSION_STORAGE_KEY)).toBe("key-1");
  });

  it("reuses a key that is already stored (page reload)", async () => {
    const store = new MemoryStore();
    store.setItem(SESSION_STORAGE_KEY, "existing");
    const create = counterCreator();

    expect(await new SessionManager(create, store).getKey()).toBe("existing");
    expect(create).not.toHaveBeenCalled();
  });

  it("shares one creation between concurrent callers", async () => {
    const create = counterCreator();
    const session = new SessionManager(create, new MemoryStore());

    const keys = await Promise.all([session.getKey(), session.getKey(), session.getKey()]);
    expect(keys).toEqual(["key-1", "key-1", "key-1"]);
    expect(create).toHaveBeenCalledTimes(1);
  });

  it("renews a rejected key exactly once for concurrent 401s", async () => {
    const store = new MemoryStore();
    store.setItem(SESSION_STORAGE_KEY, "stale");
    const create = counterCreator();
    const session = new SessionManager(create, store);

    const renewed = await Promise.all([session.renew("stale"), session.renew("stale")]);
    expect(renewed).toEqual(["key-1", "key-1"]);
    expect(await session.renew("stale")).toBe("key-1"); // already replaced: no new session
    expect(create).toHaveBeenCalledTimes(1);
    expect(store.getItem(SESSION_STORAGE_KEY)).toBe("key-1");
  });

  it("works in memory when storage is unavailable", async () => {
    const create = counterCreator();
    const withoutStorage = new SessionManager(create, null);
    expect(await withoutStorage.getKey()).toBe("key-1");
    expect(await withoutStorage.getKey()).toBe("key-1");

    const withBrokenStorage = new SessionManager(create, new BrokenStore());
    expect(await withBrokenStorage.getKey()).toBe("key-2");
    expect(await withBrokenStorage.getKey()).toBe("key-2");
    expect(() => withBrokenStorage.clear()).not.toThrow();
  });

  it("does not keep a failed creation", async () => {
    const create = vi
      .fn<() => Promise<string>>()
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce("key-ok");
    const session = new SessionManager(create, new MemoryStore());

    await expect(session.getKey()).rejects.toThrow("offline");
    expect(await session.getKey()).toBe("key-ok");
  });
});
