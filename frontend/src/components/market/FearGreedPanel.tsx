import React from 'react';

import { useI18n } from '../../i18n';
import type { Resource } from '../../hooks/useMarketData';
import { CHART } from '../../theme/chartPalette';
import { fearGreedBand, fearGreedDay, latest, type FearGreedPoint } from '../../utils/marketOverview';
import { Panel } from '../ui/Panel';
import { BlockStatus } from './BlockStatus';
import { LineChart } from './charts';

// The 0-100 track in five bands (alternative.me's own cut points), extreme fear to extreme greed.
const BANDS = [
  { to: 24, fill: '#f6d5db' },
  { to: 44, fill: '#fbe7ea' },
  { to: 55, fill: '#eeeeee' },
  { to: 75, fill: '#e3f2ea' },
  { to: 100, fill: '#cfe9dc' },
];

const mmdd = (t: number) => {
  const d = new Date(t);
  return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

/** Today's index as the panel's one big figure, its band on a 0-100 meter, and the last 30 days. */
export const FearGreedPanel: React.FC<{ res: Resource<FearGreedPoint[]> }> = ({ res }) => {
  const { t } = useI18n();
  const series = res.data ?? [];
  const now = latest(series);
  const band = now ? fearGreedBand(now.value) : null;

  return (
    <Panel title={t('market.fg.title')}>
      <BlockStatus res={res} />
      {!now ? (
        !res.loading && <div className="sf-empty">{t('market.fg.empty')}</div>
      ) : (
        <div className="space-y-5">
          <div className="flex items-baseline gap-3">
            <span className="font-display text-[3rem] leading-none text-ink">{now.value}</span>
            <span className="text-[15px] text-ink-2">{band ? t(`market.fg.band.${band}`) : '--'}</span>
            {/* the reading's own day: the index is published once a day; "updated" above is when the page read it */}
            <span className="text-[12px] text-ink-4 tabular-nums">{t('market.fg.day', { day: fearGreedDay(now.t) ?? '--' })}</span>
          </div>
          <div>
            <div className="relative h-2.5 rounded-full overflow-hidden flex" aria-hidden="true">
              {BANDS.map((b, i) => (
                <span key={b.to} style={{ background: b.fill, width: `${b.to - (i ? BANDS[i - 1].to : 0)}%` }} />
              ))}
            </div>
            <div className="relative h-3">
              <span className="absolute -top-3.5 w-0.5 h-4 rounded-full bg-ink" style={{ left: `calc(${now.value}% - 1px)` }} aria-hidden="true" />
            </div>
            <div className="flex justify-between text-[12px] text-ink-4">
              <span>0 · {t('market.fg.band.extremeFear')}</span>
              <span>{t('market.fg.band.extremeGreed')} · 100</span>
            </div>
          </div>
          <div>
            <h4 className="sf-subhead mb-1">{t('market.fg.history', { n: series.length })}</h4>
            <LineChart
              series={[{ key: 'fg', label: t('market.fg.title'), color: CHART.ma50, points: series.map(p => ({ t: p.t, v: p.value })) }]}
              height={180}
              area
              yDomain={[0, 100]}
              yFormat={v => String(Math.round(v))}
              xFormat={mmdd}
              reference={{ value: 50, label: t('market.fg.band.neutral') }}
              ariaLabel={t('market.fg.history', { n: series.length })}
            />
          </div>
        </div>
      )}
    </Panel>
  );
};
