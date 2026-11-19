import React, { useState } from 'react';
import { BarChart3, Bot } from 'lucide-react';

import { useSigForge } from '../context/SigForgeContext';
import { useI18n } from '../i18n';
import { AttributionView } from './AttributionView';
import { StrategyDeskView } from './StrategyDeskView';
import { Panel } from './ui/Panel';
import { Tag } from './ui/Tag';

export type IncubationTab = 'desk' | 'runs' | 'attribution';

/**
 * Unified live/demo run monitoring workspace (#/models/strategies):
 * strictly inherits active environment from global Header switcher (Demo vs Mainnet)
 * with zero redundant OMS or duplicate KPI views.
 */
export const IncubationSuiteView: React.FC<{ initialTab?: IncubationTab }> = ({ initialTab = 'desk' }) => {
  const { t } = useI18n();
  const { environment } = useSigForge();
  const [tab, setTab] = useState<'desk' | 'attribution'>(initialTab === 'attribution' ? 'attribution' : 'desk');

  const modeTitle =
    environment === 'mainnet' ? t('app.models.strategiesMainnet') : t('app.models.strategiesDemo');

  const tabs: { id: 'desk' | 'attribution'; label: string; icon: typeof Bot }[] = [
    { id: 'desk', label: t('app.models.desk'), icon: Bot },
    { id: 'attribution', label: t('app.models.attribution'), icon: BarChart3 },
  ];

  return (
    <div className="space-y-6">
      <Panel className="min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="m-0 text-[15px] font-semibold text-ink">{modeTitle}</h2>
              <Tag tone={environment === 'mainnet' ? 'down' : 'warn'}>
                {environment === 'mainnet' ? t('header.envMainnet') : t('header.envDemo')}
              </Tag>
            </div>
            <p className="m-0 text-[13px] text-ink-3">{t('app.incubation.guide')}</p>
          </div>
          <div className="sf-seg" role="tablist" aria-label={modeTitle}>
            {tabs.map(item => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  role="tab"
                  aria-selected={tab === item.id}
                  aria-pressed={tab === item.id}
                  onClick={() => setTab(item.id)}
                  className="inline-flex items-center gap-1.5"
                >
                  <Icon className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      </Panel>

      {tab === 'desk' && <StrategyDeskView />}
      {tab === 'attribution' && <AttributionView />}
    </div>
  );
};
