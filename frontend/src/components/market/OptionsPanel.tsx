import React, { useEffect, useState } from 'react';

import { useI18n, type MessageKey } from '../../i18n';
import type { Resource } from '../../hooks/useMarketData';
import { CHART } from '../../theme/chartPalette';
import { compact, strikesFor, visibleStrikes, type OptionsData } from '../../utils/marketOverview';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag } from '../ui/Tag';
import { BlockStatus } from './BlockStatus';
import { ColumnChart, Legend } from './charts';

export const OPTION_CURRENCIES = ['BTC', 'ETH'] as const;
const usd = (v: number | null) => (v === null ? '--' : `$${compact(v)}`);
const shortDate = (iso: string) => iso.slice(5); // MM-DD
const strikeLabel = (k: number) => (k >= 1000 ? `${(k / 1000).toFixed(k % 1000 ? 1 : 0)}K` : String(k));

/**
 * Deribit options open interest: headline figures, OI by expiry (calls / puts stacked) and by strike for
 * one expiry or all, with the index and max-pain markers; then the futures venues behind the
 * options / futures ratio.
 */
export const OptionsPanel: React.FC<{
  res: Resource<OptionsData | null>;
  currency: string;
  onCurrency: (c: string) => void;
}> = ({ res, currency, onCurrency }) => {
  const { t } = useI18n();
  const d = res.data;
  const [expiry, setExpiry] = useState<string>('all');
  useEffect(() => setExpiry('all'), [currency]);
  const nearest = d?.expiries[0] ?? null;
  const chosen = expiry === 'all' ? null : d?.expiries.find(e => e.expiry === expiry) ?? null;
  const strikes = d ? visibleStrikes(strikesFor(d, expiry), d.indexPrice) : [];
  const calls = t('market.options.calls');
  const puts = t('market.options.puts');
  const answered = d?.ratio.venues.filter(v => v.oiUsd !== null).length ?? 0;
  const markers = [
    ...(d?.indexPrice ? [{ value: d.indexPrice, label: `${t('market.options.index')} ${compact(d.indexPrice)}` }] : []),
    ...(chosen?.maxPain ? [{ value: chosen.maxPain, label: `${t('market.options.painMarker')} ${compact(chosen.maxPain)}` }] : []),
  ];

  return (
    <Panel
      title={t('market.options.title')}
      meta={t('market.options.meta')}
      actions={
        <div className="sf-seg">
          {OPTION_CURRENCIES.map(c => (
            <button key={c} type="button" onClick={() => onCurrency(c)} aria-pressed={currency === c}>
              {c}
            </button>
          ))}
        </div>
      }
    >
      <BlockStatus res={res} />
      {!d ? (
        !res.loading && <div className="sf-empty">{t('market.options.empty')}</div>
      ) : (
        <div className="space-y-6">
          <Readout label={t('market.options.title')}>
            <ReadoutItem
              lead
              label={t('market.options.oi')}
              value={usd(d.oiUsd)}
              note={t('market.options.oiNote', { calls: compact(d.callOi), puts: compact(d.putOi), unit: currency })}
            />
            <ReadoutItem
              label={t('market.options.pcr')}
              value={d.putCallOiRatio === null ? '--' : d.putCallOiRatio.toFixed(2)}
              note={t('market.options.pcrNote', { v: d.putCallVolumeRatio === null ? '--' : d.putCallVolumeRatio.toFixed(2) })}
            />
            <ReadoutItem
              label={t('market.options.maxPain', { expiry: nearest ? shortDate(nearest.expiry) : '--' })}
              value={nearest?.maxPain ? compact(nearest.maxPain) : '--'}
              note={t('market.options.maxPainNote', { index: d.indexPrice ? compact(d.indexPrice) : '--' })}
            />
            <ReadoutItem
              label={t('market.options.ratio')}
              value={d.ratio.ratio === null ? '--' : d.ratio.ratio.toFixed(2)}
              note={t('market.options.ratioNote', { futures: usd(d.ratio.futuresUsd), venues: answered })}
            />
          </Readout>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-7">
            <section className="min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                <h4 className="sf-subhead">{t('market.options.byExpiry', { unit: currency })}</h4>
                <Legend items={[{ label: calls, color: CHART.up }, { label: puts, color: CHART.down }]} />
              </div>
              <ColumnChart
                categories={d.expiries.map(e => shortDate(e.expiry))}
                series={[
                  { key: 'calls', label: calls, color: CHART.up, values: d.expiries.map(e => e.callOi) },
                  { key: 'puts', label: puts, color: CHART.down, values: d.expiries.map(e => e.putOi) },
                ]}
                stacked
                height={240}
                yFormat={v => compact(v, 1)}
                valueFormat={v => `${compact(v)} ${currency}`}
                ariaLabel={t('market.options.byExpiry', { unit: currency })}
              />
            </section>
            <section className="min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                <h4 className="sf-subhead">{t('market.options.byStrike', { unit: currency })}</h4>
                <div className="flex items-center gap-3">
                  <Legend items={[{ label: calls, color: CHART.up }, { label: puts, color: CHART.down }]} />
                  <select value={expiry} onChange={e => setExpiry(e.target.value)} aria-label={t('market.options.expiry')} className="sf-field w-auto">
                    <option value="all">{t('market.options.allExpiries')}</option>
                    {d.expiries.map(e => (
                      <option key={e.expiry} value={e.expiry}>
                        {`${e.expiry} · ${t('market.options.days', { n: e.daysToExpiry === null ? '--' : Math.max(0, Math.round(e.daysToExpiry)) })}`}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <ColumnChart
                categories={strikes.map(k => strikeLabel(k.strike))}
                series={[
                  { key: 'calls', label: calls, color: CHART.up, values: strikes.map(k => k.callOi) },
                  { key: 'puts', label: puts, color: CHART.down, values: strikes.map(k => k.putOi) },
                ]}
                height={240}
                yFormat={v => compact(v, 1)}
                valueFormat={v => `${compact(v)} ${currency}`}
                positions={strikes.map(k => k.strike)}
                markers={markers}
                ariaLabel={t('market.options.byStrike', { unit: currency })}
              />
              <p className="text-[12px] text-ink-4 mt-1">{t('market.options.strikeNote')}</p>
            </section>
          </div>

          <section>
            <h4 className="sf-subhead mb-1">{t('market.options.venuesTitle')}</h4>
            <p className="text-[12px] text-ink-4 mb-2">{t('market.options.venuesNote')}</p>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('market.options.col.venue')}</th>
                    <th>{t('market.options.col.contract')}</th>
                    <th className="num">{t('market.options.col.oi')}</th>
                    <th>{t('market.options.col.status')}</th>
                  </tr>
                </thead>
                <tbody>
                  {d.ratio.venues.map(v => (
                    <tr key={v.venue}>
                      <td>{t(`market.options.venue.${v.venue}` as MessageKey)}</td>
                      <td className="font-code text-[12px] text-ink-3">{v.contract ?? '--'}</td>
                      <td className="num tabular-nums">{usd(v.oiUsd)}</td>
                      <td className="text-ink-3 [overflow-wrap:anywhere]">
                        {v.oiUsd !== null ? <Tag tone="up">{t('market.options.venueOk')}</Tag> : <Tag tone="down">{v.error ?? '--'}</Tag>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </Panel>
  );
};
