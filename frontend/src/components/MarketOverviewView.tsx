import React, { useState } from 'react';
import { RefreshCw } from 'lucide-react';

import { useI18n } from '../i18n';
import { useMarketResource } from '../hooks/useMarketData';
import { apiFetch } from '../utils/api';
import {
  compact,
  fearGreedBand,
  latest,
  parseFearGreed,
  parseFunding,
  parseHeatmap,
  parseLiquidations,
  parseLongShort,
  parseOptions,
} from '../utils/marketOverview';
import { SourceHealthPanel } from './SourceHealthPanel';
import { FearGreedPanel } from './market/FearGreedPanel';
import { FundingPanel } from './market/FundingPanel';
import { HeatmapPanel } from './market/HeatmapPanel';
import { LiquidationPanel } from './market/LiquidationPanel';
import { LongShortPanel } from './market/LongShortPanel';
import { OptionsPanel } from './market/OptionsPanel';
import { ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';

// 市场数据总览: market-wide data from GET /api/market/* (each block loads and fails on its own) and
// the data-source health matrix. Display only: nothing here feeds a decision.

const MINUTE = 60_000;
const usd = (v: number | null | undefined) => (v === null || v === undefined ? '--' : `$${compact(v)}`);

export const MarketOverviewView: React.FC = () => {
  const { t } = useI18n();
  const [liqHours, setLiqHours] = useState(24);
  const [lsPeriod, setLsPeriod] = useState('1h');
  const [currency, setCurrency] = useState('BTC');

  const heatmap = useMarketResource(() => apiFetch('/api/market/heatmap?limit=60'), parseHeatmap, [], MINUTE);
  const funding = useMarketResource(() => apiFetch('/api/market/funding'), parseFunding, [], MINUTE);
  const liquidations = useMarketResource(() => apiFetch(`/api/market/liquidations?hours=${liqHours}`), parseLiquidations, [liqHours], 5 * MINUTE);
  const longShort = useMarketResource(() => apiFetch(`/api/market/long-short?period=${lsPeriod}&limit=48`), parseLongShort, [lsPeriod], 5 * MINUTE);
  const options = useMarketResource(() => apiFetch(`/api/market/options?currency=${currency}`), parseOptions, [currency], 5 * MINUTE);
  const fearGreed = useMarketResource(() => apiFetch('/api/market/fear-greed?limit=30'), parseFearGreed, [], 60 * MINUTE);

  const all = [heatmap, funding, liquidations, longShort, options, fearGreed];
  const loading = all.some(r => r.loading);
  const fg = latest(fearGreed.data ?? []);
  const liq = liquidations.data;
  const btc = latest(longShort.data?.BTCUSDT?.series.global_account ?? []);
  const ratio = options.data?.ratio ?? null;

  return (
    <div className="space-y-6">
      <ScreenHead
        title={t('market.title')}
        lede={t('market.subtitle')}
        actions={
          <button type="button" onClick={() => all.forEach(r => void r.reload())} disabled={loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('market.refreshAll')}</span>
          </button>
        }
      >
        <Readout label={t('market.title')}>
          <ReadoutItem
            lead
            label={t('market.readout.fearGreed')}
            value={fg ? String(fg.value) : '--'}
            note={fg ? t(`market.fg.band.${fearGreedBand(fg.value)}`) : undefined}
          />
          <ReadoutItem
            label={t('market.readout.liq', { hours: liqHours })}
            value={liq && liq.longUsd !== null && liq.shortUsd !== null ? usd(liq.longUsd + liq.shortUsd) : '--'}
            note={t('market.readout.liqNote', { long: usd(liq?.longUsd), short: usd(liq?.shortUsd) })}
          />
          <ReadoutItem
            label={t('market.readout.btcRatio')}
            value={btc ? btc.value.toFixed(2) : '--'}
            note={t('market.readout.btcRatioNote', { share: btc?.longShare != null ? `${(btc.longShare * 100).toFixed(1)}%` : '--' })}
          />
          <ReadoutItem
            label={t('market.readout.optRatio', { currency })}
            value={ratio?.ratio != null ? ratio.ratio.toFixed(2) : '--'}
            note={t('market.readout.optRatioNote', { options: usd(ratio?.optionsUsd), futures: usd(ratio?.futuresUsd) })}
          />
        </Readout>
      </ScreenHead>

      <SourceHealthPanel />

      <HeatmapPanel res={heatmap} />

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-7 items-start">
        <FundingPanel res={funding} />
        <LiquidationPanel res={liquidations} hours={liqHours} onHours={setLiqHours} />
      </div>

      <OptionsPanel res={options} currency={currency} onCurrency={setCurrency} />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-7 items-start">
        <div className="xl:col-span-2 min-w-0">
          <LongShortPanel res={longShort} period={lsPeriod} onPeriod={setLsPeriod} />
        </div>
        <FearGreedPanel res={fearGreed} />
      </div>
    </div>
  );
};
