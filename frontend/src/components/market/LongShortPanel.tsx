import React from 'react';

import { useI18n } from '../../i18n';
import type { Resource } from '../../hooks/useMarketData';
import { CHART } from '../../theme/chartPalette';
import { latest, RATIO_KEYS, type SymbolRatios } from '../../utils/marketOverview';
import { Panel } from '../ui/Panel';
import { BlockStatus } from './BlockStatus';
import { LineChart, Legend } from './charts';

export const LS_PERIODS = ['5m', '15m', '1h', '4h', '1d'] as const;
const LS_SYMBOLS = [
  ['BTCUSDT', 'BTC'],
  ['ETHUSDT', 'ETH'],
] as const;

const tick = (period: string) => (t: number) => {
  const d = new Date(t);
  const md = `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const hm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  return period === '1d' ? md : period === '1h' || period === '4h' ? `${md} ${hm}` : hm;
};

/**
 * BTC and ETH: the latest of the four Binance ratios in a table, and two of them over time
 * (global accounts, top-trader positions) against the 1.0 line.
 */
export const LongShortPanel: React.FC<{
  res: Resource<Record<string, SymbolRatios>>;
  period: string;
  onPeriod: (p: string) => void;
}> = ({ res, period, onPeriod }) => {
  const { t } = useI18n();
  const data = res.data ?? {};
  const globalLabel = t('market.ls.key.global_account');
  const topLabel = t('market.ls.key.top_position');

  const symbolList: ReadonlyArray<readonly [string, string]> = React.useMemo(() => {
    const keys = Object.keys(data);
    if (keys.length === 0) return [...LS_SYMBOLS];
    const ordered = [
      ...LS_SYMBOLS.map(([s]) => s).filter(s => keys.includes(s)),
      ...keys.filter(k => !LS_SYMBOLS.some(([s]) => s === k)),
    ];
    return ordered.map((sym): readonly [string, string] => [sym, sym.replace(/USDT$/i, '')]);
  }, [data]);

  return (
    <Panel
      title={t('market.ls.title')}
      meta={t('market.ls.meta')}
      actions={
        <div className="sf-seg" aria-label={t('market.ls.period')}>
          {LS_PERIODS.map(p => (
            <button key={p} type="button" onClick={() => onPeriod(p)} aria-pressed={period === p}>
              {p}
            </button>
          ))}
        </div>
      }
    >
      <BlockStatus res={res} />
      {!Object.keys(data).length && !res.loading && <div className="sf-empty">{t('market.ls.empty')}</div>}
      {Object.keys(data).length > 0 && (
        <div className="space-y-6">
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('market.ls.col.ratio')}</th>
                  {symbolList.map(([sym, base]) => (
                    <th key={sym} className="num">{base}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {RATIO_KEYS.map(key => (
                  <tr key={key}>
                    <td>{t(`market.ls.key.${key}`)}</td>
                    {symbolList.map(([sym]) => {
                      const last = latest(data[sym]?.series[key] ?? []);
                      const err = data[sym]?.errors[key];
                      return (
                        <td key={sym} className="num tabular-nums" title={err}>
                          {last ? last.value.toFixed(4) : '--'}
                          {last?.longShare !== null && last?.longShare !== undefined && key !== 'taker_volume' && (
                            <span className="text-ink-4"> · {(last.longShare * 100).toFixed(1)}%</span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex justify-end">
            <Legend items={[{ label: globalLabel, color: CHART.ma50, kind: 'line' }, { label: topLabel, color: CHART.ma20, kind: 'line' }]} />
          </div>
          <div className={`grid grid-cols-1 gap-7 ${symbolList.length >= 3 ? 'lg:grid-cols-3' : 'md:grid-cols-2'}`}>
            {symbolList.map(([sym, base]) => {
              const s = data[sym];
              const series = [
                { key: 'global', label: globalLabel, color: CHART.ma50, points: (s?.series.global_account ?? []).map(p => ({ t: p.t, v: p.value })) },
                { key: 'top', label: topLabel, color: CHART.ma20, points: (s?.series.top_position ?? []).map(p => ({ t: p.t, v: p.value })) },
              ];
              return (
                <section key={sym} className="min-w-0">
                  <h4 className="sf-subhead mb-1">{t('market.ls.chart', { symbol: base })}</h4>
                  {series.some(x => x.points.length) ? (
                    <LineChart
                      series={series}
                      height={200}
                      yFormat={v => v.toFixed(2)}
                      xFormat={tick(period)}
                      reference={{ value: 1, label: t('market.ls.even') }}
                      ariaLabel={t('market.ls.chart', { symbol: base })}
                    />
                  ) : (
                    <div className="sf-empty">{t('market.ls.empty')}</div>
                  )}
                </section>
              );
            })}
          </div>
        </div>
      )}
    </Panel>
  );
};
