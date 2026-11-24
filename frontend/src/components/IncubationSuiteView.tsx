import React from 'react';
import { ExternalLink } from 'lucide-react';

import { useSigForge } from '../context/SigForgeContext';
import { useI18n } from '../i18n';
import { StrategyDeskView } from './StrategyDeskView';
import { Panel } from './ui/Panel';
import { Tag } from './ui/Tag';

export type IncubationTab = 'desk' | 'runs' | 'attribution';

/**
 * Unified Strategy Performance workspace (#/models/strategies):
 * strictly inherits active environment from global Header switcher (Demo vs Mainnet)
 * showing combined post-execution performance & PnL attribution on one page (all OMS/account controls live in OMS).
 */
export const IncubationSuiteView: React.FC<{ initialTab?: IncubationTab }> = () => {
  const { t } = useI18n();
  const { environment } = useSigForge();
  const pageTitle = t('app.models.strategies');

  return (
    <div className="space-y-6">
      <Panel className="min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="m-0 text-[15px] font-semibold text-ink">{pageTitle}</h2>
              <Tag tone={environment === 'mainnet' ? 'down' : 'warn'}>
                {environment === 'mainnet' ? t('header.envMainnet') : t('header.envDemo')}
              </Tag>
            </div>
            <p className="m-0 text-[13px] text-ink-3">{t('app.incubation.guide')}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <a href="#/trading/cockpit" className="sf-btn sf-btn-secondary py-1.5 px-2.5 text-[12px]">
              <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{t('desk.gotoOms')}</span>
            </a>
          </div>
        </div>
      </Panel>

      <StrategyDeskView embedded />
    </div>
  );
};
