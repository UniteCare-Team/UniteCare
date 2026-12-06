import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ExpoSecureSessionStorage,
  MemorySecureSessionStorage,
  type NativeSecureStoreAdapter,
  type StoredSessionMetadata,
} from '../storage/secureSessionStorage';
import {
  ExpoAsyncKeyValueStorage,
  MemoryKeyValueStorage,
  type KeyValueStorage,
} from '../storage/keyValueStorage';

function createMockNativeSecureStore(
  overrides?: Partial<NativeSecureStoreAdapter>
): NativeSecureStoreAdapter & {
  entries: Map<string, string>;
  lastOptions: Array<{ key: string; options?: { keychainAccessible?: number } }>;
} {
  const entries = new Map<string, string>();
  const lastOptions: Array<{ key: string; options?: { keychainAccessible?: number } }> = [];

  return {
    entries,
    lastOptions,
    AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: 2,
    async getItemAsync(key: string) {
      return entries.has(key) ? (entries.get(key) ?? null) : null;
    },
    async setItemAsync(key: string, value: string, options?: { keychainAccessible?: number }) {
      entries.set(key, value);
      lastOptions.push({ key, options });
    },
    async deleteItemAsync(key: string) {
      entries.delete(key);
    },
    ...overrides,
  };
}

test('ExpoSecureSessionStorage: reads, writes, deletes, and clears encrypted session values', async () => {
  const nativeMock = createMockNativeSecureStore();
  const storage = new ExpoSecureSessionStorage(nativeMock);

  assert.equal(await storage.getBearerToken(), null);
  assert.equal(await storage.getMetadata(), null);

  await storage.setBearerToken('tok_live_abc123');
  assert.equal(await storage.getBearerToken(), 'tok_live_abc123');
  assert.equal(
    nativeMock.lastOptions[0]?.options?.keychainAccessible,
    nativeMock.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY
  );

  const meta: StoredSessionMetadata = {
    userId: 'user-42',
    sessionId: 'sess-99',
    phone: '+919876543210',
    lastCapability: 'volunteer',
    savedAt: '2026-12-06T15:00:00.000Z',
  };
  await storage.setMetadata(meta);
  assert.deepEqual(await storage.getMetadata(), meta);

  await storage.deleteBearerToken();
  assert.equal(await storage.getBearerToken(), null);
  assert.deepEqual(await storage.getMetadata(), meta);

  await storage.clearAll();
  assert.equal(await storage.getBearerToken(), null);
  assert.equal(await storage.getMetadata(), null);
});

test('ExpoSecureSessionStorage: safely handles malformed metadata and native storage errors', async () => {
  const nativeMock = createMockNativeSecureStore();
  const storage = new ExpoSecureSessionStorage(nativeMock);

  // Malformed JSON and invalid schema return null safely
  nativeMock.entries.set('unitecare.android.session.metadata', '{not-valid-json');
  assert.equal(await storage.getMetadata(), null);

  nativeMock.entries.set('unitecare.android.session.metadata', JSON.stringify({ userId: '' }));
  assert.equal(await storage.getMetadata(), null);

  // Native read/delete failures fail closed without throwing on cleanup/boot
  const failingStore = createMockNativeSecureStore({
    async getItemAsync() {
      throw new Error('Keystore locked');
    },
    async deleteItemAsync() {
      throw new Error('Delete failed');
    },
    async setItemAsync() {
      throw new Error('Write failed');
    },
  });
  const failingStorage = new ExpoSecureSessionStorage(failingStore);

  assert.equal(await failingStorage.getBearerToken(), null);
  assert.equal(await failingStorage.getMetadata(), null);
  await assert.doesNotReject(() => failingStorage.deleteBearerToken());
  await assert.doesNotReject(() => failingStorage.clearAll());
  await assert.rejects(() => failingStorage.setBearerToken('tok_fail'), /Write failed/);
});

test('MemorySecureSessionStorage: stores isolated copies and clears cleanly', async () => {
  const storage = new MemorySecureSessionStorage();
  assert.equal(await storage.getBearerToken(), null);
  assert.equal(await storage.getMetadata(), null);

  const meta: StoredSessionMetadata = {
    userId: 'user-1',
    savedAt: '2026-12-06T15:00:00.000Z',
  };
  await storage.setBearerToken('tok_mem');
  await storage.setMetadata(meta);
  meta.userId = 'mutated';

  assert.equal(await storage.getBearerToken(), 'tok_mem');
  assert.equal((await storage.getMetadata())?.userId, 'user-1');

  await storage.clearAll();
  assert.equal(await storage.getBearerToken(), null);
  assert.equal(await storage.getMetadata(), null);
});

test('ExpoAsyncKeyValueStorage and MemoryKeyValueStorage: persist, remove, and handle errors safely', async () => {
  const backing = new Map<string, string>();
  const mockAsync: KeyValueStorage = {
    async getItem(key) {
      return backing.has(key) ? (backing.get(key) ?? null) : null;
    },
    async setItem(key, value) {
      backing.set(key, value);
    },
    async removeItem(key) {
      backing.delete(key);
    },
  };

  const kv = new ExpoAsyncKeyValueStorage(mockAsync);
  assert.equal(await kv.getItem('unitecare.android.locale.v1'), null);

  await kv.setItem('unitecare.android.locale.v1', 'hi');
  assert.equal(await kv.getItem('unitecare.android.locale.v1'), 'hi');

  await kv.removeItem('unitecare.android.locale.v1');
  assert.equal(await kv.getItem('unitecare.android.locale.v1'), null);

  // Failing native AsyncStorage: reads return null, writes surface errors
  const failingKv = new ExpoAsyncKeyValueStorage({
    async getItem() {
      throw new Error('Disk read error');
    },
    async setItem() {
      throw new Error('Disk full');
    },
    async removeItem() {
      throw new Error('Remove error');
    },
  });
  assert.equal(await failingKv.getItem('any'), null);
  await assert.doesNotReject(() => failingKv.removeItem('any'));
  await assert.rejects(() => failingKv.setItem('any', 'val'), /Disk full/);

  // MemoryKeyValueStorage
  const mem = new MemoryKeyValueStorage();
  assert.equal(await mem.getItem('k1'), null);
  await mem.setItem('k1', 'v1');
  assert.equal(await mem.getItem('k1'), 'v1');
  assert.deepEqual(mem.keys(), ['k1']);
  await mem.removeItem('k1');
  assert.equal(await mem.getItem('k1'), null);
  assert.deepEqual(mem.keys(), []);
});
