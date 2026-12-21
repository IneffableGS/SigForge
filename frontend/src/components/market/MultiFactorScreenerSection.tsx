import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, ExternalLink, Lock, RefreshCw, Search } from 'lucide-react';
import { useI18n } from '../../i18n';
import {
  fetchMultiFactorScreener,
  type LiveMultiFactorScreenerResponse,
  type LiveScreenerRow,
} from '../../utils/multifactorApi';
import { toUiSymbol } from '../../utils/marketWorkbench';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';

interface Props {
  selectedSymbol: string;
  onSelectSymbolAndView: (uiSymbol: string, openChart?: boolean) => void;
}

const mono = 'font-code tabular-nums';

function fmtSigned(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  return `${v > 0 ? '+' : ''}${v.toFixed(digits)}`;
}

function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  return `${v > 0 ? '+' : ''}${v.toFixed(digits)}%`;
}

function toneOf(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v) || v === 0) return 'text-ink-3';
  return v > 0 ? 'text-up' : 'text-down';
}

const ContributionWaterfallSvg: React.FC<{ row: LiveScreenerRow }> = ({ row }) => {
  const items = useMemo(() => {
    const base = row.contributions.map(c => ({
      label: c.factorId.split('_')[0],
      full: c.factorId,
      value: c.contribution,
    }));
    const alreadyHasPenalty = row.contributions.some(c => c.role === 'RISK_PENALTY');
    if (row.riskPenalty !== 0 && !alreadyHasPenalty) {
      base.push({ label: 'F08', full: 'F08_RISK_PENALTY', value: -Math.abs(row.riskPenalty) });
    }
    return base;
  }, [row]);

  const maxAbs = Math.max(0.25, ...items.map(i => Math.abs(i.value)), Math.abs(row.compositeScore));
  const rowH = 22;
  const H = Math.max(88, (items.length + 1) * rowH + 16);
  const W = 440;
  const labelW = 62;
  const valW = 54;
  const barAreaW = W - labelW - valW - 16;
  const zeroX = labelW + barAreaW / 2;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full border border-line bg-canvas" role="img" aria-label="Factor contribution waterfall">
      <line x1={zeroX} x2={zeroX} y1={6} y2={H - 6} stroke="var(--color-line-strong, #cbd5e1)" strokeDasharray="2 2" />
      {items.map((item, idx) => {
        const y = 10 + idx * rowH;
        const px = (Math.abs(item.value) / maxAbs) * (barAreaW / 2 - 4);
        const x = item.value >= 0 ? zeroX : zeroX - px;
        return (
          <g key={item.full}>
            <text x={8} y={y + 13} fontSize="11" fill="var(--color-ink-2)" className={mono}>
              {item.label}
            </text>
            <rect
              x={x}
              y={y + 3}
              width={Math.max(1.5, px)}
              height={13}
              fill={item.value >= 0 ? 'var(--color-up, #16a34a)' : 'var(--color-down, #dc2626)'}
              opacity="0.82"
            />
            <text x={W - 8} y={y + 13} textAnchor="end" fontSize="11" fill="var(--color-ink-2)" className={mono}>
              {fmtSigned(item.value, 3)}
            </text>
          </g>
        );
      })}
      {(() => {
        const y = 10 + items.length * rowH;
        const px = (Math.abs(row.compositeScore) / maxAbs) * (barAreaW / 2 - 4);
        const x = row.compositeScore >= 0 ? zeroX : zeroX - px;
        return (
          <g>
            <line x1={8} x2={W - 8} y1={y - 1} y2={y - 1} stroke="var(--color-line)" />
            <text x={8} y={y + 13} fontSize="11" fontWeight="600" fill="var(--color-ink)" className={mono}>
              TOTAL
            </text>
            <rect
              x={x}
              y={y + 3}
              width={Math.max(2, px)}
              height={13}
              fill="var(--color-tide, #2563eb)"
            />
            <text x={W - 8} y={y + 13} textAnchor="end" fontSize="11" fontWeight="600" fill="var(--color-ink)" className={mono}>
              {fmtSigned(row.compositeScore, 3)}
            </text>
          </g>
        );
      })()}
    </svg>
  );
};

const ScoreHistorySvg: React.FC<{ history: LiveScreenerRow['scoreHistory14d']; emptyLabel: string }> = ({ history, emptyLabel }) => {
  const pts = history.filter(p => p.score !== null && Number.isFinite(p.score)) as Array<{ ts: string; score: number; rank: number | null }>;
  if (pts.length < 2) {
    return (
      <div className="h-[132px] border border-line bg-canvas flex items-center justify-center text-xs text-ink-4">
        {emptyLabel}
      </div>
    );
  }
  const W = 440;
  const H = 132;
  const padL = 38;
  const padR = 14;
  const padT = 14;
  const padB = 22;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const minV = Math.min(-0.5, ...pts.map(p => p.score));
  const maxV = Math.max(0.5, ...pts.map(p => p.score));
  const span = Math.max(0.2, maxV - minV);
  const xAt = (i: number) => padL + (i / (pts.length - 1)) * plotW;
  const yAt = (v: number) => padT + (1 - (v - minV) / span) * plotH;
  const pathD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yAt(p.score).toFixed(1)}`).join(' ');
  const zeroY = yAt(0);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[132px] border border-line bg-canvas" role="img" aria-label="14 day score history">
      <line x1={padL} x2={W - padR} y1={zeroY} y2={zeroY} stroke="var(--color-line-strong, #cbd5e1)" strokeDasharray="3 3" />
      <text x={padL - 5} y={padT + 4} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>{maxV.toFixed(1)}</text>
      <text x={padL - 5} y={zeroY + 3} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>0.0</text>
      <text x={padL - 5} y={H - padB + 3} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>{minV.toFixed(1)}</text>
      <path d={pathD} fill="none" stroke="var(--color-tide, #2563eb)" strokeWidth="1.8" />
      {pts.map((p, i) => (
        <circle key={p.ts} cx={xAt(i)} cy={yAt(p.score)} r="2.2" fill="var(--color-tide, #2563eb)" />
      ))}
      <text x={padL} y={H - 5} fontSize="10" fill="var(--color-ink-4)" className={mono}>{pts[0].ts.slice(5, 10)}</text>
      <text x={W - padR} y={H - 5} textAnchor="end" fontSize="10" fill="var(--color-ink-4)" className={mono}>{pts[pts.length - 1].ts.slice(5, 10)}</text>
    </svg>
  );
};

export const MultiFactorScreenerSection: React.FC<Props> = ({ selectedSymbol, onSelectSymbolAndView }) => {
  const { t } = useI18n();
  const [modelId, setModelId] = useState<string>('CRYPTO_NATIVE_RISK_MGD');
  const [runtimeMode, setRuntimeMode] = useState<'HISTORICAL_RESEARCH_REPLAY' | 'LIVE_MARKET_OBSERVATION'>('LIVE_MARKET_OBSERVATION');
  const [data, setData] = useState<LiveMultiFactorScreenerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [bucketFilter, setBucketFilter] = useState<'ALL' | 'LONG_CANDIDATE' | 'SHORT_CANDIDATE' | 'NEUTRAL'>('ALL');
  const [query, setQuery] = useState('');
  const [expandedSymbol, setExpandedSymbol] = useState<string | null>(null);

  const loadData = useCallback(async (
    targetModel: string,
    targetMode: 'HISTORICAL_RESEARCH_REPLAY' | 'LIVE_MARKET_OBSERVATION',
  ) => {
    setLoading(true);
    try {
      const res = await fetchMultiFactorScreener(targetModel, targetMode);
      setData(res);
      setError(null);
      if (res.rows.length > 0 && !expandedSymbol) {
        setExpandedSymbol(res.rows[0].symbol);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [expandedSymbol]);

  useEffect(() => {
    void loadData(modelId, runtimeMode);
  }, [modelId, runtimeMode, loadData]);

  const counts = useMemo(() => {
    const rows = data?.rows ?? [];
    return {
      all: rows.length,
      long: rows.filter(r => r.signalBucket === 'LONG_CANDIDATE').length,
      short: rows.filter(r => r.signalBucket === 'SHORT_CANDIDATE').length,
      neutral: rows.filter(r => r.signalBucket === 'NEUTRAL').length,
    };
  }, [data]);

  const filtered = useMemo(() => {
    const rows = data?.rows ?? [];
    const q = query.trim().toUpperCase();
    return rows.filter(r => {
      if (bucketFilter !== 'ALL' && r.signalBucket !== bucketFilter) return false;
      if (q && !r.symbol.toUpperCase().includes(q) && !r.sector.toUpperCase().includes(q)) return false;
      return true;
    });
  }, [data, bucketFilter, query]);

  return (
    <div className="space-y-4">
      <Panel
        title={t('multifactor.screener.title')}
        meta={t('multifactor.screener.subtitle')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-1.5 text-xs text-ink-3">
              <span>{t('multifactor.screener.modelLabel')}</span>
              <select
                value={modelId}
                onChange={e => setModelId(e.target.value)}
                className="sf-field text-xs py-1 max-w-[230px]"
              >
                {(data?.availableModels ?? [{ modelId: 'CRYPTO_NATIVE_RISK_MGD', name: 'Crypto-Native Risk-Managed' }]).map(m => (
                  <option key={m.modelId} value={m.modelId}>
                    {m.modelId}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              onClick={() => void loadData(modelId, runtimeMode)}
              disabled={loading}
              className="sf-btn sf-btn-secondary sf-btn-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('workbench.screener.refresh')}</span>
            </button>
          </div>
        }
      >
        {error && <div className="sf-notice mb-3" data-tone="down">{error}</div>}

        {/* Explicit 3-Mode Runtime Separation & One-Way Holdout Firewall Bar */}
        <div className="border border-line bg-canvas px-3 py-2.5 mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-ink-4 font-medium mr-1">{t('multifactor.screener.runtimeModeLabel')}:</span>
            <button
              type="button"
              onClick={() => setRuntimeMode('HISTORICAL_RESEARCH_REPLAY')}
              className={`px-2 py-1 border text-[11px] transition-colors cursor-pointer ${
                runtimeMode === 'HISTORICAL_RESEARCH_REPLAY'
                  ? 'bg-tide-soft text-tide border-tide-border font-medium'
                  : 'bg-surface text-ink-3 border-line hover:text-ink'
              }`}
            >
              {t('multifactor.screener.modeHistoricalReplay')}
            </button>
            <button
              type="button"
              onClick={() => setRuntimeMode('LIVE_MARKET_OBSERVATION')}
              className={`px-2 py-1 border text-[11px] transition-colors cursor-pointer ${
                runtimeMode === 'LIVE_MARKET_OBSERVATION'
                  ? 'bg-tide-soft text-tide border-tide-border font-medium'
                  : 'bg-surface text-ink-3 border-line hover:text-ink'
              }`}
            >
              {t('multifactor.screener.modeLiveObservation')}
            </button>
            <span
              className="inline-flex items-center gap-1 px-2 py-1 border border-line bg-inset text-[11px] text-ink-3 font-code"
              title={t('multifactor.screener.firewallNotice')}
            >
              <Lock className="w-3 h-3 text-warn" aria-hidden="true" />
              <span>{t('multifactor.screener.modeLockedHoldout')}</span>
            </span>
          </div>
          <span className="text-[11px] text-ink-4">{t('multifactor.screener.firewallNotice')}</span>
        </div>

        {/* Freshness separation, coverage & regime strip */}
        {data && (
          <div className="grid grid-cols-2 lg:grid-cols-6 gap-px bg-line border border-line mb-4 text-xs">
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.screener.freshnessClosed')}</div>
              <div className={`${mono} font-semibold text-ink mt-0.5`}>
                {data.dataFreshnessSeparation.factorScoreBarCloseUtc?.slice(0, 10) ?? '--'}
              </div>
              <div className="text-[11px] text-ink-4 mt-0.5">{data.dataFreshnessSeparation.factorScoreSource}</div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.screener.coverageLabel')}</div>
              <div className={`${mono} font-semibold text-ink mt-0.5`}>
                {data.coverage.scoredContracts} / {data.coverage.archivedContracts} / {data.coverage.totalMarketContracts}
              </div>
              <div className="text-[11px] text-ink-4 mt-0.5">
                {t('multifactor.screener.coverageValue', {
                  scored: data.coverage.scoredContracts,
                  archived: data.coverage.archivedContracts,
                  market: data.coverage.totalMarketContracts,
                })}
              </div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.screener.btcRegime')}</div>
              <div className={`${mono} font-semibold text-ink mt-0.5`}>{data.regimeSummary.btcRegime}</div>
              <div className="text-[11px] text-ink-4 mt-0.5">{data.activeModel.scheme}</div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.screener.dispersion')}</div>
              <div className={`${mono} font-semibold text-ink mt-0.5`}>
                {data.regimeSummary.crossSectionDispersion !== null ? data.regimeSummary.crossSectionDispersion.toFixed(3) : '--'}
              </div>
              <div className="text-[11px] text-ink-4 mt-0.5">
                L:{data.regimeSummary.longCandidatesCount} / S:{data.regimeSummary.shortCandidatesCount}
              </div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.screener.flowBreadth')}</div>
              <div className={`${mono} font-semibold text-ink mt-0.5`}>
                {data.regimeSummary.flowBreadthPositivePct !== null ? `${data.regimeSummary.flowBreadthPositivePct.toFixed(1)}%` : '--'}
              </div>
              <div className="text-[11px] text-ink-4 mt-0.5">E01 Bar-CVD &gt; 0</div>
            </div>
            <div className="bg-surface p-3">
              <div className="text-ink-4">{t('multifactor.screener.fundingMean7d')}</div>
              <div className={`${mono} font-semibold mt-0.5 ${toneOf(data.regimeSummary.crowdingMeanFunding7dBps)}`}>
                {data.regimeSummary.crowdingMeanFunding7dBps !== null ? `${fmtSigned(data.regimeSummary.crowdingMeanFunding7dBps, 2)} bp` : '--'}
              </div>
              <div className="text-[11px] text-ink-4 mt-0.5">
                {data.dataFreshnessSeparation.liveOverlaySource}
              </div>
            </div>
          </div>
        )}

        {/* Sector breadth rotation strip */}
        {data && data.sectorBreadth.length > 0 && (
          <div className="border border-line bg-canvas p-3 mb-4">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2 text-xs">
              <span className="font-semibold text-ink">{t('multifactor.screener.sectorStripTitle')}</span>
              <span className="text-[11px] text-ink-4 font-code">{t('multifactor.screener.sectorPitNote')}</span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
              {data.sectorBreadth.slice(0, 6).map(sec => (
                <div key={sec.sector} className="border border-line bg-surface px-2.5 py-2 text-xs">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-medium text-ink truncate">{sec.sector}</span>
                    <span className={`${mono} text-[11px] text-ink-4`}>n={sec.count}</span>
                  </div>
                  <div className="flex items-baseline justify-between mt-1">
                    <span className={`${mono} font-semibold ${toneOf(sec.meanCompositeScore)}`}>
                      {fmtSigned(sec.meanCompositeScore, 2)}
                    </span>
                    <span className={`${mono} text-[11px] text-ink-3`}>20D {sec.breadthAbove20dEmaPct.toFixed(0)}%</span>
                  </div>
                  <div className="text-[11px] text-ink-4 font-code mt-0.5 truncate">{sec.topSymbol.replace(/USDT$/, '')}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Filter bar & deep-links */}
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div className="flex flex-wrap items-center gap-1">
            {(
              [
                ['ALL', t('multifactor.screener.bucketAll', { n: counts.all })],
                ['LONG_CANDIDATE', t('multifactor.screener.bucketLong', { n: counts.long })],
                ['SHORT_CANDIDATE', t('multifactor.screener.bucketShort', { n: counts.short })],
                ['NEUTRAL', t('multifactor.screener.bucketNeutral', { n: counts.neutral })],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setBucketFilter(key)}
                className={`px-2.5 py-1.5 text-xs whitespace-nowrap border transition-colors ${
                  bucketFilter === key
                    ? 'bg-tide-soft text-tide border-tide-border font-medium'
                    : 'bg-canvas text-ink-3 border-line hover:text-ink hover:bg-hover'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-56">
              <Search className="w-3.5 h-3.5 text-ink-4 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
              <input
                value={query}
                onChange={e => setQuery(e.target.value)}
                placeholder={t('multifactor.screener.searchPlaceholder')}
                className="sf-field w-full pl-9 text-xs"
              />
            </div>
            <a href="#/research/factors" className="sf-btn sf-btn-secondary sf-btn-sm">
              <span>{t('multifactor.screener.openFactors')}</span>
              <ExternalLink className="w-3 h-3" aria-hidden="true" />
            </a>
            <a href="#/models/experiments" className="sf-btn sf-btn-secondary sf-btn-sm">
              <span>{t('multifactor.screener.openPortfolio')}</span>
              <ExternalLink className="w-3 h-3" aria-hidden="true" />
            </a>
          </div>
        </div>

        {/* Ranked Multi-Factor Table */}
        <div className="sf-table-scroll">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th className="w-6" />
                <th>{t('multifactor.screener.colRank')}</th>
                <th>{t('multifactor.screener.colContract')}</th>
                <th className="num">{t('multifactor.screener.colScore')}</th>
                <th>{t('multifactor.screener.colBucket')}</th>
                <th>{t('multifactor.screener.colContributions')}</th>
                <th className="num">{t('multifactor.screener.colGateRisk')}</th>
                <th className="num">{t('multifactor.screener.colClosedLive')}</th>
                <th className="num">{t('multifactor.screener.colFunding')}</th>
                <th className="num">{t('multifactor.screener.colAction')}</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(r => {
                const uiSym = toUiSymbol(r.symbol);
                const isExpanded = expandedSymbol === r.symbol;
                const isSelected = uiSym === selectedSymbol;
                return (
                  <React.Fragment key={r.symbol}>
                    <tr
                      className={`${isSelected ? 'bg-tide-soft/50' : 'hover:bg-hover'} cursor-pointer transition-colors`}
                      onClick={() => setExpandedSymbol(isExpanded ? null : r.symbol)}
                    >
                      <td className="text-ink-4">
                        {isExpanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                      </td>
                      <td className={`${mono} whitespace-nowrap`}>
                        <span className="font-semibold text-ink">#{r.rank}</span>
                        {r.rankDelta7d !== null && (
                          <span className={`ml-1.5 text-[11px] ${toneOf(r.rankDelta7d)}`}>
                            {r.rankDelta7d > 0 ? `↑${r.rankDelta7d}` : r.rankDelta7d < 0 ? `↓${Math.abs(r.rankDelta7d)}` : '—'}
                          </span>
                        )}
                      </td>
                      <td>
                        <div className="font-code font-semibold text-ink">
                          {r.symbol.replace(/USDT$/, '')}
                          <span className="text-ink-4 font-normal">/USDT</span>
                        </div>
                        <div className="text-[11px] text-ink-4">{r.sector}</div>
                      </td>
                      <td className={`num ${mono}`}>
                        <div className={`font-semibold ${toneOf(r.compositeScore)}`}>{fmtSigned(r.compositeScore, 3)}</div>
                        <div className="text-[11px] text-ink-4">P{Math.round(r.percentile)}</div>
                      </td>
                      <td>
                        <Tag tone={r.signalBucket === 'LONG_CANDIDATE' ? 'up' : r.signalBucket === 'SHORT_CANDIDATE' ? 'down' : 'neutral'}>
                          {r.signalBucket === 'LONG_CANDIDATE'
                            ? t('multifactor.screener.bucketLongShort')
                            : r.signalBucket === 'SHORT_CANDIDATE'
                              ? t('multifactor.screener.bucketShortShort')
                              : t('multifactor.screener.bucketNeutralShort')}
                        </Tag>
                      </td>
                      <td>
                        <div className="flex flex-wrap gap-x-2.5 gap-y-0.5 text-[11px] font-code tabular-nums">
                          {r.contributions.slice(0, 4).map(c => (
                            <span key={c.factorId} className={toneOf(c.contribution)}>
                              {c.factorId.split('_')[0]}:{fmtSigned(c.contribution, 2)}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className={`num ${mono} whitespace-nowrap`}>
                        <div className={r.e05LiquidityGatePassed ? 'text-up text-[11px]' : 'text-warn text-[11px]'}>
                          {r.e05LiquidityGatePassed ? t('multifactor.screener.gatePass') : t('multifactor.screener.gateFail')}
                        </div>
                        <div className="text-[11px] text-ink-4">
                          F08: {r.riskPenalty > 0 ? `-${r.riskPenalty.toFixed(2)}` : '0.00'}
                        </div>
                      </td>
                      <td className={`num ${mono} whitespace-nowrap`}>
                        <div className="text-ink">{r.closedBarClose !== null ? r.closedBarClose.toPrecision(4) : '--'}</div>
                        <div className={`text-[11px] ${toneOf(r.liveChange24hPct)}`}>{fmtPct(r.liveChange24hPct, 2)}</div>
                      </td>
                      <td className={`num ${mono} ${toneOf(r.liveFundingRateBps)} whitespace-nowrap`}>
                        {r.liveFundingRateBps !== null ? `${fmtSigned(r.liveFundingRateBps, 2)} bp` : '--'}
                      </td>
                      <td className="num whitespace-nowrap" onClick={e => e.stopPropagation()}>
                        <button
                          type="button"
                          onClick={() => onSelectSymbolAndView(uiSym, true)}
                          className="text-tide hover:underline cursor-pointer"
                        >
                          {t('multifactor.screener.openChart')}
                        </button>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr className="bg-canvas">
                        <td colSpan={10} className="p-4">
                          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                            <div>
                              <div className="text-xs font-medium text-ink mb-2">
                                {t('multifactor.screener.waterfallTitle')} · <span className={mono}>{r.symbol}</span>
                              </div>
                              <ContributionWaterfallSvg row={r} />
                            </div>
                            <div>
                              <div className="text-xs font-medium text-ink mb-2">
                                {t('multifactor.screener.history14dTitle')} · <span className={mono}>{r.symbol}</span>
                              </div>
                              <ScoreHistorySvg
                                history={r.scoreHistory14d}
                                emptyLabel={t('multifactor.screener.history14dEmpty')}
                              />
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
              {filtered.length === 0 && !loading && (
                <tr>
                  <td colSpan={10} className="sf-empty">{t('multifactor.screener.empty')}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
};
