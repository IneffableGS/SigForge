import React from 'react';
import { Languages } from 'lucide-react';
import { LOCALES, LOCALE_LABELS, useI18n } from '../i18n';

/** Two-way toggle between Simplified Chinese and English; applies instantly, no reload. */
export const LanguageSwitcher: React.FC = () => {
  const { locale, setLocale, t } = useI18n();
  return (
    <div
      role="group"
      aria-label={t('common.language.label')}
      title={t('common.language.switchTo')}
      className="flex items-center gap-0.5 p-0.5 rounded-full bg-white/55 ring-1 ring-white/70 text-[11px] font-semibold"
    >
      <Languages className="w-3.5 h-3.5 text-slate-400 mx-1.5" aria-hidden="true" />
      {LOCALES.map(code => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-pressed={locale === code}
          onClick={() => setLocale(code)}
          className={`px-2.5 py-1 rounded-full transition-colors whitespace-nowrap ${
            locale === code ? 'bg-surface text-slate-100 shadow-sm ring-1 ring-slate-800' : 'text-slate-400 hover:text-slate-100'
          }`}
        >
          {LOCALE_LABELS[code]}
        </button>
      ))}
    </div>
  );
};
