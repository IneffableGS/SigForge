import React, { useState } from 'react';

import { useI18n, type MessageKey } from '../../i18n';
import { useIndicatorCatalog } from '../../hooks/useResearchObjects';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import type { IndicatorComputeResponse, IndicatorSpecItem } from '../../utils/indicators';
import { ErrorNotice, jsonBody } from '../proposals/shared';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';

const CATEGORY_KEYS = [
  'all',
  'moving_average',
  'momentum',
  'volatility',
  'trend',
  'volume',
  'structure',
] as const;

export const IndicatorCatalogPanel: React.FC = () => {
  const { t } = useI18n();
  const cat = useIndicatorCatalog();
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState<string>('all');
  const [symbol, setSymbol] = useState<string>('');
  const [tf, setTf] = useState<number>(5);
  const [selectedIds, setSelectedIds] = useState<string[]>(['sma', 'ema', 'macd', 'rsi']);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [computed, setComputed] = useState<IndicatorComputeResponse | null>(null);

  const items: IndicatorSpecItem[] = cat.data?.indicators ?? [];
  const filtered = category === 'all' ? items : items.filter(it => it.category === category);
  const symbols = cat.data?.minute_symbols ?? [];
  const activeSymbol = symbol || symbols[0]?.symbol || '';

  const categoryLabel = (k: string): string =>
    (CATEGORY_KEYS as readonly string[]).includes(k) ? t(`indicators.cat.${k}` as MessageKey) : k;

  const toggleId = (id: string) => {
    setSelectedIds(prev => (prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id].slice(-6)));
  };

  const evaluate = async () => {
    if (!activeSymbol || selectedIds.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const reqs = selectedIds.map(id => {
        if (id === 'sma') return { name: 'sma', params: { length: 50 }, alias: 'sma_50' };
        if (id === 'ema') return { name: 'ema', params: { length: 20 }, alias: 'ema_20' };
        return { name: id, params: {} };
      });
      const res = await apiFetch('/api/indicators/compute', {
        method: 'POST',
        ...jsonBody({ symbol: activeSymbol, timeframe_minutes: tf, limit: 300, indicators: reqs }),
      });
      if (!res.ok) {
        const ref = readRefusal(res.status, await res.json().catch(() => null));
        setError(res.status === 401 ? t('indicators.needKey') : (ref.message ?? `HTTP ${res.status}`));
        return;
      }
      setComputed((await res.json()) as IndicatorComputeResponse);
    } catch (exc) {
      setError(String(exc instanceof Error ? exc.message : exc));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel
      title={t('indicators.title', { count: cat.data?.count ?? '--' })}
      meta={t('indicators.meta')}
      actions={
        <button type="button" className="sf-btn sf-btn-secondary" onClick={() => setOpen(v => !v)}>
          {open ? t('indicators.close') : t('indicators.open')}
        </button>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink-2">
          <Tag tone="up">{t('indicators.badge')}</Tag>
          <span>{cat.data?.distinction ?? t('indicators.defaultDistinction')}</span>
        </div>

        {cat.error && <ErrorNotice>{t('indicators.loadFailed', { error: cat.error })}</ErrorNotice>}

        {open && (
          <div className="space-y-4 border-t border-line pt-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap gap-1.5">
                {CATEGORY_KEYS.map(k => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => setCategory(k)}
                    aria-pressed={category === k}
                    className={`sf-btn sf-btn-sm ${category === k ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                  >
                    {categoryLabel(k)}
                  </button>
                ))}
              </div>

              {symbols.length > 0 && (
                <div className="flex flex-wrap items-center gap-2 text-[13px]">
                  <select className="sf-field min-w-[7rem]" value={activeSymbol} onChange={e => setSymbol(e.target.value)}>
                    {symbols.map(s => (
                      <option key={s.symbol} value={s.symbol}>{s.symbol}</option>
                    ))}
                  </select>
                  <select className="sf-field min-w-[5rem]" value={tf} onChange={e => setTf(Number(e.target.value))}>
                    <option value={1}>1m</option>
                    <option value={5}>5m</option>
                    <option value={15}>15m</option>
                    <option value={60}>1h</option>
                  </select>
                  <button
                    type="button"
                    className="sf-btn sf-btn-action sf-btn-sm"
                    disabled={busy || selectedIds.length === 0}
                    onClick={() => void evaluate()}
                  >
                    {busy ? t('indicators.evaluating') : t('indicators.evaluate', { n: selectedIds.length })}
                  </button>
                </div>
              )}
            </div>

            {error && <ErrorNotice>{error}</ErrorNotice>}

            {computed && (
              <div className="rounded border border-line bg-inset p-3 space-y-2 text-[13px]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink">
                    {t('indicators.resultTitle', { symbol: computed.symbol, tf: computed.timeframe_minutes, bars: computed.bars })}
                  </span>
                  <span className="font-code text-[12px] text-ink-4">{t('indicators.resultHint')}</span>
                </div>
                <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-4">
                  {computed.indicators.map(ind => (
                    <div key={ind.alias} className="rounded border border-line bg-paper p-2">
                      <div className="font-code text-[12px] font-semibold text-ink">{ind.alias} ({ind.tv_name})</div>
                      <div className="mt-1 space-y-0.5 font-code text-[12px] text-ink-2">
                        {Object.entries(ind.latest).map(([outK, outV]) => (
                          <div key={outK} className="flex justify-between gap-2">
                            <span className="text-ink-4">{outK}</span>
                            <span>{outV === null ? '--' : outV.toFixed(4)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="sf-table-scroll max-h-96">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('indicators.col.select')}</th>
                    <th>{t('indicators.col.id')}</th>
                    <th>{t('indicators.col.tv')}</th>
                    <th>{t('indicators.col.category')}</th>
                    <th>{t('indicators.col.params')}</th>
                    <th>{t('indicators.col.outputs')}</th>
                    <th>{t('indicators.col.warmup')}</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map(it => (
                    <tr key={it.id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={selectedIds.includes(it.id)}
                          onChange={() => toggleId(it.id)}
                          aria-label={t('indicators.selectLabel', { id: it.id })}
                        />
                      </td>
                      <td className="font-code font-semibold">{it.id}</td>
                      <td className="font-code text-ink-2">{it.tv_name}</td>
                      <td>{categoryLabel(it.category)}</td>
                      <td className="font-code text-[12px]">
                        {it.params.map(p => `${p.name}=${String(p.default)}`).join(', ') || '--'}
                      </td>
                      <td className="font-code text-[12px]">{it.outputs.map(o => o.name).join(', ')}</td>
                      <td className="font-code text-[12px] text-ink-3">{it.warmup_formula}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </Panel>
  );
};
