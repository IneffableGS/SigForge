import React, { useState, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol } from '../types';
import { RotateCcw, Search, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react';
import { ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem, ReadoutTone } from './ui/Readout';
import { Tag } from './ui/Tag';
import { isNum } from '../utils/math';
import { backendIntentFor } from '../utils/draftIntent';
import { useI18n } from '../i18n';

interface UniverseScannerViewProps {
  onNavigateToExecution?: () => void;
}

// Only the timeframes the backend scan accepts (bridge_pipeline._TIMEFRAME_MINUTES stops at 1d);
// 1w / 1M were offered before and always came back 422 INVALID_TIMEFRAME.
const SCAN_TIMEFRAMES = ['15m', '1h', '4h', '1d'] as const;
type ScanTimeframe = (typeof SCAN_TIMEFRAMES)[number];

/** Direction colour for a signed value; missing stays neutral (DESIGN.md: The Neutral Absence Rule). */
const signTone = (v: number | null | undefined) =>
  typeof v !== 'number' || !Number.isFinite(v) ? 'text-ink-4' : v > 0 ? 'text-up' : v < 0 ? 'text-down' : 'text-ink';
const readoutTone = (v: number | null | undefined): ReadoutTone | undefined =>
  typeof v !== 'number' || !Number.isFinite(v) ? 'muted' : v > 0 ? 'up' : v < 0 ? 'down' : undefined;

export const UniverseScannerView: React.FC<UniverseScannerViewProps> = ({
  onNavigateToExecution,
}) => {
  const {
    universeScanResults,
    isScanningUniverse,
    universeScanProgress,
    universeScanTimestamp,
    universeScanReport,
    runUniverseScan,
    selectedSymbol,
    setSelectedSymbol,
    runAnalysis,
    setLatestAnalysis,
    setShowPipelineModal,
    generateTradeIntent,
    lastDraftBlock,
  } = useSigForge();

  const { t, formatTime } = useI18n();
  const [searchQuery, setSearchQuery] = useState('');
  const [filterDirection, setFilterDirection] = useState<'ALL' | 'DIRECTIONAL' | 'LONG' | 'SHORT' | 'HOLD'>('ALL');
  const [selectedTimeframe, setSelectedTimeframe] = useState<ScanTimeframe>('1h');
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [pageInput, setPageInput] = useState<string>('1');
  // Set when a row's draft was refused; the reason comes from the execution desk.
  const [draftRefusedFor, setDraftRefusedFor] = useState<string | null>(null);

  // Auto-run scan on initial mount if no results yet
  useEffect(() => {
    if (!universeScanResults || universeScanResults.length === 0) {
      runUniverseScan(selectedTimeframe);
    }
  }, []);

  const handleTimeframeChange = (tf: ScanTimeframe) => {
    setSelectedTimeframe(tf);
    setCurrentPage(1);
    runUniverseScan(tf);
  };

  const results = universeScanResults || [];

  // Filter results
  const filteredResults = results.filter(item => {
    const sym = item.symbol.toUpperCase();
    if (searchQuery && !sym.includes(searchQuery.toUpperCase().trim())) {
      return false;
    }
    if (filterDirection === 'DIRECTIONAL') {
      return item.consensusDirection !== 'HOLD';
    }
    if (filterDirection === 'LONG') {
      return item.consensusDirection === 'BUY' || item.consensusDirection === 'STRONG_BUY';
    }
    if (filterDirection === 'SHORT') {
      return item.consensusDirection === 'SELL' || item.consensusDirection === 'STRONG_SELL';
    }
    if (filterDirection === 'HOLD') {
      return item.consensusDirection === 'HOLD';
    }
    return true;
  });

  // KPI calculations
  // Average only over rows where the backend supplied a gross edge (null = unknown, not 0).
  const edgeRows = results.filter(r => isNum(r.grossEdgeBps));
  // Top gross edge = the best row that has one; a row without an edge is never shown as "top edge".
  const topResult = edgeRows.reduce<any>((best, r) => (!best || r.grossEdgeBps > best.grossEdgeBps ? r : best), null);
  // No row carries a measured edge: the order then comes from the backend's fallback keys, not from edge.
  const rankedWithoutEdge = results.length > 0 && edgeRows.length === 0;
  const avgEdge: number | null = edgeRows.length > 0
    ? edgeRows.reduce((acc, r) => acc + r.grossEdgeBps, 0) / edgeRows.length
    : null;
  const fmtSigned = (v: unknown, digits: number, suffix: string) =>
    isNum(v) ? `${v >= 0 ? '+' : ''}${digits >= 0 ? v.toFixed(digits) : v}${suffix}` : '--';
  const directionalCount = results.filter(r => r.consensusDirection !== 'HOLD').length;
  // Per-symbol failures of the last scan, grouped by the backend's own reason (verbatim).
  const failureGroups = Object.entries(
    (universeScanReport?.errors ?? []).reduce<Record<string, string[]>>((acc, e) => {
      (acc[e.error] ??= []).push(e.symbol);
      return acc;
    }, {}),
  );
  const scanFailed = !!universeScanReport && (universeScanReport.failure !== null || failureGroups.length > 0);

  // Pagination calculations
  const totalPages = Math.max(1, Math.ceil(filteredResults.length / pageSize));
  const validCurrentPage = Math.min(Math.max(1, currentPage), totalPages);
  const startIndex = (validCurrentPage - 1) * pageSize;
  const paginatedResults = filteredResults.slice(startIndex, startIndex + pageSize);

  useEffect(() => {
    setPageInput(String(validCurrentPage));
  }, [validCurrentPage]);

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('scanner.title')}
        lede={t('scanner.subtitle')}
        actions={
          <div className="sf-seg">
            {SCAN_TIMEFRAMES.map(tf => (
              <button
                key={tf}
                type="button"
                onClick={() => handleTimeframeChange(tf)}
                disabled={isScanningUniverse}
                aria-pressed={selectedTimeframe === tf}
                title={t('scanner.tfTitle', { tf })}
              >
                {tf}
              </button>
            ))}
          </div>
        }
      >
        <Readout
          label={t('scanner.title')}
          action={
            <button
              type="button"
              onClick={() => runUniverseScan(selectedTimeframe)}
              disabled={isScanningUniverse}
              className="sf-btn sf-btn-primary"
            >
              <RotateCcw className={`w-3.5 h-3.5 ${isScanningUniverse ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{isScanningUniverse ? (universeScanProgress ? t('scanner.progress', { done: universeScanProgress.done, total: universeScanProgress.total }) : t('scanner.scanning')) : t('scanner.scan')}</span>
            </button>
          }
        >
          <ReadoutItem
            lead
            label={t('scanner.kpi.top')}
            value={topResult ? fmtSigned(topResult.grossEdgeBps, -1, ' bps') : '--'}
            tone={readoutTone(topResult?.grossEdgeBps)}
            note={
              topResult
                ? t('scanner.kpi.topDetail', {
                    symbol: topResult.symbol,
                    profit: isNum(topResult.estimatedProfitUsdt) ? `$${topResult.estimatedProfitUsdt} USDT` : '--',
                  })
                : results.length > 0
                ? t('scanner.kpi.noEdgeRows')
                : t('scanner.kpi.noData')
            }
          />
          <ReadoutItem
            label={t('scanner.kpi.avg')}
            value={fmtSigned(avgEdge, 1, ' bps')}
            tone={readoutTone(avgEdge)}
            note={t('scanner.kpi.avgDetail', { n: edgeRows.length, total: results.length })}
          />
          <ReadoutItem
            label={t('scanner.kpi.directional')}
            value={t('scanner.kpi.pairs', { n: directionalCount })}
            note={t('scanner.kpi.nonHold')}
          />
          <ReadoutItem
            label={t('scanner.kpi.universe')}
            value={
              universeScanReport && isNum(universeScanReport.requested)
                ? t('scanner.kpi.symbolsOf', { n: results.length, total: universeScanReport.requested })
                : t('scanner.kpi.symbols', { n: results.length })
            }
            note={universeScanTimestamp ? formatTime(universeScanTimestamp) : t('scanner.kpi.ready')}
          />
        </Readout>
      </ScreenHead>

      {/* Rows exist but none has a measured gross edge: say what the order is actually based on */}
      {!isScanningUniverse && rankedWithoutEdge && (
        <p role="status" className="sf-notice" data-tone="warn">
          {t('scanner.noEdge')}
        </p>
      )}

      {/* What the last scan did: the backend's own failure reasons, so an empty table is never silent */}
      {draftRefusedFor && lastDraftBlock && (
        <div className="sf-notice flex flex-wrap items-center justify-between gap-3" data-tone="warn">
          <span className="min-w-0 break-words">{t('scanner.draftRefused', { symbol: draftRefusedFor, reason: lastDraftBlock })}</span>
          <button type="button" onClick={() => setDraftRefusedFor(null)} className="sf-btn sf-btn-quiet sf-btn-sm">
            {t('scanner.dismiss')}
          </button>
        </div>
      )}
      {!isScanningUniverse && universeScanReport && scanFailed && (
        <div role="status" className="sf-notice space-y-2" data-tone="warn">
          <p className="font-semibold text-warn">
            {universeScanReport.failure !== null
              ? t('scanner.report.failed')
              : t('scanner.report.partial', {
                  failed: universeScanReport.errors.length,
                  requested: universeScanReport.requested,
                  tf: universeScanReport.timeframe,
                })}
          </p>
          {universeScanReport.failure !== null && (
            <code className="block font-code text-[12px] text-ink-2 break-all">{universeScanReport.failure}</code>
          )}
          {failureGroups.map(([reason, symbols]) => (
            <div key={reason} className="space-y-0.5">
              <code className="block font-code text-[12px] text-ink break-all">{reason}</code>
              <span className="block text-[12px] text-ink-3 break-words">{t('scanner.report.symbols', { list: symbols.join(', ') })}</span>
            </div>
          ))}
          {universeScanReport.timedOut && <p className="text-[12px] text-ink-3">{t('scanner.report.timedOut')}</p>}
        </div>
      )}

      <section className="sf-panel space-y-4">
        {/* Filter and Search Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="sf-seg">
            {[
              { id: 'ALL', label: t('scanner.filter.all') },
              { id: 'DIRECTIONAL', label: t('scanner.filter.directional') },
              { id: 'LONG', label: t('scanner.filter.long') },
              { id: 'SHORT', label: t('scanner.filter.short') },
              { id: 'HOLD', label: t('scanner.filter.hold') },
            ].map(f => (
              <button
                key={f.id}
                type="button"
                onClick={() => {
                  setFilterDirection(f.id as any);
                  setCurrentPage(1);
                }}
                aria-pressed={filterDirection === f.id}
              >
                {f.label}
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 text-ink-3 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
            <input
              type="text"
              value={searchQuery}
              onChange={e => {
                setSearchQuery(e.target.value);
                setCurrentPage(1);
              }}
              placeholder={t('scanner.filter.placeholder')}
              aria-label={t('scanner.filter.placeholder')}
              className="sf-field w-full pl-9"
            />
          </div>
        </div>

        {/* Main Leaderboard Table */}
        <div>
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th className="num">{t('scanner.col.rank')}</th>
                  <th>{t('scanner.col.symbol')}</th>
                  <th className="num">{t('scanner.col.grossEdge')}</th>
                  <th className="num">{t('scanner.col.profit')}</th>
                  <th>{t('scanner.col.direction')}</th>
                  <th>{t('scanner.col.regime')}</th>
                  <th className="num">{t('scanner.col.score')}</th>
                  <th className="num">{t('scanner.col.lev')}</th>
                  <th className="num">{t('scanner.col.actions')}</th>
                </tr>
              </thead>
              <tbody>
                {filteredResults.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="sf-empty">
                      {isScanningUniverse
                        ? t('scanner.scanningAll')
                        : results.length === 0 && scanFailed
                        ? t('scanner.noResults')
                        : t('scanner.noMatch')}
                    </td>
                  </tr>
                ) : (
                  paginatedResults.map((item, idx) => {
                    const slashSym = item.symbol.endsWith('USDT')
                      ? (`${item.symbol.replace('USDT', '')}/USDT` as MarketSymbol)
                      : (item.symbol as MarketSymbol);
                    const isCurrent = selectedSymbol === slashSym;
                    const rankNumber = startIndex + idx + 1;

                    return (
                      <tr key={item.symbol} data-current={isCurrent ? '' : undefined}>
                        {/* Rank */}
                        <td className="num text-ink-3 tabular-nums">#{rankNumber}</td>

                        {/* Symbol */}
                        <td>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-semibold text-ink">{slashSym}</span>
                            {isCurrent && <Tag tone="tide">{t('scanner.active')}</Tag>}
                          </div>
                          <div className="text-[12px] text-ink-3 tabular-nums">
                            {isNum(item.indicators?.currentPrice) ? `$${item.indicators.currentPrice.toLocaleString('en-US')}` : '--'}
                          </div>
                        </td>

                        {/* Gross Edge (Sorted Descending) */}
                        <td className="num">
                          <div className={`font-semibold tabular-nums ${signTone(item.grossEdgeBps)}`}>
                            {fmtSigned(item.grossEdgeBps, -1, ' bps')}
                          </div>
                          <div className="text-[12px] text-ink-3 tabular-nums">
                            {isNum(item.grossEdgePct) ? `(${fmtSigned(item.grossEdgePct, -1, '%')})` : ''}
                          </div>
                        </td>

                        {/* Estimated Profit */}
                        <td className="num">
                          <div className="font-semibold text-ink tabular-nums">
                            {isNum(item.estimatedProfitUsdt) ? `$${item.estimatedProfitUsdt} USDT` : '--'}
                          </div>
                          <div className="text-[12px] text-ink-4">{t('scanner.perSize')}</div>
                        </td>

                        {/* Consensus Direction */}
                        <td>
                          <Tag
                            tone={
                              item.consensusDirection === 'STRONG_BUY' || item.consensusDirection === 'BUY'
                                ? 'up'
                                : item.consensusDirection === 'STRONG_SELL' || item.consensusDirection === 'SELL'
                                ? 'down'
                                : 'neutral'
                            }
                          >
                            {item.consensusDirection ?? '--'}
                          </Tag>
                        </td>

                        {/* Market Regime */}
                        <td>
                          <span className="text-xs text-ink-2 font-medium block max-w-[160px] truncate">
                            {typeof item.regime === 'string' ? item.regime.replace(/_/g, ' ') : '--'}
                          </span>
                          <div className="text-[12px] text-ink-4 truncate max-w-[180px]">{item.regimeExplanation}</div>
                        </td>

                        {/* Score / Conviction */}
                        <td className="num">
                          <div className="font-semibold text-ink tabular-nums">
                            {isNum(item.consensusScore) ? (item.consensusScore > 0 ? `+${item.consensusScore}` : item.consensusScore) : '--'}
                          </div>
                          <div className="text-[12px] text-ink-3">
                            {t('scanner.conviction', { pct: isNum(item.confidence) ? `${(item.confidence * 100).toFixed(0)}%` : '--' })}
                          </div>
                        </td>

                        {/* Recommended Leverage */}
                        <td className="num font-semibold text-ink tabular-nums">
                          {item.executionIntent?.recommendedLeverage ? `${item.executionIntent.recommendedLeverage}x` : '--'}
                        </td>

                        {/* Actions */}
                        <td className="num whitespace-nowrap">
                          <div className="inline-flex items-center gap-1">
                            {/* Select Symbol without triggering analysis */}
                            <button
                              type="button"
                              onClick={() => setSelectedSymbol(slashSym)}
                              className="sf-btn sf-btn-quiet sf-btn-sm"
                              aria-pressed={isCurrent}
                              title={t('scanner.selectTitle')}
                            >
                              {isCurrent ? t('scanner.selected') : t('scanner.select')}
                            </button>

                            {/* Inspect analysis-pipeline breakdown in modal (Inspects scanned result without re-running) */}
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedSymbol(slashSym);
                                setLatestAnalysis(item);
                                setShowPipelineModal(true);
                              }}
                              className="sf-btn sf-btn-secondary sf-btn-sm"
                              title={t('scanner.inspectTitle')}
                            >
                              {t('scanner.inspect')}
                            </button>

                            {/* Trade in OMS */}
                            <button
                              type="button"
                              onClick={() => {
                                // Only the row's backend execution intent gives a direction; HOLD drafts nothing.
                                const backend = backendIntentFor(item, slashSym);
                                if (!backend) return;
                                setSelectedSymbol(slashSym);
                                // The row's symbol is passed explicitly: the symbol switch above lands after this call.
                                const drafted = generateTradeIntent(backend.side, { symbol: slashSym, backend });
                                if (!drafted) {
                                  setDraftRefusedFor(slashSym);
                                  return;
                                }
                                setDraftRefusedFor(null);
                                if (onNavigateToExecution) {
                                  onNavigateToExecution();
                                }
                              }}
                              disabled={!backendIntentFor(item, slashSym)}
                              className="sf-btn sf-btn-action sf-btn-sm"
                              title={t('scanner.tradeTitle')}
                            >
                              {t('scanner.trade')}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination Controls: a quiet row */}
          <div className="pt-3 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 text-xs text-ink-3">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <div className="flex items-center gap-2">
                <span>{t('scanner.page.perPage')}</span>
                <div className="sf-seg">
                  {([10, 50, 100] as const).map(size => (
                    <button
                      key={size}
                      type="button"
                      onClick={() => {
                        setPageSize(size);
                        setCurrentPage(1);
                      }}
                      aria-pressed={pageSize === size}
                    >
                      {t('scanner.page.size', { n: size })}
                    </button>
                  ))}
                </div>
              </div>

              <span className="tabular-nums">
                {t('scanner.page.range', {
                  from: filteredResults.length === 0 ? 0 : startIndex + 1,
                  to: Math.min(startIndex + pageSize, filteredResults.length),
                  total: filteredResults.length,
                })}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-1">
              <button
                type="button"
                onClick={() => setCurrentPage(1)}
                disabled={validCurrentPage <= 1}
                className="sf-btn sf-btn-quiet sf-btn-sm"
                title={t('scanner.page.first')}
                aria-label={t('scanner.page.first')}
              >
                <ChevronsLeft className="w-3.5 h-3.5" aria-hidden="true" />
              </button>

              <button
                type="button"
                onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))}
                disabled={validCurrentPage <= 1}
                className="sf-btn sf-btn-quiet sf-btn-sm"
                title={t('scanner.page.prev')}
                aria-label={t('scanner.page.prev')}
              >
                <ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
              </button>

              <div className="flex items-center gap-2 px-1 text-ink-2">
                <span>{t('scanner.page.pageLabel')}</span>
                <input
                  type="number"
                  min={1}
                  max={totalPages}
                  value={pageInput}
                  onChange={e => setPageInput(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === 'Enter') {
                      const p = parseInt(pageInput, 10);
                      if (!isNaN(p)) {
                        const clamped = Math.max(1, Math.min(totalPages, p));
                        setCurrentPage(clamped);
                        setPageInput(String(clamped));
                      }
                    }
                  }}
                  onBlur={() => {
                    const p = parseInt(pageInput, 10);
                    if (!isNaN(p)) {
                      const clamped = Math.max(1, Math.min(totalPages, p));
                      setCurrentPage(clamped);
                      setPageInput(String(clamped));
                    } else {
                      setPageInput(String(validCurrentPage));
                    }
                  }}
                  className="sf-field w-16 text-center tabular-nums"
                  title={t('scanner.page.inputTitle')}
                  aria-label={t('scanner.page.inputTitle')}
                />
                <span>{t('scanner.page.of', { n: totalPages })}</span>
              </div>

              <button
                type="button"
                onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))}
                disabled={validCurrentPage >= totalPages}
                className="sf-btn sf-btn-quiet sf-btn-sm"
                title={t('scanner.page.next')}
                aria-label={t('scanner.page.next')}
              >
                <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
              </button>

              <button
                type="button"
                onClick={() => setCurrentPage(totalPages)}
                disabled={validCurrentPage >= totalPages}
                className="sf-btn sf-btn-quiet sf-btn-sm"
                title={t('scanner.page.last')}
                aria-label={t('scanner.page.last')}
              >
                <ChevronsRight className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
};
