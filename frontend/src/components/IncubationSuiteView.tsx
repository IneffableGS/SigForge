import React, { useState } from 'react';
import { Activity, BarChart3, Bot } from 'lucide-react';

import { useI18n } from '../i18n';
import { AttributionView } from './AttributionView';
import { ExperimentalTradingView } from './ExperimentalTradingView';
import { StrategyDeskView } from './StrategyDeskView';
import { Panel } from './ui/Panel';

export type IncubationTab = 'desk' | 'runs' | 'attribution';

/**
 * Unified incubation monitoring workspace (#/models/strategies):
 * combines live sleeve overview (StrategyDeskView), order/run details (ExperimentalTradingView),
 * and fill P&L attribution (AttributionView) into a single coherent destination.
 */
export const IncubationSuiteView: React.FC<{ initialTab?: IncubationTab }> = ({ initialTab = 'desk' }) => {
  const { t } = useI18n();
  const [tab, setTab] = useState<IncubationTab>(initialTab);

  const tabs: { id: IncubationTab; label: string; icon: typeof Bot }[] = [
    { id: 'desk', label: t('app.models.strategies'), icon: Bot },
    { id: 'runs', label: t('app.models.runs'), icon: Activity },
    { id: 'attribution', label: t('app.models.attribution'), icon: BarChart3 },
  ];

  return (
    <div className="space-y-6">
      <Panel className="min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="m-0 text-[15px] font-semibold text-ink">{t('app.incubation.title')}</h2>
            <p className="m-0 text-[13px] text-ink-3">{t('app.incubation.guide')}</p>
          </div>
          <div className="sf-seg" role="tablist" aria-label={t('app.incubation.title')}>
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

      {tab === 'desk' && <StrategyDeskView onOpenDetail={() => setTab('runs')} />}
      {tab === 'runs' && <ExperimentalTradingView />}
      {tab === 'attribution' && <AttributionView />}
    </div>
  );
};
