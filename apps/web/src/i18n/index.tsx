import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import zhCN from "./locales/zh-CN.json";
import enUS from "./locales/en-US.json";

type Locale = "zh-CN" | "en-US";
type Dictionary = typeof zhCN;

const dictionaries: Record<Locale, Dictionary> = {
  "zh-CN": zhCN,
  "en-US": enUS,
};

type I18nContextValue = {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: string) => string;
};

const I18nContext = createContext<I18nContextValue | null>(null);
const LOCALE_STORAGE_KEY = "taskos.ui_locale";

function getStorage(): Storage | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    return window.localStorage ?? null;
  } catch {
    return null;
  }
}

function getStoredLocale(): Locale {
  const storage = getStorage();
  if (!storage) {
    return "zh-CN";
  }
  const value = storage.getItem(LOCALE_STORAGE_KEY);
  return value === "en-US" ? "en-US" : "zh-CN";
}

function persistLocale(locale: Locale) {
  const storage = getStorage();
  if (!storage) return;
  storage.setItem(LOCALE_STORAGE_KEY, locale);
}

function getValue(dict: Record<string, unknown>, key: string): string {
  const value = key.split(".").reduce<unknown>((current, segment) => {
    if (current && typeof current === "object") {
      return (current as Record<string, unknown>)[segment];
    }
    return undefined;
  }, dict);
  return typeof value === "string" ? value : key;
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(() => getStoredLocale());
  const hydratedFromSettings = useRef(false);
  const settingsQuery = useQuery({
    queryKey: ["settings", "language.ui_language"],
    queryFn: async () => {
      const settings = await api.getSettings();
      const value = settings.find((item) => item.key === "language.ui_language")?.value_json;
      return value === "en-US" ? "en-US" : "zh-CN";
    },
    retry: false,
    staleTime: 30_000,
  });

  useEffect(() => {
    if (hydratedFromSettings.current || !settingsQuery.data) {
      return;
    }
    hydratedFromSettings.current = true;
    setLocaleState(settingsQuery.data);
    persistLocale(settingsQuery.data);
  }, [settingsQuery.data]);

  function setLocale(locale: Locale) {
    setLocaleState(locale);
    persistLocale(locale);
  }

  const value = useMemo(
    () => ({
      locale,
      setLocale,
      t: (key: string) => getValue(dictionaries[locale] as Record<string, unknown>, key),
    }),
    [locale],
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  const context = useContext(I18nContext);
  if (!context) {
    throw new Error("useI18n must be used within I18nProvider");
  }
  return context;
}
