import React, { useEffect, useState } from 'react';
import { ArrowRight, Layers, ShieldAlert } from 'lucide-react';

import {
  fetchWorkbenchCatalog,
  type StrategyCardMeta,
  type WorkbenchCatalogResponse,
} from '../../../api/csMaptWorkbench';
import { useI18n } from '../../../i18n';
import { Panel, ScreenHead } from '../../ui/Panel';
import { Readout, ReadoutItem } from '../../ui/Readout';
import { Tag } from '../../ui/Tag';

function buildInitialCards(t: ReturnType<typeof useI18n>['t']): StrategyCardMeta[] {
  return [
    {
      strategy_id: 'divergence_reversal',
      kind: 'intraday_spec',
      category: 'RETAINED_INTRADAY',
      name_zh: t('csMaptWorkbench.hub.cardDivTitle'),
      name_en: t('csMaptWorkbench.hub.cardDivTitle'),
      subtitle_zh: t('csMaptWorkbench.hub.cardDivSub'),
      subtitle_en: t('csMaptWorkbench.hub.cardDivSub'),
      route: '#/models/backtests/divergence_reversal',
      supported_modes: ['INTRADAY_EXPLORATORY'],
      default_mode: 'INTRADAY_EXPLORATORY',
      data_status: 'RETAINED',
      counts: { drafts: 0, records: 0, done: 0 },
      authorizes_orders: false,
      live_eligible: false,
    },
    {
      strategy_id: 'CS-MAPT-CS',
      kind: 'cs_mapt_cs',
      category: 'CS_MAPT_WORKBENCH',
      name_zh: t('csMaptWorkbench.hub.cardCsTitle'),
      name_en: t('csMaptWorkbench.hub.cardCsTitle'),
      subtitle_zh: t('csMaptWorkbench.hub.cardCsSub'),
      subtitle_en: t('csMaptWorkbench.hub.cardCsSub'),
      route: '#/models/backtests/CS-MAPT-CS',
      supported_modes: ['L1', 'L2', 'L3'],
      default_mode: 'L2',
      data_status: 'L2_READY_L3_BLOCKED',
      counts: { drafts: 0, records: 0, done: 0 },
      authorizes_orders: false,
      live_eligible: false,
    },
    {
      strategy_id: 'CS-MAPT-INTRA',
      kind: 'cs_mapt_intra',
      category: 'CS_MAPT_WORKBENCH',
      name_zh: t('csMaptWorkbench.hub.cardIntraTitle'),
      name_en: t('csMaptWorkbench.hub.cardIntraTitle'),
      subtitle_zh: t('csMaptWorkbench.hub.cardIntraSub'),
      subtitle_en: t('csMaptWorkbench.hub.cardIntraSub'),
      route: '#/models/backtests/CS-MAPT-INTRA',
      supported_modes: ['L2', 'L3'],
      default_mode: 'L2',
      data_status: 'L2_READY_L3_BLOCKED',
      counts: { drafts: 0, records: 0, done: 0 },
      authorizes_orders: false,
      live_eligible: false,
    },
    {
      strategy_id: 'CS-MAPT-EVT',
      kind: 'cs_mapt_evt',
      category: 'CS_MAPT_WORKBENCH',
      name_zh: t('csMaptWorkbench.hub.cardEvtTitle'),
      name_en: t('csMaptWorkbench.hub.cardEvtTitle'),
      subtitle_zh: t('csMaptWorkbench.hub.cardEvtSub'),
      subtitle_en: t('csMaptWorkbench.hub.cardEvtSub'),
      route: '#/models/backtests/CS-MAPT-EVT',
      supported_modes: ['L1_RISK_CALIBRATION', 'L2', 'L3'],
      default_mode: 'L1_RISK_CALIBRATION',
      data_status: 'L1_CALIB_READY_L2_READY_L3_BLOCKED',
      counts: { drafts: 0, records: 0, done: 0 },
      authorizes_orders: false,
      live_eligible: false,
    },
  ];
}

export const CsMaptStrategyHub: React.FC<{
  onSelectStrategy: (strategyId: string) => void;
  onOpenClassicToolbox: () => void;
}> = ({ onSelectStrategy, onOpenClassicToolbox }) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';
  const [catalog, setCatalog] = useState<WorkbenchCatalogResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    void fetchWorkbenchCatalog(ctrl.signal)
      .then(data => {
        if (!ctrl.signal.aborted) setCatalog(data);
      })
      .catch(err => {
        if (!ctrl.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      });
    return () => ctrl.abort();
  }, []);

  const auth = catalog?.authorization;
  const authActive = auth?.status === 'ACTIVE';
  const cards = catalog?.strategies ?? buildInitialCards(t);

  return (
    <div className="space-y-6">
      <ScreenHead
        title={t('csMaptWorkbench.hub.title')}
        lede={t('csMaptWorkbench.hub.lede')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Tag tone="sim">{t('csMaptWorkbench.hub.researchOnlyBadge')}</Tag>
            <button type="button" className="sf-btn sf-btn-secondary" onClick={onOpenClassicToolbox}>
              <Layers className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('csMaptWorkbench.hub.classicToolbox')}</span>
            </button>
          </div>
        }
      >
        {error && (
          <div className="sf-notice" data-tone="down" role="alert">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}
        <Readout label={t('csMaptWorkbench.hub.title')}>
          <ReadoutItem
            lead
            label={t('csMaptWorkbench.hub.railStrategies')}
            value={catalog ? String(catalog.strategies.length) : '--'}
            note={t('csMaptWorkbench.hub.railStrategiesNote')}
          />
          <ReadoutItem
            label={t('csMaptWorkbench.hub.railAuth')}
            value={
              auth
                ? authActive
                  ? t('csMaptWorkbench.hub.railAuthActive')
                  : t('csMaptWorkbench.hub.railAuthUnsigned')
                : '--'
            }
            tone={authActive ? 'up' : 'warn'}
            note={auth?.owner ? `Owner: ${auth.owner}` : 'cs_mapt_workbench_l2_owner.json'}
          />
          <ReadoutItem
            label={t('csMaptWorkbench.hub.railBudget')}
            value={auth ? `${auth.remaining_trials} / ${auth.max_trials ?? 30}` : '--'}
            tone={auth && auth.remaining_trials > 0 ? undefined : 'warn'}
            note={t('csMaptWorkbench.hub.railBudgetNote', { max: auth?.max_trials ?? 30 })}
          />
          <ReadoutItem
            label={t('csMaptWorkbench.hub.railHoldout')}
            value={catalog?.holdout_cutoff_utc ?? '2026-12-01'}
            note={t('csMaptWorkbench.hub.railHoldoutNote')}
          />
        </Readout>
      </ScreenHead>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {cards.map((card: StrategyCardMeta) => {
          const isRetained = card.category === 'RETAINED_INTRADAY';
          const title = isEn ? card.name_en : card.name_zh;
          const subtitle = isEn ? card.subtitle_en : card.subtitle_zh;
          return (
            <Panel
              key={card.strategy_id}
              title={title}
              meta={isRetained ? `${card.strategy_id}/2.0` : card.strategy_id}
              badge={
                <Tag tone={isRetained ? 'tide' : 'sim'}>
                  {isRetained ? 'RETAINED' : card.supported_modes.join(' / ')}
                </Tag>
              }
              marks
            >
              <p className="text-[13.5px] text-ink-2 leading-relaxed">{subtitle}</p>
              <div className="mt-3 flex flex-wrap gap-2 text-[12px]">
                {card.parameter_stats && (
                  <Tag tone="neutral">
                    {t('csMaptWorkbench.hub.paramsSummary', {
                      total: card.parameter_stats.total,
                      editable: card.parameter_stats.editable,
                      blocked: card.parameter_stats.data_blocked,
                    })}
                  </Tag>
                )}
                <Tag tone="neutral">
                  {t('csMaptWorkbench.hub.draftsAndRuns', {
                    drafts: card.counts.drafts,
                    records: card.counts.records,
                  })}
                </Tag>
                <Tag tone={card.data_status === 'READY' || card.data_status === 'RETAINED' ? 'neutral' : 'warn'}>{card.data_status}</Tag>
              </div>
              {card.empirical_verdict && (
                <div className="sf-well mt-3 space-y-1 text-[12.5px] text-ink-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-code text-[11.5px] text-ink">
                      {card.empirical_verdict.experiment_id}
                    </span>
                    <Tag tone="warn">{card.empirical_verdict.status}</Tag>
                  </div>
                  <p className="leading-snug">{card.empirical_verdict.summary_zh}</p>
                </div>
              )}
              <div className="mt-4 flex items-center justify-between gap-2">
                <span className="font-code text-[11.5px] text-ink-3">{card.route}</span>
                <button
                  type="button"
                  data-testid={`open-strategy-${card.strategy_id}`}
                  className={`sf-btn sf-btn-sm ${isRetained ? 'sf-btn-secondary' : 'sf-btn-action'}`}
                  onClick={() => onSelectStrategy(card.strategy_id)}
                >
                  <span>{t('csMaptWorkbench.hub.openWorkbench')}</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </Panel>
          );
        })}
      </div>
    </div>
  );
};
