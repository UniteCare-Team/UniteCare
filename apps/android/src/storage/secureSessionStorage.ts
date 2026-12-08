/**
 * Expo-Compatible Secure Session Storage
 *
 * Security invariants:
 * - Persists Android Bearer session tokens exclusively in hardware-backed Expo SecureStore
 *   (Android Keystore / EncryptedSharedPreferences), NEVER in plaintext AsyncStorage.
 * - Never persists raw OTP codes or passwords.
 * - Provides an in-memory adapter for Node.js automated test suites.
 */

const SESSION_TOKEN_KEY = 'unitecare.android.session.bearer_token';
const SESSION_META_KEY = 'unitecare.android.session.metadata';

export interface StoredSessionMetadata {
  userId: string;
  sessionId?: string;
  phone?: string | null;
  lastCapability?: 'volunteer' | 'independent' | 'donor';
  savedAt: string;
}

export interface SecureSessionStorage {
  getBearerToken(): Promise<string | null>;
  setBearerToken(token: string): Promise<void>;
  deleteBearerToken(): Promise<void>;
  getMetadata(): Promise<StoredSessionMetadata | null>;
  setMetadata(metadata: StoredSessionMetadata): Promise<void>;
  clearAll(): Promise<void>;
}

export interface NativeSecureStoreAdapter {
  getItemAsync(key: string): Promise<string | null>;
  setItemAsync(
    key: string,
    value: string,
    options?: { keychainAccessible?: number }
  ): Promise<void>;
  deleteItemAsync(key: string): Promise<void>;
  AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: number;
}

/**
 * Production storage backed by expo-secure-store.
 */
export class ExpoSecureSessionStorage implements SecureSessionStorage {
  constructor(private readonly secureStore?: NativeSecureStoreAdapter) {}

  private getSecureStore(): NativeSecureStoreAdapter {
    if (this.secureStore) {
      return this.secureStore;
    }
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    return require('expo-secure-store') as NativeSecureStoreAdapter;
  }

  async getBearerToken(): Promise<string | null> {
    try {
      const SecureStore = this.getSecureStore();
      const token = await SecureStore.getItemAsync(SESSION_TOKEN_KEY);
      return token && token.trim().length > 0 ? token : null;
    } catch {
      return null;
    }
  }

  async setBearerToken(token: string): Promise<void> {
    const SecureStore = this.getSecureStore();
    await SecureStore.setItemAsync(SESSION_TOKEN_KEY, token, {
      keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
    });
  }

  async deleteBearerToken(): Promise<void> {
    try {
      const SecureStore = this.getSecureStore();
      await SecureStore.deleteItemAsync(SESSION_TOKEN_KEY);
    } catch {
      // Deleting a missing or unreadable key should not block sign-out cleanup.
    }
  }

  async getMetadata(): Promise<StoredSessionMetadata | null> {
    let raw: string | null = null;
    try {
      const SecureStore = this.getSecureStore();
      raw = await SecureStore.getItemAsync(SESSION_META_KEY);
    } catch {
      return null;
    }
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw) as StoredSessionMetadata;
      if (parsed && typeof parsed.userId === 'string' && parsed.userId.length > 0) {
        return parsed;
      }
      return null;
    } catch {
      return null;
    }
  }

  async setMetadata(metadata: StoredSessionMetadata): Promise<void> {
    const SecureStore = this.getSecureStore();
    await SecureStore.setItemAsync(SESSION_META_KEY, JSON.stringify(metadata), {
      keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
    });
  }

  async clearAll(): Promise<void> {
    const SecureStore = this.getSecureStore();
    await Promise.all([
      SecureStore.deleteItemAsync(SESSION_TOKEN_KEY).catch(() => undefined),
      SecureStore.deleteItemAsync(SESSION_META_KEY).catch(() => undefined),
    ]);
  }
}

/**
 * Deterministic in-memory secure storage adapter for unit/integration tests.
 */
export class MemorySecureSessionStorage implements SecureSessionStorage {
  private token: string | null = null;
  private metadata: StoredSessionMetadata | null = null;

  async getBearerToken(): Promise<string | null> {
    return this.token;
  }

  async setBearerToken(token: string): Promise<void> {
    this.token = token;
  }

  async deleteBearerToken(): Promise<void> {
    this.token = null;
  }

  async getMetadata(): Promise<StoredSessionMetadata | null> {
    return this.metadata ? { ...this.metadata } : null;
  }

  async setMetadata(metadata: StoredSessionMetadata): Promise<void> {
    this.metadata = { ...metadata };
  }

  async clearAll(): Promise<void> {
    this.token = null;
    this.metadata = null;
  }
}
