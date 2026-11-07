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
      className="flex items-center bg-slate-900 border border-slate-800 rounded-lg p-0.5 text-[10px] font-mono font-bold"
    >
      <Languages className="w-3.5 h-3.5 text-slate-400 mx-1" aria-hidden="true" />
      {LOCALES.map(code => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-pressed={locale === code}
          onClick={() => setLocale(code)}
          className={`px-2 py-1 rounded-md transition-all whitespace-nowrap ${
            locale === code ? 'bg-cyan-950 text-cyan-300 border border-cyan-800' : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          {LOCALE_LABELS[code]}
        </button>
      ))}
    </div>
  );
};
