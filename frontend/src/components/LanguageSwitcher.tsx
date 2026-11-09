import React from 'react';
import { LOCALES, LOCALE_LABELS, useI18n } from '../i18n';
import { Bracketed } from './ui/Bracketed';

/**
 * Header status-line toggle between Simplified Chinese and English: LANG[current]; one click switches
 * to the other language, instantly, no reload.
 */
export const LanguageSwitcher: React.FC = () => {
  const { locale, setLocale, t } = useI18n();
  const next = LOCALES[(LOCALES.indexOf(locale) + 1) % LOCALES.length];
  return (
    <button
      type="button"
      onClick={() => setLocale(next)}
      aria-label={`${t('common.language.switchTo')}: ${LOCALE_LABELS[next]}`}
      title={t('common.language.switchTo')}
      className="sf-chrome-item sf-chrome-link"
    >
      <Bracketed label={t('header.lang')}>
        <span lang={locale}>{LOCALE_LABELS[locale]}</span>
      </Bracketed>
    </button>
  );
};
