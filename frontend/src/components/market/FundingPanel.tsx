import React, { useEffect, useMemo, useState } from 'react';
import { Search } from 'lucide-react';

import { useI18n } from '../../i18n';
import type { Resource } from '../../hooks/useMarketData';
import { formatCountdown } from '../../utils/math';
import { sortFunding, type FundingRow, type FundingSort } from '../../utils/marketOverview';
import { pageSlice, type PageSize } from '../../utils/paging';
import { Pager } from '../ui/Pager';
import { Panel } from '../ui/Panel';
import { BlockStatus } from './BlockStatus';

const ratePct = (r: number) => `${r > 0 ? '+' : ''}${(r * 100).toFixed(4)}%`;
const tone = (r: number) => (r > 0 ? 'text-up' : r < 0 ? 'text-down' : 'text-ink-3');

/** Every live Binance USDT perpetual's current funding, sortable and searchable, 20/50/100 per page. */
export const FundingPanel: React.FC<{ res: Resource<FundingRow[]>; onSelectSymbol?: (symbol: string) => void }> = ({ res, onSelectSymbol }) => {
  const { t } = useI18n();
  const [sort, setSort] = useState<FundingSort>('high');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<PageSize>(20);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => setPage(1), [sort, query]);
  const rows = useMemo(() => sortFunding(res.data ?? [], sort, query), [res.data, sort, query]);

  return (
    <Panel
      title={t('market.funding.title')}
      meta={t('market.funding.meta', { n: res.data?.length ?? 0 })}
      actions={
        <div className="sf-seg">
          {(['high', 'low', 'abs'] as const).map(k => (
            <button key={k} type="button" onClick={() => setSort(k)} aria-pressed={sort === k}>
              {t(`market.funding.sort.${k}`)}
            </button>
          ))}
        </div>
      }
    >
      <BlockStatus res={res} />
      <div className="relative w-full sm:w-64 mb-3">
        <Search className="w-3.5 h-3.5 text-ink-4 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
        <input value={query} onChange={e => setQuery(e.target.value)} placeholder={t('market.funding.search')} aria-label={t('market.funding.search')} className="sf-field w-full pl-9" />
      </div>
      <div className="sf-table-scroll">
        <table className="sf-table">
          <thead>
            <tr>
              <th>{t('market.funding.col.symbol')}</th>
              <th className="num">{t('market.funding.col.rate')}</th>
              <th className="num">{t('market.funding.col.interval')}</th>
              <th className="num">{t('market.funding.col.annual')}</th>
              <th className="num">{t('market.funding.col.next')}</th>
            </tr>
          </thead>
          <tbody>
            {pageSlice(rows, page, pageSize).map(r => (
              <tr
                key={r.symbol}
                onClick={onSelectSymbol ? () => onSelectSymbol(r.symbol) : undefined}
                className={onSelectSymbol ? 'cursor-pointer hover:bg-hover' : undefined}
              >
                <td className="font-code text-[12px] text-ink">
                  {onSelectSymbol ? (
                    <button
                      type="button"
                      onClick={e => {
                        e.stopPropagation();
                        onSelectSymbol(r.symbol);
                      }}
                      className="font-code text-[12px] text-ink hover:text-tide text-left"
                    >
                      {r.symbol}
                    </button>
                  ) : (
                    r.symbol
                  )}
                </td>
                <td className={`num tabular-nums ${tone(r.rate)}`}>{ratePct(r.rate)}</td>
                <td className="num tabular-nums text-ink-3">{r.intervalHours ? t('market.funding.hours', { n: r.intervalHours }) : '--'}</td>
                <td className={`num tabular-nums ${tone(r.rate)}`}>{r.annualizedPct === null ? '--' : `${r.annualizedPct > 0 ? '+' : ''}${r.annualizedPct.toFixed(2)}%`}</td>
                <td className="num tabular-nums text-ink-3">{formatCountdown(r.nextFundingTime, now)}</td>
              </tr>
            ))}
            {!rows.length && !res.loading && (
              <tr>
                <td colSpan={5} className="sf-empty">{t('market.funding.empty')}</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {rows.length > 0 && <Pager page={page} pageSize={pageSize} total={rows.length} onPage={setPage} onPageSize={setPageSize} />}
    </Panel>
  );
};
