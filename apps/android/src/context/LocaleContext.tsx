/**
 * Locale Context backed by AsyncStorage persistence (EN / HI / BN).
 */

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  getLocale,
  setLocale as setGlobalLocale,
  subscribeLocale,
  t as translate,
  type SupportedLocale,
  type TranslationKey,
} from '../localization/i18n';
import { ExpoAsyncKeyValueStorage, type KeyValueStorage } from '../storage/keyValueStorage';

const LOCALE_STORAGE_KEY = 'unitecare.android.locale.v1';

interface LocaleContextValue {
  locale: SupportedLocale;
  setLocale: (locale: SupportedLocale) => Promise<void>;
  t: (key: TranslationKey, params?: Record<string, string | number>) => string;
}

const LocaleContext = createContext<LocaleContextValue | null>(null);

export interface LocaleProviderProps {
  storage?: KeyValueStorage;
  children: React.ReactNode;
}

export function LocaleProvider({ storage, children }: LocaleProviderProps) {
  const [kv] = useState<KeyValueStorage>(() => storage ?? new ExpoAsyncKeyValueStorage());
  const [locale, setLocaleState] = useState<SupportedLocale>(() => getLocale());

  useEffect(() => {
    const unsub = subscribeLocale((next) => setLocaleState(next));
    void kv
      .getItem(LOCALE_STORAGE_KEY)
      .then((saved) => {
        if (saved === 'en' || saved === 'hi' || saved === 'bn') {
          setGlobalLocale(saved);
        }
      })
      .catch(() => undefined);
    return unsub;
  }, [kv]);

  const setLocale = useCallback(
    async (next: SupportedLocale) => {
      setGlobalLocale(next);
      setLocaleState(next);
      try {
        await kv.setItem(LOCALE_STORAGE_KEY, next);
      } catch {
        // Non-fatal persistence failure
      }
    },
    [kv]
  );

  const t = useCallback(
    (key: TranslationKey, params?: Record<string, string | number>) => {
      // Reference locale so consumers re-render on locale updates
      void locale;
      return translate(key, params);
    },
    [locale]
  );

  return (
    <LocaleContext.Provider value={{ locale, setLocale, t }}>
      {children}
    </LocaleContext.Provider>
  );
}

export function useLocale(): LocaleContextValue {
  const ctx = useContext(LocaleContext);
  if (!ctx) {
    return {
      locale: getLocale(),
      setLocale: async (next) => {
        setGlobalLocale(next);
      },
      t: translate,
    };
  }
  return ctx;
}
