import { afterEach, describe, expect, it } from 'vitest';
import {
  DEFAULT_LOCALE,
  formatAgeSeconds,
  formatDate,
  formatDateTime,
  formatTime,
  getLocale,
  interpolate,
  LOCALES,
  resolveInitialLocale,
  setLocale,
  translate,
  translateIn,
} from '..';
import { catalogs } from '../messages';

type Tree = { [k: string]: string | Tree };

function leaves(node: Tree, prefix = ''): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(node)) {
    const path = prefix ? `${prefix}.${k}` : k;
    if (typeof v === 'string') out[path] = v;
    else Object.assign(out, leaves(v, path));
  }
  return out;
}

const placeholders = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map(m => m[1]).sort();

const zh = leaves(catalogs['zh-CN'] as unknown as Tree);
const en = leaves(catalogs.en as unknown as Tree);

afterEach(() => setLocale(DEFAULT_LOCALE));

describe('translation catalogs', () => {
  it('have exactly the same keys in both languages', () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(zh).sort());
  });

  it('have no empty strings', () => {
    for (const [lang, table] of [['zh-CN', zh], ['en', en]] as const) {
      for (const [key, text] of Object.entries(table)) {
        expect(text.trim(), `${lang}:${key}`).not.toBe('');
      }
    }
  });

  it('use the same placeholders in both languages', () => {
    for (const key of Object.keys(zh)) {
      expect(placeholders(en[key]), key).toEqual(placeholders(zh[key]));
    }
  });

  it('keep English copy free of Chinese characters', () => {
    for (const [key, text] of Object.entries(en)) {
      // Each language names itself in the switcher; that label lives outside the catalogs.
      expect(/[一-鿿]/.test(text), key).toBe(false);
    }
  });
});

describe('locale resolution', () => {
  it('prefers a stored choice, then the browser language, then zh-CN', () => {
    expect(resolveInitialLocale('en', ['zh-CN'])).toBe('en');
    expect(resolveInitialLocale('zh-CN', ['en-US'])).toBe('zh-CN');
    expect(resolveInitialLocale(null, ['en-GB', 'zh-CN'])).toBe('en');
    expect(resolveInitialLocale(null, ['zh-TW'])).toBe('zh-CN');
    expect(resolveInitialLocale(null, ['ja-JP', 'en-US'])).toBe('en');
    expect(resolveInitialLocale(null, ['fr-FR'])).toBe('zh-CN');
    expect(resolveInitialLocale('xx', [])).toBe('zh-CN');
    expect(LOCALES).toEqual(['zh-CN', 'en']);
  });

  it('switches the active language for non-React helpers', () => {
    setLocale('en');
    expect(getLocale()).toBe('en');
    expect(translate('common.actions.close')).toBe('Close');
    setLocale('zh-CN');
    expect(translate('common.actions.close')).toBe('关闭');
  });
});

describe('translate', () => {
  it('interpolates named params and renders nullish params as --', () => {
    expect(interpolate('{a} / {b}', { a: 1, b: null })).toBe('1 / --');
    expect(interpolate('{a} {missing}', { a: 'x' })).toBe('x {missing}');
    expect(translateIn('en', 'app.positions.openCount', { n: 2 })).toBe('2 / 3 Open');
    expect(translateIn('zh-CN', 'app.positions.openCount', { n: 2 })).toBe('2 / 3 持仓中');
  });

  it('falls back to the key for an unknown key instead of throwing', () => {
    expect(translateIn('en', 'no.such.key')).toBe('no.such.key');
  });
});

describe('formatting', () => {
  const ts = Date.UTC(2026, 10, 7, 13, 5, 9);

  it('uses a 24-hour clock in both languages and "--" for missing values', () => {
    for (const locale of LOCALES) {
      expect(formatTime(ts, locale)).toMatch(/^\d{2}:\d{2}:\d{2}$/);
      expect(formatTime(ts, locale, false)).toMatch(/^\d{2}:\d{2}$/);
      expect(formatTime(null, locale)).toBe('--');
      expect(formatTime('not a date', locale)).toBe('--');
      expect(formatDateTime(undefined, locale)).toBe('--');
    }
  });

  it('orders date parts per language', () => {
    const d = new Date(2026, 10, 7, 12, 0, 0);
    expect(formatDate(d, 'zh-CN')).toBe('2026/11/07');
    expect(formatDate(d, 'en')).toBe('11/07/2026');
  });

  it('renders relative ages per language', () => {
    expect(formatAgeSeconds(30, 'en')).toBe('30s ago');
    expect(formatAgeSeconds(30, 'zh-CN')).toBe('30 秒前');
    expect(formatAgeSeconds(7200, 'en')).toBe('2h ago');
    expect(formatAgeSeconds(null, 'en')).toBe('--');
  });
});

// Guard against new hard-coded Chinese UI text: every component, hook and util must
// take its copy from the catalogs. Comments are ignored.
const sources = import.meta.glob(['../../**/*.{ts,tsx}', '!../../**/__tests__/**', '!../../i18n/**', '!../../generated/**'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

function stripComments(src: string): string {
  return src
    .replace(/\{\/\*[\s\S]*?\*\/\}/g, '')
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
}

describe('no hard-coded Chinese UI text outside the catalogs', () => {
  it('scans components, hooks, context and utils', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(30);
    const offenders: string[] = [];
    for (const [file, src] of Object.entries(sources)) {
      stripComments(src)
        .split('\n')
        .forEach((line, i) => {
          if (/[一-鿿]/.test(line)) offenders.push(`${file}:${i + 1}: ${line.trim().slice(0, 80)}`);
        });
    }
    expect(offenders).toEqual([]);
  });
});
