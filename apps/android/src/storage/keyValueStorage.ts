/**
 * Non-secret local persistence abstraction for offline field-report drafts,
 * sync ledgers, and user UI preferences (locale, active capability).
 *
 * Never stores authentication Bearer tokens, OTP codes, or passwords.
 */

export interface KeyValueStorage {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
}

export class ExpoAsyncKeyValueStorage implements KeyValueStorage {
  constructor(private readonly asyncStorage?: KeyValueStorage) {}

  private getAsyncStorage(): KeyValueStorage {
    if (this.asyncStorage) {
      return this.asyncStorage;
    }
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mod = require('@react-native-async-storage/async-storage');
    return (mod.default ?? mod) as KeyValueStorage;
  }

  async getItem(key: string): Promise<string | null> {
    try {
      return await this.getAsyncStorage().getItem(key);
    } catch {
      return null;
    }
  }

  async setItem(key: string, value: string): Promise<void> {
    await this.getAsyncStorage().setItem(key, value);
  }

  async removeItem(key: string): Promise<void> {
    try {
      await this.getAsyncStorage().removeItem(key);
    } catch {
      // Removing a missing or unreadable key should not crash cleanup paths.
    }
  }
}

export class MemoryKeyValueStorage implements KeyValueStorage {
  private readonly store = new Map<string, string>();

  async getItem(key: string): Promise<string | null> {
    return this.store.has(key) ? (this.store.get(key) ?? null) : null;
  }

  async setItem(key: string, value: string): Promise<void> {
    this.store.set(key, value);
  }

  async removeItem(key: string): Promise<void> {
    this.store.delete(key);
  }

  keys(): string[] {
    return Array.from(this.store.keys());
  }
}
