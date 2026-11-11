import React from 'react';

import { useI18n } from '../../i18n';
import type { Resource } from '../../hooks/useMarketData';
import { stampDateTime } from '../../utils/marketOverview';

/** One quiet line under a block's head: an upstream error (if any), the source and when the data arrived. */
export const BlockStatus: React.FC<{ res: Resource<unknown> }> = ({ res }) => {
  const { t } = useI18n();
  const time = stampDateTime(res.at);  // with the year (owner 2026-11-11)
  return (
    <div className="mb-3 space-y-1">
      {res.error && (
        <div className="sf-notice" data-tone="down" role="alert">
          <span className="break-words min-w-0">{t('market.errorLine', { error: res.error })}</span>
        </div>
      )}
      {res.loading && !res.at && !res.error && <p className="text-[12px] text-ink-4">{t('market.loading')}</p>}
      {(res.source || time) && (
        <p className="text-[12px] text-ink-4 [overflow-wrap:anywhere]">
          {[res.source ? t('market.source', { source: res.source }) : null, time ? t('market.updated', { time }) : null].filter(Boolean).join(' · ')}
        </p>
      )}
    </div>
  );
};
