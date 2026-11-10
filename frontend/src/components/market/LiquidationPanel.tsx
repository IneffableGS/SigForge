import React from 'react';

import { useI18n } from '../../i18n';
import type { Resource } from '../../hooks/useMarketData';
import { CHART } from '../../theme/chartPalette';
import { compact, hourRanges, type Liquidations } from '../../utils/marketOverview';
import { Panel } from '../ui/Panel';
import { BlockStatus } from './BlockStatus';
import { ColumnChart, Legend } from './charts';

export const LIQ_WINDOWS = [1, 4, 12, 24] as const;
const usd = (v: number | null) => (v === null ? '--' : `$${compact(v)}`);
const hhmm = (t: number) => {
  const d = new Date(t);
  return `${String(d.getHours()).padStart(2, '0')}:00`;
};
const pad = (n: number) => String(n).padStart(2, '0');
const ago = (ms: number | null) => {
  if (ms === null) return '--';
  const d = new Date(ms);
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

/** Long / short liquidations from Coinalyze (Crypto 20 members' USDT perpetuals on Binance and Bybit), coverage stated. */
export const LiquidationPanel: React.FC<{ res: Resource<Liquidations>; hours: number; onHours: (h: number) => void }> = ({ res, hours, onHours }) => {
  const { t } = useI18n();
  const d = res.data;
  const longLabel = t('market.liq.long');
  const shortLabel = t('market.liq.short');

  return (
    <Panel
      title={t('market.liq.title')}
      meta={t('market.liq.meta')}
      actions={
        <div className="sf-seg">
          {LIQ_WINDOWS.map(h => (
            <button key={h} type="button" onClick={() => onHours(h)} aria-pressed={hours === h}>
              {t('market.liq.window', { n: h })}
            </button>
          ))}
        </div>
      }
    >
      <BlockStatus res={res} />
      <dl className="grid grid-cols-3 gap-4 mb-4">
        {[
          [t('market.liq.total'), d && d.longUsd !== null && d.shortUsd !== null ? d.longUsd + d.shortUsd : null],
          [longLabel, d?.longUsd ?? null],
          [shortLabel, d?.shortUsd ?? null],
        ].map(([label, value]) => (
          <div key={String(label)}>
            <dt className="text-[13px] text-ink-3">{label}</dt>
            <dd className="font-display text-[1.5rem] leading-tight text-ink">{usd(value as number | null)}</dd>
          </div>
        ))}
      </dl>

      {d && d.gapHours.length > 0 && (
        <div className="sf-notice mb-3" data-tone="warn" role="status">
          <span className="min-w-0">
            {t('market.liq.gaps', {
              ranges: hourRanges(d.gapHours).map(([a, b]) => `${ago(a)}–${hhmm(b)}`).join('、'),
              n: d.gapHours.length,
            })}
          </span>
        </div>
      )}
      {d && d.hourly.length > 0 ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
            <h4 className="sf-subhead">{t('market.liq.hourly')}</h4>
            <Legend items={[{ label: longLabel, color: CHART.down }, { label: shortLabel, color: CHART.up }]} />
          </div>
          <ColumnChart
            categories={d.hourly.map(h => hhmm(h.t))}
            series={[
              { key: 'long', label: longLabel, color: CHART.down, values: d.hourly.map(h => h.longUsd) },
              { key: 'short', label: shortLabel, color: CHART.up, values: d.hourly.map(h => h.shortUsd) },
            ]}
            stacked
            height={200}
            yFormat={v => compact(v, 1)}
            valueFormat={v => `$${compact(v)}`}
            ariaLabel={t('market.liq.hourly')}
          />
        </>
      ) : (
        !res.loading && <div className="sf-empty">{t('market.liq.empty')}</div>
      )}

      {d && (
        <div className="grid grid-cols-1 2xl:grid-cols-2 gap-6 mt-5">
          <div>
            <h4 className="sf-subhead mb-2">{t('market.liq.venues')}</h4>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('market.liq.col.venue')}</th>
                    <th className="num">{t('market.liq.col.long')}</th>
                    <th className="num">{t('market.liq.col.short')}</th>
                    <th className="num">{t('market.liq.col.events')}</th>
                    <th>{t('market.liq.col.fetched')}</th>
                  </tr>
                </thead>
                <tbody>
                  {d.venues.map(v => (
                    <tr key={v.venue} title={v.coverage ?? undefined}>
                      <td>{v.venue === 'binance' || v.venue === 'bybit' ? t(`market.liq.venue.${v.venue}`) : v.venue}</td>
                      {v.available ? (
                        <>
                          <td className="num tabular-nums">{usd(v.longUsd)}</td>
                          <td className="num tabular-nums">{usd(v.shortUsd)}</td>
                          <td className="num tabular-nums text-ink-3">{v.events ?? '--'} / {v.marketsCovered ?? '--'}</td>
                          <td className="tabular-nums text-ink-3 whitespace-nowrap">{ago(v.fetchedAtMs)}</td>
                        </>
                      ) : (
                        <td colSpan={4} className="text-ink-3">{t('market.liq.absent')}</td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {d.coins.length > 0 && <p className="text-[12px] text-ink-4 mt-2">{t('market.liq.coins', { n: d.coins.length, coins: d.coins.join(' · ') })}</p>}
          </div>
          <div>
            <h4 className="sf-subhead mb-2">{t('market.liq.top')}</h4>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('market.liq.col.symbol')}</th>
                    <th className="num">{t('market.liq.col.long')}</th>
                    <th className="num">{t('market.liq.col.short')}</th>
                    <th className="num">{t('market.liq.col.total')}</th>
                  </tr>
                </thead>
                <tbody>
                  {d.top.slice(0, 8).map(s => (
                    <tr key={s.symbol}>
                      <td className="text-ink">{s.symbol}</td>
                      <td className="num tabular-nums">{usd(s.longUsd)}</td>
                      <td className="num tabular-nums">{usd(s.shortUsd)}</td>
                      <td className="num tabular-nums text-ink">{usd(s.longUsd + s.shortUsd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </Panel>
  );
};
