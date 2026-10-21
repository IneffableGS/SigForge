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

interface UniverseScannerViewProps {
  onNavigateToExecution?: () => void;
}

export const UniverseScannerView: React.FC<UniverseScannerViewProps> = ({
  onNavigateToExecution,
}) => {
  const {
    universeScanResults,
    isScanningUniverse,
    universeScanProgress,
    universeScanTimestamp,
    runUniverseScan,
    selectedSymbol,
    setSelectedSymbol,
    runAnalysis,
    setLatestAnalysis,
    setShowPipelineModal,
    generateTradeIntent,
  } = useSigForge();

  const [searchQuery, setSearchQuery] = useState('');
  const [filterDirection, setFilterDirection] = useState<'ALL' | 'DIRECTIONAL' | 'LONG' | 'SHORT' | 'HOLD'>('ALL');
  const [selectedTimeframe, setSelectedTimeframe] = useState<'15m' | '1h' | '4h' | '1d' | '1w' | '1M'>('1h');
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [pageInput, setPageInput] = useState<string>('1');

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
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-600 via-indigo-600 to-purple-600 flex items-center justify-center text-slate-950 shadow-md shadow-cyan-500/20">
              <TrendingUp className="w-5 h-5 text-slate-950" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-lg font-black text-slate-100">
                  Binance Universe Alpha Scanner & Gross Edge Ranking
                </h2>
                <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-cyan-950 text-cyan-300 border border-cyan-800">
                  全币种 Gross Edge 降序排序
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Authoritative L1→L4 Cognition Pipeline across all Binance USDⓈ-M perpetual contracts ranked strictly by profitable Gross Edge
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
                { id: '1M', label: '1 month' },
              ].map(tf => (
                <button
                  key={tf.id}
                  onClick={() => handleTimeframeChange(tf.id as any)}
                  className={`px-2 py-1 rounded font-bold transition-all ${
                    selectedTimeframe === tf.id
                      ? 'bg-cyan-600 text-slate-950 shadow'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                  title={`Analyze L1-L4 on ${tf.label} timeframe`}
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
                  : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950 shadow-cyan-600/30'
              }`}
            >
              <RotateCcw className={`w-3.5 h-3.5 ${isScanningUniverse ? 'animate-spin' : ''}`} />
              <span>{isScanningUniverse ? (universeScanProgress ? `扫描进度 ${universeScanProgress.done}/${universeScanProgress.total}` : 'Scanning Universe L1→L4...') : 'RUN L1→L4 全币种扫描'}</span>
            </button>
          </div>
        </div>

        {/* 4 Summary KPIs */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-4 text-xs">
          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase font-mono flex items-center justify-between">
              <span>Top Gross Edge</span>
              <Award className="w-3.5 h-3.5 text-amber-400" />
            </div>
            <div className="text-lg font-black font-mono text-cyan-400 mt-0.5">
              {topResult ? fmtSigned(topResult.grossEdgeBps, -1, ' bps') : '--'}
            </div>
            <div className="text-[11px] text-slate-400 mt-1 truncate">
              {topResult
                ? `${topResult.symbol} • Est: ${isNum(topResult.estimatedProfitUsdt) ? `$${topResult.estimatedProfitUsdt} USDT` : '--'}`
                : 'No scan data'}
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase font-mono">Average Gross Edge</div>
            <div className="text-lg font-black font-mono text-emerald-400 mt-0.5">
              {fmtSigned(avgEdge, 1, ' bps')}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {edgeRows.length}/{results.length} rows with a gross edge (before fees)
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase font-mono">Directional Opportunities</div>
            <div className="text-lg font-black font-mono text-indigo-400 mt-0.5">
              {directionalCount} Pairs
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Non-Hold Council Consensus
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase font-mono">Scanned Universe</div>
            <div className="text-lg font-black font-mono text-slate-200 mt-0.5">
              {results.length} Symbols
            </div>
            <div className="text-[11px] text-slate-400 mt-1 truncate font-mono">
              {universeScanTimestamp ? new Date(universeScanTimestamp).toLocaleTimeString() : 'Ready'}
            </div>
          </div>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center space-x-1.5 overflow-x-auto">
          {[
            { id: 'ALL', label: 'All Pairs' },
            { id: 'DIRECTIONAL', label: 'Directional Only (Buy/Sell)' },
            { id: 'LONG', label: 'Long Only' },
            { id: 'SHORT', label: 'Short Only' },
            { id: 'HOLD', label: 'Hold / Ranging' },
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
            placeholder="Filter symbols (e.g. BTC, SOL)..."
            className="w-full pl-9 pr-3 py-1.5 bg-slate-900 border border-slate-800 rounded-lg text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500"
          />
        </div>
      </div>

      {/* Main Leaderboard Table */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead>
              <tr className="bg-slate-900/90 text-slate-400 text-[11px] border-b border-slate-800 uppercase tracking-wider">
                <th className="py-3 px-4 text-center w-14">Rank</th>
                <th className="py-3 px-4">Symbol</th>
                <th className="py-3 px-4 text-right">Gross Edge (毛优势)</th>
                <th className="py-3 px-4 text-right">Est. Profit (预估利润)</th>
                <th className="py-3 px-4 text-center">Consensus Direction</th>
                <th className="py-3 px-4">Market Regime</th>
                <th className="py-3 px-4 text-right">Score / Conviction</th>
                <th className="py-3 px-4 text-center">Rec. Leverage</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredResults.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-12 text-center text-slate-500 font-mono">
                    {isScanningUniverse ? 'Scanning Binance universe across L1 to L4...' : 'No symbols matching current filter criteria.'}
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
                            <span className="px-1.5 py-0.2 rounded text-[9px] font-bold bg-cyan-950 text-cyan-400 border border-cyan-800">
                              ACTIVE
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          {isNum(item.indicators?.currentPrice) ? `$${item.indicators.currentPrice.toLocaleString()}` : '--'}
                        </div>
                      </td>

                      {/* Gross Edge (Sorted Descending) */}
                      <td className="py-3 px-4 text-right">
                        <div className="inline-block px-2.5 py-1 rounded-lg bg-cyan-950/60 border border-cyan-700/60 text-cyan-300 font-black text-sm shadow-sm shadow-cyan-950/40">
                          {fmtSigned(item.grossEdgeBps, -1, ' bps')}
                        </div>
                        <div className="text-[10px] text-cyan-400/80 font-bold mt-0.5">
                          {isNum(item.grossEdgePct) ? `(${fmtSigned(item.grossEdgePct, -1, '%')})` : ''}
                        </div>
                      </td>

                      {/* Estimated Profit */}
                      <td className="py-3 px-4 text-right">
                        <div className="font-extrabold text-slate-200 text-sm">
                          {isNum(item.estimatedProfitUsdt) ? `$${item.estimatedProfitUsdt} USDT` : '--'}
                        </div>
                        <div className="text-[10px] text-slate-500">
                          per standard size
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
                        <div className="text-[10px] text-slate-500 truncate max-w-[180px]">
                          {item.regimeExplanation}
                        </div>
                      </td>

                      {/* Score / Conviction */}
                      <td className="py-3 px-4 text-right">
                        <div className="font-bold text-slate-200">
                          {isNum(item.consensusScore) ? (item.consensusScore > 0 ? `+${item.consensusScore}` : item.consensusScore) : '--'}
                        </div>
                        <div className="text-[10px] text-cyan-400">
                          {isNum(item.confidence) ? `${(item.confidence * 100).toFixed(0)}%` : '--'} Conviction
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
                          title="Switch active symbol without running analysis"
                        >
                          {isCurrent ? 'Selected' : 'Select Symbol'}
                        </button>

                        {/* Inspect L1-L4 Breakdown in Modal (Inspects scanned result without re-running) */}
                        <button
                          onClick={() => {
                            setSelectedSymbol(slashSym);
                            setLatestAnalysis(item);
                            setShowPipelineModal(true);
                          }}
                          className="px-2.5 py-1 rounded bg-slate-800 hover:bg-cyan-600 hover:text-slate-950 text-cyan-400 text-xs font-bold transition-all border border-slate-700"
                          title="Inspect scanned L1-L4 deliberation in HUD"
                        >
                          Inspect L1-L4
                        </button>

                        {/* Trade in OMS */}
                        <button
                          onClick={() => {
                            // Direction strictly follows the consensus; HOLD never drafts a directional intent.
                            const dir = item.consensusDirection?.includes('SELL')
                              ? 'SELL'
                              : item.consensusDirection?.includes('BUY')
                              ? 'BUY'
                              : null;
                            if (!dir) return;
                            setSelectedSymbol(slashSym);
                            generateTradeIntent(dir, 0.05, item.executionIntent?.recommendedLeverage || undefined);
                            if (onNavigateToExecution) {
                              onNavigateToExecution();
                            }
                          }}
                          disabled={!(item.consensusDirection?.includes('SELL') || item.consensusDirection?.includes('BUY'))}
                          className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed text-white text-xs font-bold transition-all shadow-sm"
                          title="Generate TradeIntent (consensus direction) and jump to OMS Execution; disabled on HOLD"
                        >
                          Trade in OMS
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
              <span>每页显示:</span>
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
                    {size}/页
                  </button>
                ))}
              </div>
            </div>

            <span className="text-slate-600 hidden sm:inline">|</span>

            <span className="text-slate-400">
              显示第 <strong className="text-slate-200">{filteredResults.length === 0 ? 0 : startIndex + 1}</strong> - <strong className="text-slate-200">{Math.min(startIndex + pageSize, filteredResults.length)}</strong> 条 / 共 <strong className="text-cyan-400">{filteredResults.length}</strong> 个币种
            </span>
          </div>

          {/* Right: Page Navigation Buttons */}
          <div className="flex items-center space-x-1.5">
            <button
              onClick={() => setCurrentPage(1)}
              disabled={validCurrentPage <= 1}
              className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300 border border-slate-700/80 transition-all"
              title="首页"
            >
              <ChevronsLeft className="w-3.5 h-3.5" />
            </button>

            <button
              onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))}
              disabled={validCurrentPage <= 1}
              className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300 border border-slate-700/80 transition-all"
              title="上一页"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>

            <div className="flex items-center space-x-1.5 px-2.5 py-1 rounded-md bg-slate-950 border border-slate-800 text-slate-300 font-bold text-xs">
              <span>第</span>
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
                title="输入页码并按回车直接跳转"
              />
              <span>/ {totalPages} 页</span>
            </div>

            <button
              onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))}
              disabled={validCurrentPage >= totalPages}
              className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300 border border-slate-700/80 transition-all"
              title="下一页"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>

            <button
              onClick={() => setCurrentPage(totalPages)}
              disabled={validCurrentPage >= totalPages}
              className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed text-slate-300 border border-slate-700/80 transition-all"
              title="末页"
            >
              <ChevronsRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
