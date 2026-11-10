import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react';

import { useI18n } from '../../i18n';
import { PAGE_SIZES, clampPage, pageCount, pageWindow, type PageSize } from '../../utils/paging';

/**
 * A quiet pager row under a list: rows per page (20/50/100), the range shown, first/prev,
 * a page box (Enter or blur jumps), next/last. `page` is 1-based; the caller owns the state.
 */
export const Pager: React.FC<{
  page: number;
  pageSize: PageSize;
  total: number;
  onPage: (page: number) => void;
  onPageSize: (size: PageSize) => void;
}> = ({ page, pageSize, total, onPage, onPageSize }) => {
  const { t } = useI18n();
  const pages = pageCount(total, pageSize);
  const current = clampPage(page, total, pageSize);
  const { from, to } = pageWindow(current, pageSize, total);
  const [input, setInput] = useState(String(current));
  useEffect(() => setInput(String(current)), [current]);

  const jump = () => {
    const p = parseInt(input, 10);
    if (Number.isNaN(p)) {
      setInput(String(current));
      return;
    }
    const next = clampPage(p, total, pageSize);
    setInput(String(next));
    onPage(next);
  };

  return (
    <div className="pt-3 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 text-xs text-ink-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex items-center gap-2">
          <span>{t('pager.perPage')}</span>
          <div className="sf-seg">
            {PAGE_SIZES.map(size => (
              <button
                key={size}
                type="button"
                onClick={() => {
                  onPageSize(size);
                  onPage(1);
                }}
                aria-pressed={pageSize === size}
              >
                {t('pager.size', { n: size })}
              </button>
            ))}
          </div>
        </div>
        <span className="tabular-nums">{t('pager.range', { from, to, total })}</span>
      </div>

      <div className="flex flex-wrap items-center gap-1">
        <button type="button" onClick={() => onPage(1)} disabled={current <= 1} className="sf-btn sf-btn-quiet sf-btn-sm" title={t('pager.first')} aria-label={t('pager.first')}>
          <ChevronsLeft className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
        <button type="button" onClick={() => onPage(current - 1)} disabled={current <= 1} className="sf-btn sf-btn-quiet sf-btn-sm" title={t('pager.prev')} aria-label={t('pager.prev')}>
          <ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
        <div className="flex items-center gap-2 px-1 text-ink-2">
          <span>{t('pager.pageLabel')}</span>
          <input
            type="number"
            min={1}
            max={pages}
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter') jump();
            }}
            onBlur={jump}
            className="sf-field w-16 text-center tabular-nums"
            title={t('pager.inputTitle')}
            aria-label={t('pager.inputTitle')}
          />
          <span>{t('pager.of', { n: pages })}</span>
        </div>
        <button type="button" onClick={() => onPage(current + 1)} disabled={current >= pages} className="sf-btn sf-btn-quiet sf-btn-sm" title={t('pager.next')} aria-label={t('pager.next')}>
          <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
        <button type="button" onClick={() => onPage(pages)} disabled={current >= pages} className="sf-btn sf-btn-quiet sf-btn-sm" title={t('pager.last')} aria-label={t('pager.last')}>
          <ChevronsRight className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
};
