import React, { useState, useEffect } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { MarketSymbol } from '../types';
import {
  TrendingUp,
  RotateCcw,
  Search,
  ArrowRight,
  Zap,
  Filter,
  Layers,
  ShieldCheck,
  Award,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  ExternalLink,
  Flame,
  BarChart2,
  DollarSign,
} from 'lucide-react';
import { isNum } from '../utils/math';
import { backendIntentFor } from '../utils/draftIntent';
import { useI18n } from '../i18n';

interface UniverseScannerViewProps {
  onNavigateToExecution?: () => void;
}

/** Direction colour for a signed value; missing stays neutral (DESIGN.md: The Neutral Absence Rule). */
const signTone = (v: number | null | undefined) =>
  typeof v !== 'number' || !Number.isFinite(v) ? 'text-slate-500' : v > 0 ? 'text-emerald-400' : v < 0 ? 'text-rose-400' : 'text-slate-200';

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
  const [selectedTimeframe, setSelectedTimeframe] = useState<'15m' | '1h' | '4h' | '1d' | '1w' | '1M'>('1h');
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

  const handleTimeframeChange = (tf: '15m' | '1h' | '4h' | '1d' | '1w' | '1M') => {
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
  const topResult = results[0];
  // Average only over rows where the backend supplied a gross edge (null = unknown, not 0).
  const edgeRows = results.filter(r => isNum(r.grossEdgeBps));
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
    <div className="space-y-6">
      {/* Top Banner & Control Bar */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-slate-100 flex items-center justify-center text-slate-950 shadow-md">
              <TrendingUp className="w-5 h-5 text-slate-950" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-lg font-black text-slate-100">
                  {t('scanner.title')}
                </h2>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                {t('scanner.subtitle')}
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-3">
            {/* Timeframe Selector */}
            <div className="flex items-center bg-slate-900 border border-slate-800 rounded-lg p-1 text-xs font-mono">
              {[
                { id: '15m', label: '15m' },
                { id: '1h', label: '1h' },
                { id: '4h', label: '4h' },
                { id: '1d', label: '1d' },
                { id: '1w', label: '1w' },
                { id: '1M', label: t('scanner.month') },
              ].map(tf => (
                <button
                  key={tf.id}
                  onClick={() => handleTimeframeChange(tf.id as any)}
                  disabled={isScanningUniverse}
                  className={`px-2 py-1 rounded font-bold transition-all disabled:opacity-50 disabled:cursor-not-allowed ${
                    selectedTimeframe === tf.id
                      ? 'bg-cyan-600 text-slate-950 shadow'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                  title={t('scanner.tfTitle', { tf: tf.label })}
                >
                  {tf.label}
                </button>
              ))}
            </div>

            {/* Run Full Universe Scan Button */}
            <button
              onClick={() => runUniverseScan(selectedTimeframe)}
              disabled={isScanningUniverse}
              className={`flex items-center space-x-2 px-4 py-2 rounded-lg text-xs font-bold transition-all shadow-md ${
                isScanningUniverse
                  ? 'bg-slate-800 text-slate-400 cursor-not-allowed'
                  : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950'
              }`}
            >
              <RotateCcw className={`w-3.5 h-3.5 ${isScanningUniverse ? 'animate-spin' : ''}`} />
              <span>{isScanningUniverse ? (universeScanProgress ? t('scanner.progress', { done: universeScanProgress.done, total: universeScanProgress.total }) : t('scanner.scanning')) : t('scanner.scan')}</span>
            </button>
          </div>
        </div>

        {/* 4 Summary KPIs */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-4 text-xs">
          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400 font-mono flex items-center justify-between">
              <span>{t('scanner.kpi.top')}</span>
              <Award className="w-3.5 h-3.5 text-amber-400" />
            </div>
            <div className={`text-lg font-black font-mono mt-0.5 ${signTone(topResult?.grossEdgeBps)}`}>
              {topResult ? fmtSigned(topResult.grossEdgeBps, -1, ' bps') : '--'}
            </div>
            <div className="text-[11px] text-slate-400 mt-1 truncate">
              {topResult
                ? t('scanner.kpi.topDetail', {
                    symbol: topResult.symbol,
                    profit: isNum(topResult.estimatedProfitUsdt) ? `$${topResult.estimatedProfitUsdt} USDT` : '--',
                  })
                : t('scanner.kpi.noData')}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400 font-mono">{t('scanner.kpi.avg')}</div>
            <div className={`text-lg font-black font-mono mt-0.5 ${signTone(avgEdge)}`}>
              {fmtSigned(avgEdge, 1, ' bps')}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('scanner.kpi.avgDetail', { n: edgeRows.length, total: results.length })}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400 font-mono">{t('scanner.kpi.directional')}</div>
            <div className="text-lg font-black font-mono text-slate-100 mt-0.5">
              {t('scanner.kpi.pairs', { n: directionalCount })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('scanner.kpi.nonHold')}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400 font-mono">{t('scanner.kpi.universe')}</div>
            <div className="text-lg font-black font-mono text-slate-200 mt-0.5">
              {universeScanReport && isNum(universeScanReport.requested)
                ? t('scanner.kpi.symbolsOf', { n: results.length, total: universeScanReport.requested })
                : t('scanner.kpi.symbols', { n: results.length })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1 truncate font-mono">
              {universeScanTimestamp ? formatTime(universeScanTimestamp) : t('scanner.kpi.ready')}
            </div>
          </div>
        </div>

        {/* What the last scan did: the backend's own failure reasons, so an empty table is never silent */}
        {draftRefusedFor && lastDraftBlock && (
          <div className="mb-3 p-3 rounded-lg border border-amber-800 bg-amber-950/40 text-xs font-mono text-amber-200 flex items-center justify-between gap-3">
            <span>{t('scanner.draftRefused', { symbol: draftRefusedFor, reason: lastDraftBlock })}</span>
            <button type="button" onClick={() => setDraftRefusedFor(null)} className="text-[11px] text-amber-300 underline">
              {t('scanner.dismiss')}
            </button>
          </div>
        )}
        {!isScanningUniverse && universeScanReport && scanFailed && (
          <div role="status" className="mt-4 p-3 rounded-lg border border-amber-800 bg-surface text-xs space-y-2">
            <div className="flex items-center gap-1.5 font-bold text-warn">
              <Flame className="w-3.5 h-3.5" aria-hidden="true" />
              <span>
                {universeScanReport.failure !== null
                  ? t('scanner.report.failed')
                  : t('scanner.report.partial', {
                      failed: universeScanReport.errors.length,
                      requested: universeScanReport.requested,
                      tf: universeScanReport.timeframe,
                    })}
              </span>
            </div>
            {universeScanReport.failure !== null && (
              <code className="block font-code text-[11px] text-slate-300 break-all">{universeScanReport.failure}</code>
            )}
            {failureGroups.map(([reason, symbols]) => (
              <div key={reason} className="space-y-0.5">
                <code className="block font-code text-[11px] text-slate-200 break-all">{reason}</code>
                <span className="block text-[11px] text-slate-400">{t('scanner.report.symbols', { list: symbols.join(', ') })}</span>
              </div>
            ))}
            {universeScanReport.timedOut && <p className="text-[11px] text-slate-400">{t('scanner.report.timedOut')}</p>}
          </div>
        )}
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center space-x-1.5 overflow-x-auto">
          {[
            { id: 'ALL', label: t('scanner.filter.all') },
            { id: 'DIRECTIONAL', label: t('scanner.filter.directional') },
            { id: 'LONG', label: t('scanner.filter.long') },
            { id: 'SHORT', label: t('scanner.filter.short') },
            { id: 'HOLD', label: t('scanner.filter.hold') },
          ].map(f => (
            <button
              key={f.id}
              onClick={() => {
                setFilterDirection(f.id as any);
                setCurrentPage(1);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-mono font-bold transition-all border ${
                filterDirection === f.id
                  ? 'bg-cyan-950 text-cyan-300 border-cyan-800 shadow-sm'
                  : 'bg-slate-900/60 text-slate-400 hover:text-slate-200 border-slate-800'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="relative w-64">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQuery}
            onChange={e => {
              setSearchQuery(e.target.value);
              setCurrentPage(1);
            }}
            placeholder={t('scanner.filter.placeholder')}
            className="w-full pl-9 pr-3 py-1.5 bg-slate-900 border border-slate-800 rounded-lg text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
          />
        </div>
      </div>

      {/* Main Leaderboard Table */}
      <div className="bg-surface border border-slate-800 rounded-xl overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead>
              <tr className="bg-slate-900/90 text-slate-400 text-[11px] border-b border-slate-800">
                <th className="py-3 px-4 text-center w-14">{t('scanner.col.rank')}</th>
                <th className="py-3 px-4">{t('scanner.col.symbol')}</th>
                <th className="py-3 px-4 text-right">{t('scanner.col.grossEdge')}</th>
                <th className="py-3 px-4 text-right">{t('scanner.col.profit')}</th>
                <th className="py-3 px-4 text-center">{t('scanner.col.direction')}</th>
                <th className="py-3 px-4">{t('scanner.col.regime')}</th>
                <th className="py-3 px-4 text-right">{t('scanner.col.score')}</th>
                <th className="py-3 px-4 text-center">{t('scanner.col.lev')}</th>
                <th className="py-3 px-4 text-right">{t('scanner.col.actions')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredResults.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-12 text-center text-slate-500 font-mono">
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
                  const isTop3 = rankNumber <= 3;

                  return (
                    <tr
                      key={item.symbol}
                      className={`hover:bg-slate-900/60 transition-colors ${
                        isCurrent ? 'bg-cyan-950/20' : ''
                      }`}
                    >
                      {/* Rank */}
                      <td className="py-3 px-4 text-center font-bold">
                        <span
                          className={`inline-flex items-center justify-center w-6 h-6 rounded-md text-[11px] ${
                            rankNumber === 1
                              ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40 font-black'
                              : rankNumber === 2
                              ? 'bg-slate-400/20 text-slate-300 border border-slate-400/40 font-black'
                              : rankNumber === 3
                              ? 'bg-amber-800/20 text-amber-600 border border-amber-800/40 font-black'
                              : 'text-slate-500'
                          }`}
                        >
                          #{rankNumber}
                        </span>
                      </td>

                      {/* Symbol */}
                      <td className="py-3 px-4">
                        <div className="flex items-center space-x-2">
                          <span className="font-extrabold text-slate-100 text-sm">
                            {slashSym}
                          </span>
                          {isCurrent && (
                            <span className="px-1.5 py-0.5 rounded text-[11px] font-bold bg-cyan-950 text-cyan-400 border border-cyan-800">
                              {t('scanner.active')}
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          {isNum(item.indicators?.currentPrice) ? `$${item.indicators.currentPrice.toLocaleString('en-US')}` : '--'}
                        </div>
                      </td>

                      {/* Gross Edge (Sorted Descending) */}
                      <td className="py-3 px-4 text-right">
                        <div className="inline-block px-2.5 py-1 rounded-lg bg-cyan-950/60 border border-cyan-700/60 text-cyan-300 font-black text-sm shadow-sm">
                          {fmtSigned(item.grossEdgeBps, -1, ' bps')}
                        </div>
                        <div className="text-[11px] text-cyan-400/80 font-bold mt-0.5">
                          {isNum(item.grossEdgePct) ? `(${fmtSigned(item.grossEdgePct, -1, '%')})` : ''}
                        </div>
                      </td>

                      {/* Estimated Profit */}
                      <td className="py-3 px-4 text-right">
                        <div className="font-extrabold text-slate-200 text-sm">
                          {isNum(item.estimatedProfitUsdt) ? `$${item.estimatedProfitUsdt} USDT` : '--'}
                        </div>
                        <div className="text-[11px] text-slate-500">
                          {t('scanner.perSize')}
                        </div>
                      </td>

                      {/* Consensus Direction */}
                      <td className="py-3 px-4 text-center">
                        <span
                          className={`px-2.5 py-1 rounded-md text-[11px] font-bold inline-block border ${
                            item.consensusDirection === 'STRONG_BUY' || item.consensusDirection === 'BUY'
                              ? 'bg-emerald-950/80 text-emerald-400 border-emerald-800'
                              : item.consensusDirection === 'STRONG_SELL' || item.consensusDirection === 'SELL'
                              ? 'bg-rose-950/80 text-rose-400 border-rose-800'
                              : 'bg-slate-900 text-slate-300 border-slate-800'
                          }`}
                        >
                          {item.consensusDirection ?? '--'}
                        </span>
                      </td>

                      {/* Market Regime */}
                      <td className="py-3 px-4">
                        <span className="text-[11px] text-slate-300 font-semibold uppercase truncate block max-w-[160px]">
                          {typeof item.regime === 'string' ? item.regime.replace(/_/g, ' ') : '--'}
                        </span>
                        <div className="text-[11px] text-slate-500 truncate max-w-[180px]">
                          {item.regimeExplanation}
                        </div>
                      </td>

                      {/* Score / Conviction */}
                      <td className="py-3 px-4 text-right">
                        <div className="font-bold text-slate-200">
                          {isNum(item.consensusScore) ? (item.consensusScore > 0 ? `+${item.consensusScore}` : item.consensusScore) : '--'}
                        </div>
                        <div className="text-[11px] text-cyan-400">
                          {t('scanner.conviction', { pct: isNum(item.confidence) ? `${(item.confidence * 100).toFixed(0)}%` : '--' })}
                        </div>
                      </td>

                      {/* Recommended Leverage */}
                      <td className="py-3 px-4 text-center">
                        <span className="px-2 py-0.5 rounded text-xs font-black font-mono bg-indigo-950 text-indigo-300 border border-indigo-800">
                          {item.executionIntent?.recommendedLeverage ? `${item.executionIntent.recommendedLeverage}x` : '--'}
                        </span>
                      </td>

                      {/* Actions */}
                      <td className="py-3 px-4 text-right space-x-1.5 whitespace-nowrap">
                        {/* Select Symbol without triggering analysis */}
                        <button
                          onClick={() => setSelectedSymbol(slashSym)}
                          className={`px-2.5 py-1 rounded text-xs font-bold transition-all border ${
                            isCurrent
                              ? 'bg-cyan-950 text-cyan-300 border-cyan-700 cursor-default'
                              : 'bg-slate-800 hover:bg-slate-700 text-slate-300 border-slate-700'
                          }`}
                          title={t('scanner.selectTitle')}
                        >
                          {isCurrent ? t('scanner.selected') : t('scanner.select')}
                        </button>

                        {/* Inspect analysis-pipeline breakdown in modal (Inspects scanned result without re-running) */}
                        <button
                          onClick={() => {
                            setSelectedSymbol(slashSym);
                            setLatestAnalysis(item);
                            setShowPipelineModal(true);
                          }}
                          className="px-2.5 py-1 rounded bg-slate-800 hover:bg-cyan-600 hover:text-slate-950 text-cyan-400 text-xs font-bold transition-all border border-slate-700"
                          title={t('scanner.inspectTitle')}
                        >
                          {t('scanner.inspect')}
                        </button>

                        {/* Trade in OMS */}
                        <button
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
                          className="px-2.5 py-1 rounded-md bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed text-slate-950 text-xs font-bold transition-all shadow-sm"
                          title={t('scanner.tradeTitle')}
                        >
                          {t('scanner.trade')}
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Controls Bar */}
        <div className="p-3.5 bg-slate-900/95 border-t border-slate-800 flex flex-wrap items-center justify-between gap-3 text-xs font-mono">
          {/* Left: Page Size Selector & Count */}
          <div className="flex items-center space-x-3">
            <div className="flex items-center space-x-1.5 text-slate-400">
              <span>{t('scanner.page.perPage')}</span>
              <div className="flex items-center bg-slate-950 border border-slate-800 rounded-md p-0.5">
                {([10, 50, 100] as const).map(size => (
                  <button
                    key={size}
                    onClick={() => {
                      setPageSize(size);
                      setCurrentPage(1);
                    }}
                    className={`px-2 py-0.5 rounded text-[11px] font-bold transition-all ${
                      pageSize === size
                        ? 'bg-cyan-600 text-slate-950 shadow-sm'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {t('scanner.page.size', { n: size })}
                  </button>
                ))}
              </div>
            </div>

            <span className="text-slate-600 hidden sm:inline">|</span>

            <span className="text-slate-400">
              {t('scanner.page.range', {
                from: filteredResults.length === 0 ? 0 : startIndex + 1,
                to: Math.min(startIndex + pageSize, filteredResults.length),
                total: filteredResults.length,
              })}
            </span>
          </div>

          {/* Right: Page Navigation Buttons */}
          <div className="flex items-center space-x-1.5">
            <button
              onClick={() => setCurrentPage(1)}
              disabled={validCurrentPage <= 1}
              className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300 border border-slate-700/80 transition-all"
              title={t('scanner.page.first')}
            >
              <ChevronsLeft className="w-3.5 h-3.5" />
            </button>

            <button
              onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))}
              disabled={validCurrentPage <= 1}
              className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300 border border-slate-700/80 transition-all"
              title={t('scanner.page.prev')}
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>

            <div className="flex items-center space-x-1.5 px-2.5 py-1 rounded-md bg-slate-950 border border-slate-800 text-slate-300 font-bold text-xs">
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
                className="w-12 bg-slate-900 border border-slate-700 focus:border-cyan-400 rounded px-1.5 py-0.5 text-center text-cyan-300 font-mono font-bold text-xs focus:outline-none"
                title={t('scanner.page.inputTitle')}
              />
              <span>{t('scanner.page.of', { n: totalPages })}</span>
            </div>

            <button
              onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))}
              disabled={validCurrentPage >= totalPages}
              className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300 border border-slate-700/80 transition-all"
              title={t('scanner.page.next')}
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>

            <button
              onClick={() => setCurrentPage(totalPages)}
              disabled={validCurrentPage >= totalPages}
              className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300 border border-slate-700/80 transition-all"
              title={t('scanner.page.last')}
            >
              <ChevronsRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
