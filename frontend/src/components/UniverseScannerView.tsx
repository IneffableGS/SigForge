import React, { useEffect, useMemo, useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import {
  TrendingUp,
  RotateCcw,
  Search,
  ChevronLeft,
  ChevronRight,
  BarChart2,
  Layers,
} from 'lucide-react';
import { UniverseScanItem } from '../types';

export const UniverseScannerView: React.FC = () => {
  const {
    universeScanResults,
    isScanningUniverse,
    universeScanTimestamp,
    runUniverseScan,
    setSelectedSymbol,
    runAnalysis,
  } = useSigForge();

  const [searchQuery, setSearchQuery] = useState('');
  const [selectedTimeframe, setSelectedTimeframe] = useState('1h');
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);

  // Auto-run scan on initial mount if no results yet
  useEffect(() => {
    if (!universeScanResults || universeScanResults.length === 0) {
      runUniverseScan(selectedTimeframe);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const results = universeScanResults || [];

  const filteredResults = useMemo(() => {
    return results.filter(item => {
      if (searchQuery && !item.symbol.toUpperCase().includes(searchQuery.toUpperCase().trim())) {
        return false;
      }
      return true;
    });
  }, [results, searchQuery]);

  const totalPages = Math.max(1, Math.ceil(filteredResults.length / pageSize));
  const safePage = Math.min(currentPage, totalPages);
  const paged = filteredResults.slice((safePage - 1) * pageSize, safePage * pageSize);
  const topResult = filteredResults[0];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between space-y-2">
        <div>
          <h2 className="text-lg font-bold text-slate-100">Universe Scanner</h2>
          <p className="text-xs text-slate-500">
            Cross-sectional factor scan over the Binance universe — {results.length} symbols
            {universeScanTimestamp ? ` · ${new Date(universeScanTimestamp).toLocaleString()}` : ''}
          </p>
        </div>
        <div className="flex items-center space-x-2">
          <select
            value={selectedTimeframe}
            onChange={e => {
              setSelectedTimeframe(e.target.value);
              setCurrentPage(1);
              runUniverseScan(e.target.value);
            }}
            className="text-xs bg-slate-800 border border-slate-700 rounded-lg px-2 py-1.5"
          >
            {['15m', '1h', '4h', '1d'].map(tf => (
              <option key={tf} value={tf}>{tf}</option>
            ))}
          </select>
          <button
            onClick={() => runUniverseScan(selectedTimeframe)}
            disabled={isScanningUniverse}
            className="flex items-center space-x-1 text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50"
          >
            <RotateCcw className={`w-3 h-3 ${isScanningUniverse ? 'animate-spin' : ''}`} />
            <span>{isScanningUniverse ? 'Scanning…' : 'Rescan'}</span>
          </button>
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-3 gap-3">
        <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-3">
          <div className="flex items-center space-x-2 text-xs text-slate-500 mb-1">
            <Layers className="w-3.5 h-3.5" /> <span>Scanned</span>
          </div>
          <div className="text-xl font-bold text-slate-100">{results.length}</div>
        </div>
        <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-3">
          <div className="flex items-center space-x-2 text-xs text-slate-500 mb-1">
            <TrendingUp className="w-3.5 h-3.5" /> <span>Top Composite Score</span>
          </div>
          <div className="text-xl font-bold text-emerald-400 font-mono">
            {topResult ? topResult.compositeScore.toFixed(3) : '--'}
          </div>
          <div className="text-[10px] text-slate-600">{topResult?.symbol ?? ''}</div>
        </div>
        <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-3">
          <div className="flex items-center space-x-2 text-xs text-slate-500 mb-1">
            <BarChart2 className="w-3.5 h-3.5" /> <span>Median Score</span>
          </div>
          <div className="text-xl font-bold text-slate-100 font-mono">
            {results.length
              ? [...results].sort((a, b) => a.compositeScore - b.compositeScore)[Math.floor(results.length / 2)].compositeScore.toFixed(3)
              : '--'}
          </div>
        </div>
      </div>

      {/* Search + page size */}
      <div className="flex items-center justify-between">
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-2.5" />
          <input
            value={searchQuery}
            onChange={e => { setSearchQuery(e.target.value); setCurrentPage(1); }}
            placeholder="Search symbol…"
            className="text-xs bg-slate-900 border border-slate-800 rounded-lg pl-8 pr-3 py-1.5 w-48"
          />
        </div>
        <select
          value={pageSize}
          onChange={e => { setPageSize(Number(e.target.value)); setCurrentPage(1); }}
          className="text-xs bg-slate-800 border border-slate-700 rounded-lg px-2 py-1.5"
        >
          {[10, 25, 50].map(n => <option key={n} value={n}>{n} / page</option>)}
        </select>
      </div>

      {/* Table */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-xl overflow-hidden">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-slate-500 text-left bg-slate-900/80">
              <th className="py-3 px-4">Symbol</th>
              <th className="py-3 px-4 text-right">Composite Score</th>
              <th className="py-3 px-4">Factors</th>
              <th className="py-3 px-4 text-right">Action</th>
            </tr>
          </thead>
          <tbody>
            {paged.map(item => (
              <tr key={item.symbol} className="border-t border-slate-800/60 hover:bg-slate-800/30">
                <td className="py-2.5 px-4 font-mono font-semibold text-slate-200">{item.symbol}</td>
                <td className={`py-2.5 px-4 text-right font-mono font-bold ${item.compositeScore >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                  {item.compositeScore >= 0 ? '+' : ''}{item.compositeScore.toFixed(3)}
                </td>
                <td className="py-2.5 px-4 text-slate-500">
                  {Object.entries(item.factors || {}).slice(0, 3).map(([k, v]) => (
                    <span key={k} className="mr-2">{k}: {Number(v).toFixed(2)}</span>
                  ))}
                  {Object.keys(item.factors || {}).length > 3 && <span>…</span>}
                </td>
                <td className="py-2.5 px-4 text-right">
                  <button
                    onClick={() => {
                      setSelectedSymbol(item.symbol as any);
                      runAnalysis(item.symbol as any);
                    }}
                    className="text-[10px] px-2 py-1 rounded-md bg-cyan-900/40 text-cyan-300 hover:bg-cyan-900/60"
                  >
                    Analyze
                  </button>
                </td>
              </tr>
            ))}
            {paged.length === 0 && (
              <tr><td colSpan={4} className="py-6 text-center text-slate-500">
                {isScanningUniverse ? 'Scanning universe…' : 'No results — run a scan.'}
              </td></tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>{filteredResults.length} symbols</span>
        <div className="flex items-center space-x-1">
          <button
            onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
            disabled={safePage <= 1}
            className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-40"
          ><ChevronLeft className="w-3 h-3" /></button>
          <span className="flex items-center gap-1">
            Page
            <input
              type="number"
              min={1}
              max={totalPages}
              value={safePage}
              onChange={e => {
                const v = parseInt(e.target.value, 10);
                if (!isNaN(v) && v >= 1 && v <= totalPages) setCurrentPage(v);
              }}
              className="w-12 px-1 py-0.5 bg-slate-950 border border-slate-700 rounded text-center text-slate-200"
            />
            / {totalPages}
          </span>
          <button
            onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
            disabled={safePage >= totalPages}
            className="p-1.5 rounded-md bg-slate-800 hover:bg-slate-700 disabled:opacity-40"
          ><ChevronRight className="w-3 h-3" /></button>
        </div>
      </div>
    </div>
  );
};
