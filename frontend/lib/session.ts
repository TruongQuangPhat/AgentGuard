/**
 * Anonymous session key handling (SPEC §6, D002).
 *
 * The key lives in localStorage and is sent as `Authorization: Bearer`. It is never put in a
 * URL or logged. Storage can be unavailable (private mode, blocked site data), so every access
 * is guarded and falls back to memory for the lifetime of the page.
 */

export const SESSION_STORAGE_KEY = "agentguard.session_key";

export interface KeyValueStore {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** The browser's localStorage, or null when it cannot be used. */
export function browserStorage(): KeyValueStore | null {
  try {
    if (typeof window === "undefined") return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

export type CreateSession = () => Promise<string>;

export class SessionManager {
  private memoryKey: string | null = null;
  private pending: Promise<string> | null = null;

  constructor(
    private readonly createSession: CreateSession,
    private readonly storage: KeyValueStore | null,
  ) {}

  /** The stored key, if any. */
  current(): string | null {
    if (this.storage) {
      try {
        const stored = this.storage.getItem(SESSION_STORAGE_KEY);
        if (stored) return stored;
      } catch {
        // Fall through to the in-memory copy.
      }
    }
    return this.memoryKey;
  }

  /** The current key, creating a session first if there is none. */
  async getKey(): Promise<string> {
    return this.current() ?? this.createOnce();
  }

  /**
   * Replace a key the server rejected (401). If another caller already replaced it, the
   * newer key is returned instead of creating a second session.
   */
  async renew(rejectedKey: string): Promise<string> {
    const current = this.current();
    if (current && current !== rejectedKey) return current;
    this.clear();
    return this.createOnce();
  }

  clear(): void {
    this.memoryKey = null;
    if (!this.storage) return;
    try {
      this.storage.removeItem(SESSION_STORAGE_KEY);
    } catch {
      // Nothing else to clear.
    }
  }

  /** Concurrent callers share a single POST /session. */
  private createOnce(): Promise<string> {
    if (!this.pending) {
      this.pending = this.createSession()
        .then((key) => {
          this.store(key);
          return key;
        })
        .finally(() => {
          this.pending = null;
        });
    }
    return this.pending;
  }

  private store(key: string): void {
    this.memoryKey = key;
    if (!this.storage) return;
    try {
      this.storage.setItem(SESSION_STORAGE_KEY, key);
    } catch {
      // Keep the in-memory copy only.
    }
  }
}
