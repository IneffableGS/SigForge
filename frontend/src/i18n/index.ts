// UI internationalisation (display layer only).
//
// - Two UI languages: Simplified Chinese (`zh-CN`, project default) and English (`en`).
// - The active language lives in a tiny external store, so switching re-renders every
//   component that calls `useI18n()` without a reload and without remounting state.
// - The choice is persisted in localStorage; the first visit follows the browser
//   language (zh* -> zh-CN, en* -> en, anything else -> zh-CN).
// - Only presentation changes. API payloads, enum values, machine-readable codes and
//   numeric precision are never translated or re-formatted here: numbers keep the
//   fixed `en-US` formatting in `utils/math.ts` in both languages.
import { useMemo, useSyncExternalStore } from 'react';
import type { LeafPaths } from './define';
import { catalogs, type Catalog } from './messages';

export const LOCALES = ['zh-CN', 'en'] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = 'zh-CN';
export const LOCALE_STORAGE_KEY = 'sigforge.ui.locale';

/** Each language is named in itself, so the switcher stays readable in either UI language. */
export const LOCALE_LABELS: Record<Locale, string> = {
  'zh-CN': '简体中文',
  en: 'English',
};

/** BCP 47 tag handed to Intl for date/time formatting. */
const INTL_TAG: Record<Locale, string> = {
  'zh-CN': 'zh-CN',
  en: 'en-US',
};

export type MessageKey = LeafPaths<Catalog>;
export type TParams = Record<string, string | number | null | undefined>;
export type TFunction = (key: MessageKey, params?: TParams) => string;

export function isLocale(value: unknown): value is Locale {
  return typeof value === 'string' && (LOCALES as readonly string[]).includes(value);
}

/** Pick the starting language: a stored choice wins, then the browser languages, then zh-CN. */
export function resolveInitialLocale(stored: unknown, browserLanguages: readonly string[] = []): Locale {
  if (isLocale(stored)) return stored;
  for (const raw of browserLanguages) {
    const lang = String(raw || '').toLowerCase();
    if (lang.startsWith('zh')) return 'zh-CN';
    if (lang.startsWith('en')) return 'en';
  }
  return DEFAULT_LOCALE;
}

function readStoredLocale(): unknown {
  try {
    return typeof localStorage !== 'undefined' ? localStorage.getItem(LOCALE_STORAGE_KEY) : null;
  } catch {
    return null;
  }
}

function writeStoredLocale(locale: Locale): void {
  try {
    if (typeof localStorage !== 'undefined') localStorage.setItem(LOCALE_STORAGE_KEY, locale);
  } catch {
    // Private mode / blocked storage: the choice simply is not remembered.
  }
}

function browserLanguages(): string[] {
  if (typeof navigator === 'undefined') return [];
  const list = Array.isArray(navigator.languages) ? [...navigator.languages] : [];
  if (navigator.language) list.push(navigator.language);
  return list;
}

function lookup(catalog: Catalog, key: string): string | undefined {
  let node: unknown = catalog;
  for (const part of key.split('.')) {
    if (node === null || typeof node !== 'object') return undefined;
    node = (node as Record<string, unknown>)[part];
  }
  return typeof node === 'string' ? node : undefined;
}

/** Replace `{name}` placeholders; unknown or nullish params render as `--`. */
export function interpolate(template: string, params?: TParams): string {
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) => {
    if (!(name in params)) return match;
    const v = params[name];
    return v === null || v === undefined ? '--' : String(v);
  });
}

/** Translate in an explicit locale. Missing keys fall back to zh-CN, then to the key itself. */
export function translateIn(locale: Locale, key: MessageKey | string, params?: TParams): string {
  const text = lookup(catalogs[locale], key) ?? lookup(catalogs[DEFAULT_LOCALE], key);
  if (text === undefined) {
    if (import.meta.env?.DEV) console.warn(`[i18n] missing key: ${key}`);
    return key;
  }
  return interpolate(text, params);
}

// ---------------------------------------------------------------------------
// Active-locale store
// ---------------------------------------------------------------------------

let currentLocale: Locale = resolveInitialLocale(readStoredLocale(), browserLanguages());
const listeners = new Set<() => void>();

function syncDocument(locale: Locale): void {
  if (typeof document === 'undefined') return;
  document.documentElement.lang = locale;
  document.title = translateIn(locale, 'common.documentTitle');
}
syncDocument(currentLocale);

export function getLocale(): Locale {
  return currentLocale;
}

export function setLocale(locale: Locale): void {
  if (!isLocale(locale) || locale === currentLocale) return;
  currentLocale = locale;
  writeStoredLocale(locale);
  syncDocument(locale);
  listeners.forEach(fn => fn());
}

function subscribe(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/**
 * Translate in the active locale. For non-React helpers only: a component must use
 * `useI18n().t` so that it re-renders when the language changes.
 */
export function translate(key: MessageKey, params?: TParams): string {
  return translateIn(currentLocale, key, params);
}

// ---------------------------------------------------------------------------
// Locale-aware date/time formatting (numbers stay locale-independent)
// ---------------------------------------------------------------------------

const NO_DATA = '--';

type DateInput = string | number | Date | null | undefined;

function toDate(value: DateInput): Date | null {
  if (value === null || value === undefined || value === '') return null;
  const d = value instanceof Date ? value : new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** 24-hour clock in both languages (trading convention, constant width). */
export function formatTime(value: DateInput, locale: Locale = currentLocale, withSeconds = true): string {
  const d = toDate(value);
  if (!d) return NO_DATA;
  return d.toLocaleTimeString(INTL_TAG[locale], {
    hour: '2-digit',
    minute: '2-digit',
    ...(withSeconds ? { second: '2-digit' } : {}),
    hour12: false,
  });
}

export function formatDate(value: DateInput, locale: Locale = currentLocale): string {
  const d = toDate(value);
  if (!d) return NO_DATA;
  return d.toLocaleDateString(INTL_TAG[locale], { year: 'numeric', month: '2-digit', day: '2-digit' });
}

export function formatDateTime(value: DateInput, locale: Locale = currentLocale, withSeconds = true): string {
  const d = toDate(value);
  if (!d) return NO_DATA;
  return d.toLocaleString(INTL_TAG[locale], {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    ...(withSeconds ? { second: '2-digit' } : {}),
    hour12: false,
  });
}

/** Elapsed seconds as a short relative age ("30s ago" / "30 秒前"). */
export function formatAgeSeconds(seconds: number | null | undefined, locale: Locale = currentLocale): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return NO_DATA;
  const sec = Math.max(0, Math.round(seconds));
  if (sec < 60) return translateIn(locale, 'common.age.seconds', { n: sec });
  if (sec < 3600) return translateIn(locale, 'common.age.minutes', { n: Math.round(sec / 60) });
  if (sec < 86400) return translateIn(locale, 'common.age.hours', { n: Math.round(sec / 3600) });
  return translateIn(locale, 'common.age.days', { n: Math.round(sec / 86400) });
}

// ---------------------------------------------------------------------------
// React hook
// ---------------------------------------------------------------------------

export interface I18n {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: TFunction;
  formatTime: (value: DateInput, withSeconds?: boolean) => string;
  formatDate: (value: DateInput) => string;
  formatDateTime: (value: DateInput, withSeconds?: boolean) => string;
  formatAgeSeconds: (seconds: number | null | undefined) => string;
}

export function useI18n(): I18n {
  const locale = useSyncExternalStore(subscribe, getLocale, getLocale);
  return useMemo<I18n>(
    () => ({
      locale,
      setLocale,
      t: (key, params) => translateIn(locale, key, params),
      formatTime: (value, withSeconds) => formatTime(value, locale, withSeconds),
      formatDate: value => formatDate(value, locale),
      formatDateTime: (value, withSeconds) => formatDateTime(value, locale, withSeconds),
      formatAgeSeconds: seconds => formatAgeSeconds(seconds, locale),
    }),
    [locale],
  );
}
