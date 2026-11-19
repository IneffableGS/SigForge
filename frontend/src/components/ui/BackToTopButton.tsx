import React, { useEffect, useState } from 'react';
import { ArrowUp } from 'lucide-react';

import { useI18n } from '../../i18n';

const SHOW_AFTER_PX = 240;

export const BackToTopButton: React.FC = () => {
  const { t } = useI18n();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const update = () => {
      const y = typeof window !== 'undefined' ? window.scrollY || document.documentElement.scrollTop || 0 : 0;
      setVisible(y > SHOW_AFTER_PX);
    };
    update();
    window.addEventListener('scroll', update, { passive: true });
    return () => window.removeEventListener('scroll', update);
  }, []);

  const scrollTop = () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <button
      type="button"
      onClick={scrollTop}
      aria-label={t('common.actions.backToTop')}
      title={t('common.actions.backToTop')}
      aria-hidden={!visible}
      tabIndex={visible ? 0 : -1}
      className={[
        'fixed bottom-6 right-6 z-40 inline-flex items-center gap-1.5 px-3 py-2',
        'border border-line bg-surface/95 backdrop-blur-sm text-[12px] font-medium text-ink shadow-sm',
        'hover:border-ink-3 hover:bg-hover focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ink',
        'transition-all duration-200',
        visible ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-2 pointer-events-none',
      ].join(' ')}
    >
      <ArrowUp className="w-3.5 h-3.5 text-tide" aria-hidden="true" />
      <span>{t('common.actions.backToTop')}</span>
    </button>
  );
};
