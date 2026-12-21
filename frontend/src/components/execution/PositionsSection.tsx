import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AlertOctagon, CandlestickChart, Check, ChevronDown, ChevronUp, Info, ShieldAlert, X } from 'lucide-react';
import { useSigForge } from '../../context/SigForgeContext';
import { useTraderStatus } from '../../hooks/useTraderStatus';
import { formatCompactUsd, formatPercent, formatUsdt, isNum } from '../../utils/math';
import {
  baseSymbol,
  closeReady,
  closeTraderPosition,
  flattenReady,
  flattenTrader,
  venueSymbol,
  type TraderActionResult,
} from '../../utils/traderActions';
import type { LiquidationRiskSummary } from '../../utils/experimental';
import type { LiveOrderBookQuote, NormalizedPositionRow } from '../../types/cockpit';
import { useI18n } from '../../i18n';
import { CrosshairCorners } from '../ui/CrosshairCorners';
import { Readout, ReadoutItem, ReadoutTone } from '../ui/Readout';
import { Tag } from '../ui/Tag';

const sumKnown = (vals: (number | null | undefined)[]): number | null => {
  const known = vals.filter((v): v is number => isNum(v));
  return known.length > 0 ? known.reduce((a, b) => a + b, 0) : null;
};
const toneOf = (v: number | null): ReadoutTone | undefined => (v === null ? 'muted' : v > 0 ? 'up' : v < 0 ? 'down' : undefined);

/** Prices keep their significant digits (a 0.0036 coin must not read $0.00); missing reads "--". */
export const formatPositionPrice = (v: number | null | undefined): string => {
  if (!isNum(v) || v <= 0) return '--';
  if (v >= 100) return `$${v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  if (v >= 1) return `$${v.toFixed(4)}`;
  return `$${Number(v.toPrecision(5))}`;
};

type SideFilter = 'all' | 'LONG' | 'SHORT';
type PositionSort = 'pnl' | 'notional' | 'risk';

/** Precision 1D vector price rail showing Mark relative to Entry / Liq / SL / TP. */
const PositionPriceRail: React.FC<{ row: NormalizedPositionRow }> = ({ row }) => {
  const points = useMemo(() => {
    const raw: Array<{ key: string; label: string; price: number; color: string; emphasis?: boolean }> = [];
    if (isNum(row.liq) && row.liq > 0) raw.push({ key: 'liq', label: 'LIQ', price: row.liq, color: '#c22c44' });
    if (isNum(row.stop) && row.stop > 0) raw.push({ key: 'sl', label: 'SL', price: row.stop, color: '#9a5c0a' });
    if (isNum(row.entry) && row.entry > 0) raw.push({ key: 'entry', label: 'ENTRY', price: row.entry, color: '#0462d3' });
    if (isNum(row.mark) && row.mark > 0) raw.push({ key: 'mark', label: 'MARK', price: row.mark, color: '#141414', emphasis: true });
    if (isNum(row.take) && row.take > 0) raw.push({ key: 'tp', label: 'TP', price: row.take, color: '#0d7a50' });
    return raw;
  }, [row.liq, row.stop, row.entry, row.mark, row.take]);

  if (points.length < 2) return null;

  const prices = points.map(p => p.price);
  const rawMin = Math.min(...prices);
  const rawMax = Math.max(...prices);
  const span = Math.max(rawMax - rawMin, rawMax * 0.002);
  const pad = span * 0.1;
  const minP = rawMin - pad;
  const maxP = rawMax + pad;
  const toPct = (p: number) => Math.max(4, Math.min(96, ((p - minP) / (maxP - minP)) * 100));

  // Entry -> Mark progress highlight segment
  const entryPt = points.find(p => p.key === 'entry');
  const markPt = points.find(p => p.key === 'mark');
  const segLeft = entryPt && markPt ? Math.min(toPct(entryPt.price), toPct(markPt.price)) : null;
  const segWidth = entryPt && markPt ? Math.abs(toPct(entryPt.price) - toPct(markPt.price)) : null;
  const segColor = row.pnl !== null && row.pnl < 0 ? '#c22c44' : '#0d7a50';

  return (
    <div className="mt-2 pt-2 border-t border-line/70">
      <div className="relative h-9 select-none" aria-hidden="true">
        {/* Baseline hairline */}
        <div className="absolute left-1 right-1 top-4 h-px bg-line-strong" />
        {/* Entry -> Mark span */}
        {segLeft !== null && segWidth !== null && segWidth > 0.5 && (
          <div
            className="absolute top-[15px] h-[3px]"
            style={{ left: `${segLeft}%`, width: `${segWidth}%`, backgroundColor: segColor, opacity: 0.7 }}
          />
        )}
        {/* Markers */}
        {points.map((pt, idx) => {
          const left = toPct(pt.price);
          const labelBelow = idx % 2 === 1;
          return (
            <div
              key={pt.key}
              className="absolute -translate-x-1/2"
              style={{ left: `${left}%`, top: 0 }}
            >
              {!labelBelow && (
                <div
                  className="text-[9.5px] font-code tabular-nums leading-none whitespace-nowrap text-center mb-1"
                  style={{ color: pt.color }}
                >
                  {pt.label}
                </div>
              )}
              <div
                className={`mx-auto ${pt.emphasis ? 'w-2 h-2 rotate-45 mt-[12px]' : 'w-[2px] h-2.5 mt-[11px]'}`}
                style={{
                  backgroundColor: pt.color,
                  marginTop: !labelBelow ? '1px' : '11px',
                }}
              />
              {labelBelow && (
                <div
                  className="text-[9.5px] font-code tabular-nums leading-none whitespace-nowrap text-center mt-0.5"
                  style={{ color: pt.color }}
                >
                  {pt.label}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export interface PositionsSectionProps {
  activeSymbol?: string;
  onSelectSymbol?: (symbol: string) => void;
  /** Layout variant: 'rail' = high-density right-hand trading terminal rail; 'table' = legacy wide table. */
  variant?: 'rail' | 'table';
  /** Optional pre-normalized rows from ExecutionPanel (single source of truth shared with charts). */
  rows?: NormalizedPositionRow[];
  readable?: boolean;
  emptyMessage?: string;
  liveQuote?: LiveOrderBookQuote | null;
  liqRisk?: LiquidationRiskSummary | null;
  stopDistanceUsdt?: number | null;
  onRefreshAfterTrade?: () => void;
  onOpenApiConfig?: () => void;
}

export const PositionsSection: React.FC<PositionsSectionProps> = ({
  activeSymbol,
  onSelectSymbol,
  variant = 'rail',
  rows: externalRows,
  readable: externalReadable,
  emptyMessage: externalEmpty,
  liveQuote = null,
  liqRisk = null,
  stopDistanceUsdt = null,
  onRefreshAfterTrade,
  onOpenApiConfig,
}) => {
  const { positions, environment, binanceAccount, syncBinanceAccount } = useSigForge();
  const { t } = useI18n();
  const mainnet = environment === 'mainnet';
  // Only poll demoStatus internally when external rows are not supplied.
  const demoStatus = useTraderStatus(externalRows === undefined && environment === 'demo' ? 'demo' : null);

  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [typed, setTyped] = useState('');
  const [operator, setOperator] = useState('');
  const [flattenOpen, setFlattenOpen] = useState(false);
  const [flattenTyped, setFlattenTyped] = useState('');
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [sideFilter, setSideFilter] = useState<SideFilter>('all');
  const [sortBy, setSortBy] = useState<PositionSort>('pnl');
  const [showTraderNote, setShowTraderNote] = useState(false);

  const cardRefs = useRef<Map<string, HTMLDivElement>>(new Map());

  // Auto-clear success result after 4s per DESIGN.md (The Real-Result Toast Rule); errors persist until dismissed.
  useEffect(() => {
    if (!result?.ok) return;
    const timer = window.setTimeout(() => setResult(null), 4000);
    return () => window.clearTimeout(timer);
  }, [result]);

  // Escape dismisses open inline confirmation drawers.
  useEffect(() => {
    if (!confirmId && !flattenOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && busyId === null) {
        setConfirmId(null);
        setFlattenOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [confirmId, flattenOpen, busyId]);

  const rows: NormalizedPositionRow[] = useMemo(() => {
    if (externalRows) return externalRows;
    if (environment === 'demo') {
      return demoStatus.positions.map(p => {
        const sym = p.symbol.endsWith('USDT') ? `${p.symbol.slice(0, -4)}/USDT` : p.symbol;
        const mark = isNum(p.mark_price) ? p.mark_price : null;
        const liq = isNum(p.liquidation_price) && p.liquidation_price > 0 ? p.liquidation_price : null;
        return {
          id: `demo-${p.symbol}-${p.position_side ?? ''}`,
          symbol: sym,
          venueCode: venueSymbol(sym),
          side: p.amount > 0 ? 'LONG' : 'SHORT',
          leverage: isNum(p.leverage) ? p.leverage : null,
          marginType: null,
          qty: Math.abs(p.amount),
          entry: null,
          mark,
          liq,
          liqDistancePct: mark && liq ? (Math.abs(mark - liq) / mark) * 100 : null,
          notional: mark ? Math.abs(p.amount) * mark : null,
          isolatedMargin: isNum(p.isolated_margin) ? p.isolated_margin : null,
          pnl: isNum(p.unrealized_usdt) ? p.unrealized_usdt : null,
          pnlPct: null,
          stop: null,
          take: null,
          exitMode: null,
          exitState: null,
        };
      });
    }
    return positions.map(p => {
      const mark = isNum(p.currentPrice) ? p.currentPrice : null;
      const liq = isNum(p.liquidationPrice) && p.liquidationPrice > 0 ? p.liquidationPrice : null;
      return {
        id: p.id,
        symbol: p.symbol,
        venueCode: venueSymbol(p.symbol),
        side: p.side,
        leverage: isNum(p.leverage) ? p.leverage : null,
        marginType: p.marginType ?? null,
        qty: isNum(p.quantity) ? p.quantity : null,
        entry: isNum(p.entryPrice) ? p.entryPrice : null,
        mark,
        liq,
        liqDistancePct: mark && liq ? (Math.abs(mark - liq) / mark) * 100 : null,
        notional: isNum(p.sizeUsdt) ? p.sizeUsdt : null,
        isolatedMargin: null,
        pnl: isNum(p.unrealizedPnlUsdt) ? p.unrealizedPnlUsdt : null,
        pnlPct: isNum(p.unrealizedPnlPct) ? p.unrealizedPnlPct : null,
        stop: null,
        take: null,
        exitMode: null,
        exitState: null,
      };
    });
  }, [externalRows, environment, demoStatus.positions, positions]);

  const readable = externalReadable ?? (mainnet ? !!binanceAccount?.authenticated : demoStatus.loaded && !demoStatus.error);
  const totalNotional = sumKnown(rows.map(r => r.notional));
  const totalPnl = sumKnown(rows.map(r => r.pnl));
  const isolatedMargin = useMemo(() => {
    const fromRows = sumKnown(rows.map(r => r.isolatedMargin));
    if (fromRows !== null) return fromRows;
    if (mainnet) {
      return sumKnown(
        (binanceAccount?.positions ?? [])
          .filter(p => String(p.marginType).toUpperCase() === 'ISOLATED')
          .map(p => p.isolatedMargin),
      );
    }
    return null;
  }, [rows, mainnet, binanceAccount]);

  const longCount = rows.filter(r => r.side === 'LONG').length;
  const shortCount = rows.filter(r => r.side === 'SHORT').length;
  const longNotional = rows.reduce((s, r) => s + (r.side === 'LONG' && isNum(r.notional) ? r.notional : 0), 0);
  const shortNotional = rows.reduce((s, r) => s + (r.side === 'SHORT' && isNum(r.notional) ? r.notional : 0), 0);
  const grossForBar = longNotional + shortNotional;
  const longSharePct = grossForBar > 0 ? (longNotional / grossForBar) * 100 : longCount + shortCount > 0 ? (longCount / (longCount + shortCount)) * 100 : 50;

  const activeCode = activeSymbol ? venueSymbol(activeSymbol) : null;
  const activeHasPosition = Boolean(activeCode && rows.some(r => r.venueCode === activeCode));

  // Scroll the active position card smoothly into view inside the right rail when activeSymbol changes.
  useEffect(() => {
    if (variant !== 'rail' || !activeCode) return;
    const match = rows.find(r => r.venueCode === activeCode);
    if (!match) return;
    const el = cardRefs.current.get(match.id);
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }, [activeCode, variant, rows]);

  const filteredRows = useMemo(() => {
    const base = sideFilter === 'all' ? rows : rows.filter(r => r.side === sideFilter);
    return [...base].sort((a, b) => {
      if (sortBy === 'notional') return (b.notional ?? -1) - (a.notional ?? -1);
      if (sortBy === 'risk') {
        const da = a.liqDistancePct ?? Number.POSITIVE_INFINITY;
        const db = b.liqDistancePct ?? Number.POSITIVE_INFINITY;
        return da - db;
      }
      // Default: sort by absolute PnL impact (or worst loss first if all negative, largest magnitude on top)
      return Math.abs(b.pnl ?? 0) - Math.abs(a.pnl ?? 0);
    });
  }, [rows, sideFilter, sortBy]);

  const refreshAfterTrade = () => {
    window.setTimeout(() => {
      if (onRefreshAfterTrade) {
        onRefreshAfterTrade();
        return;
      }
      if (mainnet) void syncBinanceAccount();
      else if (environment === 'demo') void demoStatus.refresh();
    }, 1500);
  };

  const openConfirm = (id: string | null) => {
    setResult(null);
    setTyped('');
    setConfirmId(id);
    if (id !== null) setFlattenOpen(false);
  };

  const describe = (symbol: string, r: TraderActionResult): { ok: boolean; text: string } => {
    if (r.ok) {
      return r.orders
        ? { ok: true, text: t('execSections.pos.closedOk', { symbol, ack: r.acknowledged, orders: r.orders }) }
        : { ok: true, text: t('execSections.pos.closedNothing', { symbol }) };
    }
    if (r.excluded && (r.detail ?? '').startsWith('TRADE_LOCK_BUSY')) return { ok: false, text: t('execSections.pos.closeQueued', { symbol }) };
    return { ok: false, text: t('execSections.pos.closeFailed', { symbol, reason: r.detail ?? '--' }) };
  };

  const handleClose = async (row: NormalizedPositionRow) => {
    setBusyId(row.id);
    setResult(null);
    const r = await closeTraderPosition(environment, row.symbol, typed, operator.trim() || 'owner');
    setResult(describe(row.symbol, r));
    if (r.ok || r.excluded) refreshAfterTrade();
    setBusyId(null);
    setConfirmId(null);
    setTyped('');
  };

  const handleFlatten = async () => {
    setBusyId('flatten');
    setResult(null);
    const r = await flattenTrader(environment, flattenTyped, operator.trim());
    setResult(
      r.ok
        ? { ok: true, text: t('execSections.pos.flattenOk', { n: r.closed }) }
        : { ok: false, text: t('execSections.pos.flattenFailed', { reason: r.detail ?? '--' }) },
    );
    if (r.ok) refreshAfterTrade();
    setBusyId(null);
    setFlattenOpen(false);
    setFlattenTyped('');
  };

  const empty =
    externalEmpty ??
    (mainnet
      ? binanceAccount?.authenticated
        ? t('execSections.pos.emptyMainnet')
        : t('execSections.pos.unauthed')
      : !demoStatus.loaded
      ? t('execSections.pos.loadingSim')
      : demoStatus.error
      ? t('execSections.pos.demoUnread', { reason: demoStatus.error })
      : t('execSections.pos.emptyDemo'));

  const title = mainnet ? t('execSections.pos.titleMainnet') : t('execSections.pos.titleDemo');
  const envName = t(mainnet ? 'header.envMainnet' : 'header.envDemo');
  const riskElevated = liqRisk?.risk_level === 'critical' || liqRisk?.risk_level === 'elevated';
  const stopNear = stopDistanceUsdt !== null && Number.isFinite(stopDistanceUsdt) && stopDistanceUsdt <= 50;

  if (variant === 'rail') {
    return (
      <section
        id="oms-truth-active-positions"
        className="bg-surface border border-line relative flex flex-col min-w-0 lg:max-h-[calc(100vh-1.5rem)]"
        aria-labelledby="exec-positions-title"
      >
        <CrosshairCorners />

        {/* Fixed Top Zone: Header + Portfolio Micro-Summary + Risk Banner + Flatten Drawer */}
        <div className="px-4 pt-3.5 pb-3 border-b border-line space-y-2.5 shrink-0 bg-surface">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <h3 id="exec-positions-title" className="m-0 text-[15px] font-semibold text-ink truncate">
                {t('execSections.deskTabs.positions')}
              </h3>
              <Tag tone={mainnet ? 'down' : 'neutral'}>{environment}</Tag>
            </div>
            <button
              type="button"
              onClick={() => {
                setResult(null);
                setConfirmId(null);
                setFlattenTyped('');
                setFlattenOpen(!flattenOpen);
              }}
              disabled={!readable || rows.length === 0 || busyId !== null}
              aria-expanded={flattenOpen}
              title={t('execSections.pos.flattenTitle')}
              className="sf-btn sf-btn-danger sf-btn-sm shrink-0"
            >
              {t('execSections.pos.flatten')}
            </button>
          </div>

          {/* Compact 3-cell Portfolio Summary */}
          <div className="grid grid-cols-3 divide-x divide-line border-y border-line py-2 text-xs">
            <div className="pr-2 min-w-0">
              <div className="text-[11px] text-ink-4">{t('execSections.pos.count')}</div>
              <div className="font-code tabular-nums font-semibold text-ink text-[13px] mt-0.5 flex items-baseline gap-1.5">
                <span>{readable ? rows.length : '--'}</span>
                {rows.length > 0 && (
                  <span className="text-[10.5px] font-normal text-ink-3">
                    <span className="text-up">{longCount}L</span>/<span className="text-down">{shortCount}S</span>
                  </span>
                )}
              </div>
            </div>
            <div className="px-2.5 min-w-0">
              <div className="text-[11px] text-ink-4">{t('execSections.pos.notionalShort')}</div>
              <div className="font-code tabular-nums font-semibold text-ink text-[13px] mt-0.5 truncate">
                {totalNotional === null ? '--' : formatCompactUsd(totalNotional)}
              </div>
            </div>
            <div className="pl-2.5 min-w-0 text-right">
              <div className="text-[11px] text-ink-4">{t('execSections.pos.unrealizedShort')}</div>
              <div
                className={`font-code tabular-nums font-semibold text-[13px] mt-0.5 truncate ${
                  totalPnl === null ? 'text-ink-4' : totalPnl > 0 ? 'text-up' : totalPnl < 0 ? 'text-down' : 'text-ink'
                }`}
              >
                {totalPnl === null ? '--' : `${totalPnl > 0 ? '+' : ''}${formatUsdt(totalPnl)}`}
              </div>
            </div>
          </div>

          {/* Long / Short Exposure Balance Bar + Isolated Margin */}
          {rows.length > 0 && (
            <div className="space-y-1">
              <div className="flex items-center justify-between text-[11px] font-code tabular-nums text-ink-3">
                <span>
                  <span className="text-up font-semibold">L {longSharePct.toFixed(0)}%</span>
                  <span className="mx-1 text-ink-4">·</span>
                  <span className="text-down font-semibold">S {(100 - longSharePct).toFixed(0)}%</span>
                </span>
                {isolatedMargin !== null && (
                  <span className="text-ink-4">
                    {t('execSections.pos.marginShort')} <span className="text-ink-2">{formatCompactUsd(isolatedMargin)}</span>
                  </span>
                )}
              </div>
              <div className="w-full h-1 bg-inset flex overflow-hidden" aria-hidden="true">
                <div className="bg-up h-full transition-all" style={{ width: `${longSharePct}%` }} />
                <div className="bg-down h-full flex-1" />
              </div>
            </div>
          )}

          {/* Real Risk Alert Banner (only shown when elevated/critical or near stop buffer) */}
          {(riskElevated || stopNear) && (
            <div
              className="sf-notice !py-1.5 !px-2.5 text-xs items-center gap-2"
              data-tone={liqRisk?.risk_level === 'critical' ? 'down' : 'warn'}
              role="status"
            >
              <ShieldAlert className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
              <span className="min-w-0 leading-snug">
                {riskElevated && liqRisk?.min_liq_distance_pct != null
                  ? t('execSections.pos.riskLiqAlert', { dist: `${liqRisk.min_liq_distance_pct.toFixed(1)}%` })
                  : stopNear && stopDistanceUsdt !== null
                    ? t('execSections.pos.riskStopAlert', { dist: formatUsdt(stopDistanceUsdt) })
                    : null}
              </span>
            </div>
          )}

          {/* Inline Flatten All Confirmation Drawer */}
          {flattenOpen && (
            <div className="sf-notice flex-col items-stretch gap-2.5 !p-3 text-xs" data-tone="warn" role="alertdialog" aria-label={t('execSections.pos.flatten')}>
              <span className="min-w-0 break-words leading-snug">{t('execSections.pos.flattenConfirm', { env: envName })}</span>
              {mainnet && <span className="font-semibold text-down">{t('execSections.pos.realMoney')}</span>}
              <div className="grid grid-cols-1 gap-2">
                <input
                  autoFocus
                  className="sf-field font-code !py-1.5 text-xs"
                  value={flattenTyped}
                  onChange={e => setFlattenTyped(e.target.value)}
                  placeholder={t('execSections.pos.typeFlatten')}
                  aria-label={t('execSections.pos.typeFlatten')}
                />
                <input
                  className="sf-field !py-1.5 text-xs"
                  value={operator}
                  onChange={e => setOperator(e.target.value)}
                  placeholder={t('execSections.pos.operator')}
                  aria-label={t('execSections.pos.operator')}
                  maxLength={64}
                />
              </div>
              <div className="flex items-center justify-end gap-2">
                <button type="button" onClick={() => setFlattenOpen(false)} disabled={busyId !== null} className="sf-btn sf-btn-secondary sf-btn-sm">
                  {t('execSections.pos.cancel')}
                </button>
                <button
                  type="button"
                  onClick={() => void handleFlatten()}
                  disabled={!flattenReady(flattenTyped, operator) || busyId !== null}
                  className="sf-btn sf-btn-danger sf-btn-sm"
                >
                  {busyId === 'flatten' ? t('execSections.pos.flattening') : t('execSections.pos.flattenBtn')}
                </button>
              </div>
            </div>
          )}

          {/* Action Result Feedback */}
          {result && (
            <div role={result.ok ? 'status' : 'alert'} className="sf-notice !py-2 !px-2.5 text-xs items-center justify-between" data-tone={result.ok ? 'up' : 'down'}>
              <span className="flex items-center gap-1.5 min-w-0 break-words leading-snug">
                {result.ok ? <Check className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> : <AlertOctagon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />}
                {result.text}
              </span>
              <button type="button" onClick={() => setResult(null)} className="sf-btn sf-btn-quiet sf-btn-sm shrink-0" aria-label={t('execSections.pos.cancel')}>
                <X className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>
          )}

          {/* Filter & Sort Bar (when 2+ positions) */}
          {rows.length >= 2 && (
            <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
              <div className="flex items-center border border-line bg-canvas text-[11px]" role="group" aria-label={t('execSections.pos.filterSide')}>
                {([
                  { id: 'all' as SideFilter, label: t('execSections.pos.filterAll') },
                  { id: 'LONG' as SideFilter, label: t('execSections.pos.filterLong') },
                  { id: 'SHORT' as SideFilter, label: t('execSections.pos.filterShort') },
                ]).map(opt => (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={sideFilter === opt.id}
                    onClick={() => setSideFilter(opt.id)}
                    className="px-2 py-0.5 aria-pressed:bg-tide-soft aria-pressed:text-tide hover:bg-hover whitespace-nowrap"
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
              <label className="inline-flex items-center gap-1.5 text-[11px] text-ink-4">
                <span>{t('execSections.pos.sortLabel')}</span>
                <select
                  value={sortBy}
                  onChange={e => setSortBy(e.target.value as PositionSort)}
                  className="border border-line bg-canvas px-1.5 py-0.5 text-[11px] text-ink-2"
                >
                  <option value="pnl">{t('execSections.pos.sortPnl')}</option>
                  <option value="notional">{t('execSections.pos.sortNotional')}</option>
                  <option value="risk">{t('execSections.pos.sortRisk')}</option>
                </select>
              </label>
            </div>
          )}
        </div>

        {/* Quiet Observation Banner when currently charted symbol has no open position */}
        {activeSymbol && !activeHasPosition && (
          <div className="px-4 py-2 border-b border-line bg-canvas/60 text-[11.5px] text-ink-3 flex items-center justify-between gap-2 shrink-0">
            <span className="truncate">
              {t('execSections.pos.observingNoPos', { symbol: activeSymbol })}
            </span>
          </div>
        )}

        {/* Scrollable Position Cards List */}
        <div className="flex-1 overflow-y-auto min-h-0 divide-y divide-line">
          {rows.length === 0 ? (
            <div className="px-4 py-8 text-xs text-ink-3 space-y-3">
              <p className="m-0 leading-relaxed">{empty}</p>
              {mainnet && !binanceAccount?.authenticated && onOpenApiConfig && (
                <button type="button" onClick={onOpenApiConfig} className="sf-btn sf-btn-secondary sf-btn-sm">
                  {t('execAccount.diag.guide')}
                </button>
              )}
            </div>
          ) : filteredRows.length === 0 ? (
            <div className="px-4 py-6 text-xs text-ink-4">
              {t('execSections.pos.filterEmpty')}
            </div>
          ) : (
            filteredRows.map(row => {
              const pnlTone = row.pnl === null ? 'text-ink-3' : row.pnl > 0 ? 'text-up' : row.pnl < 0 ? 'text-down' : 'text-ink';
              const liqTone =
                row.liqDistancePct === null
                  ? 'text-ink-4'
                  : row.liqDistancePct < 8
                    ? 'text-down font-semibold'
                    : row.liqDistancePct < 15
                      ? 'text-warn font-semibold'
                      : 'text-ink-3';
              const confirming = confirmId === row.id;
              const busy = busyId === row.id;
              const qtyText = row.qty === null ? '--' : `${row.qty}`;
              const code = row.venueCode;
              const base = baseSymbol(row.symbol);
              const isCharted = Boolean(activeCode && activeCode === code);
              const matchingLiveQuote =
                liveQuote && liveQuote.symbol === code && liveQuote.status === 'LIVE' ? liveQuote : null;

              return (
                <div
                  key={row.id}
                  ref={el => {
                    if (el) cardRefs.current.set(row.id, el);
                    else cardRefs.current.delete(row.id);
                  }}
                  className={`px-4 py-3 transition-colors ${
                    isCharted
                      ? 'bg-tide-soft/75 shadow-[inset_0_0_0_1px_var(--color-tide-border)]'
                      : 'hover:bg-hover/60'
                  }`}
                >
                  {/* Clickable top area switches left K-line + L2 heatmap */}
                  <div
                    role={onSelectSymbol ? 'button' : undefined}
                    tabIndex={onSelectSymbol ? 0 : undefined}
                    onClick={() => onSelectSymbol?.(row.symbol)}
                    onKeyDown={e => {
                      if (onSelectSymbol && (e.key === 'Enter' || e.key === ' ')) {
                        e.preventDefault();
                        onSelectSymbol(row.symbol);
                      }
                    }}
                    title={onSelectSymbol ? t('execSections.pos.inspectChart', { symbol: row.symbol }) : undefined}
                    className={onSelectSymbol ? 'cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-tide' : undefined}
                  >
                    {/* Row 1: Symbol + Side/Lev + Unrealized PnL */}
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                        <CandlestickChart
                          className={`w-3.5 h-3.5 shrink-0 ${isCharted ? 'text-tide' : 'text-ink-4'}`}
                          aria-hidden="true"
                        />
                        <span className="font-semibold text-[13.5px] text-ink whitespace-nowrap">
                          {row.symbol}
                        </span>
                        <Tag tone={row.side === 'LONG' ? 'up' : 'down'}>
                          {row.side}{row.leverage !== null ? ` ${row.leverage}x` : ''}
                        </Tag>
                        {row.marginType && (
                          <span className="text-[11px] font-code text-ink-4 uppercase">
                            {row.marginType.slice(0, 3)}
                          </span>
                        )}
                      </div>
                      <div className="text-right shrink-0">
                        <div className={`font-code tabular-nums font-semibold text-[13.5px] leading-tight ${pnlTone}`}>
                          {row.pnl === null ? '--' : `${row.pnl > 0 ? '+' : ''}${formatUsdt(row.pnl)}`}
                        </div>
                        {row.pnlPct !== null && (
                          <div className={`font-code tabular-nums text-[11px] leading-tight ${pnlTone}`}>
                            {formatPercent(row.pnlPct)}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Row 2: Entry / Mark / Liq + Distance */}
                    <div className="mt-2 grid grid-cols-3 gap-2 text-[11.5px] font-code tabular-nums">
                      <div className="min-w-0">
                        <div className="text-[10.5px] text-ink-4 font-sans">{t('execSections.pos.col.entry')}</div>
                        <div className="text-ink-2 truncate">{formatPositionPrice(row.entry)}</div>
                      </div>
                      <div className="min-w-0">
                        <div className="text-[10.5px] text-ink-4 font-sans">{t('execSections.pos.col.mark')}</div>
                        <div className="text-ink font-medium truncate">{formatPositionPrice(row.mark)}</div>
                      </div>
                      <div className="min-w-0 text-right">
                        <div className="text-[10.5px] text-ink-4 font-sans">
                          {t('execSections.pos.col.liq')}
                          {row.liqDistancePct !== null && (
                            <span className={`ml-1 font-code ${liqTone}`}>{row.liqDistancePct.toFixed(1)}%</span>
                          )}
                        </div>
                        <div className={`truncate ${liqTone}`}>{formatPositionPrice(row.liq)}</div>
                      </div>
                    </div>
                  </div>

                  {/* Row 3: Qty · Notional · Protective SL/TP + Close Action */}
                  <div className="mt-2 flex items-center justify-between gap-2 text-[11.5px]">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-ink-3 font-code tabular-nums min-w-0">
                      <span>
                        <span className="font-sans text-ink-4 mr-1">{t('execSections.pos.col.qty')}</span>
                        {qtyText}
                      </span>
                      <span aria-hidden="true" className="text-ink-4">·</span>
                      <span>{row.notional === null ? '--' : formatCompactUsd(row.notional)}</span>
                      {(row.stop !== null || row.take !== null) && (
                        <>
                          <span aria-hidden="true" className="text-ink-4">·</span>
                          <span className="text-ink-2">
                            {row.stop !== null && <span className="text-warn mr-1.5">SL {formatPositionPrice(row.stop)}</span>}
                            {row.take !== null && <span className="text-up">TP {formatPositionPrice(row.take)}</span>}
                          </span>
                        </>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={e => {
                        e.stopPropagation();
                        openConfirm(confirming ? null : row.id);
                      }}
                      disabled={!readable || busyId !== null}
                      aria-expanded={confirming}
                      title={!readable ? t('execSections.pos.closeTitleUnauthed') : t('execSections.pos.closeTitleTrader')}
                      className={`sf-btn sf-btn-sm shrink-0 ${confirming ? 'sf-btn-danger' : 'sf-btn-secondary'}`}
                    >
                      {t('execSections.pos.close')}
                    </button>
                  </div>

                  {/* Selected Position 1D Price Risk Rail */}
                  {isCharted && <PositionPriceRail row={row} />}

                  {/* Inline In-Context Close Confirmation Drawer */}
                  {confirming && (
                    <div
                      className="mt-2.5 sf-notice flex-col items-stretch gap-2.5 !p-3 text-xs"
                      data-tone="warn"
                      role="alertdialog"
                      aria-label={t('execSections.pos.confirmBtn')}
                      onClick={e => e.stopPropagation()}
                    >
                      <span className="min-w-0 break-words leading-snug">
                        {t('execSections.pos.traderConfirm', { symbol: code, side: row.side, qty: qtyText, env: envName })}
                      </span>
                      {mainnet && <span className="font-semibold text-down">{t('execSections.pos.realMoney')}</span>}

                      {/* Live L2 Spread & Depth Context if available for this contract */}
                      {matchingLiveQuote && (
                        <div className="border-y border-warn-border/80 py-1.5 text-[11px] font-code tabular-nums text-ink-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                          <span className="font-sans text-ink-3">{t('execSections.pos.l2SlippageRef')}</span>
                          <span>
                            <span className="text-up">{formatPositionPrice(matchingLiveQuote.bestBid)}</span>
                            <span className="mx-1 text-ink-4">/</span>
                            <span className="text-down">{formatPositionPrice(matchingLiveQuote.bestAsk)}</span>
                            {matchingLiveQuote.spreadBps !== null && (
                              <span className="ml-1.5 text-ink-3">{matchingLiveQuote.spreadBps.toFixed(2)} bps</span>
                            )}
                          </span>
                        </div>
                      )}

                      <form
                        onSubmit={e => {
                          e.preventDefault();
                          if (!busy && closeReady(row.symbol, typed)) {
                            void handleClose(row);
                          }
                        }}
                        className="space-y-2"
                      >
                        <input
                          autoFocus
                          className="sf-field font-code !py-1.5 text-xs w-full"
                          value={typed}
                          onChange={e => setTyped(e.target.value)}
                          placeholder={t('execSections.pos.typeSymbol', { code: base })}
                          aria-label={t('execSections.pos.typeSymbol', { code: base })}
                        />
                        <div className="flex items-center justify-end gap-2">
                          <button type="button" onClick={() => openConfirm(null)} disabled={busy} className="sf-btn sf-btn-secondary sf-btn-sm">
                            {t('execSections.pos.cancel')}
                          </button>
                          <button
                            type="submit"
                            disabled={busy || !closeReady(row.symbol, typed)}
                            className="sf-btn sf-btn-danger sf-btn-sm"
                          >
                            {busy ? t('execSections.pos.closing') : t('execSections.pos.confirmBtn')}
                          </button>
                        </div>
                      </form>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>

        {/* Compact Collapsible Trader Execution Guardrail Note */}
        <div className="px-4 py-2 border-t border-line bg-canvas/50 shrink-0 text-[11.5px] text-ink-3">
          <button
            type="button"
            onClick={() => setShowTraderNote(v => !v)}
            aria-expanded={showTraderNote}
            className="w-full flex items-center justify-between gap-2 text-left text-ink-3 hover:text-ink transition-colors"
          >
            <span className="inline-flex items-center gap-1.5 min-w-0 truncate">
              <Info className="w-3.5 h-3.5 shrink-0 text-ink-4" aria-hidden="true" />
              <span className="truncate">{t('execSections.pos.traderNoteToggle')}</span>
            </span>
            {showTraderNote ? <ChevronUp className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> : <ChevronDown className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />}
          </button>
          {showTraderNote && (
            <p className="mt-1.5 mb-0 text-[11.5px] leading-relaxed text-ink-3">
              {t('execSections.pos.traderNote')}
            </p>
          )}
        </div>
      </section>
    );
  }

  // Legacy full-width table variant (preserved for backward compatibility)
  return (
    <section id="oms-truth-active-positions" className="sf-panel relative scroll-mt-24 space-y-5" data-rail="" aria-labelledby="exec-positions-title">
      <CrosshairCorners />
      <div className="sf-panel-head !mb-0">
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h3 id="exec-positions-title">{title}</h3>
            <Tag tone={mainnet ? 'down' : 'neutral'}>{environment}</Tag>
          </div>
        </div>
        <div className="sf-panel-actions">
          <button
            type="button"
            onClick={() => {
              setResult(null);
              setConfirmId(null);
              setFlattenTyped('');
              setFlattenOpen(!flattenOpen);
            }}
            disabled={!readable || rows.length === 0 || busyId !== null}
            aria-expanded={flattenOpen}
            title={t('execSections.pos.flattenTitle')}
            className="sf-btn sf-btn-danger"
          >
            {t('execSections.pos.flatten')}
          </button>
        </div>
      </div>

      <Readout label={title}>
        <ReadoutItem lead label={t('execSections.pos.count')} value={readable ? rows.length : '--'} />
        <ReadoutItem label={t('execSections.pos.notional')} value={totalNotional === null ? '--' : `${formatUsdt(totalNotional)} USDT`} />
        <ReadoutItem
          label={t('execSections.pos.unrealized')}
          value={totalPnl === null ? '--' : `${totalPnl > 0 ? '+' : ''}${formatUsdt(totalPnl)} USDT`}
          tone={toneOf(totalPnl)}
        />
        <ReadoutItem
          label={t('execSections.pos.margin')}
          value={isolatedMargin === null ? '--' : `${formatUsdt(isolatedMargin)} USDT`}
          note={t('execSections.pos.marginNote')}
        />
      </Readout>

      {rows.length === 0 ? (
        <p className="sf-empty text-left">{empty}</p>
      ) : (
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('execSections.pos.col.symbol')}</th>
                <th>{t('execSections.pos.col.side')}</th>
                <th>{t('execSections.pos.col.marginType')}</th>
                <th className="num">{t('execSections.pos.col.qty')}</th>
                <th className="num">{t('execSections.pos.col.entry')}</th>
                <th className="num">{t('execSections.pos.col.mark')}</th>
                <th className="num">{t('execSections.pos.col.liq')}</th>
                <th className="num">{t('execSections.pos.col.notional')}</th>
                <th className="num">{t('execSections.pos.col.pnl')}</th>
                <th className="num">{t('execSections.pos.col.action')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(row => {
                const pnlTone = row.pnl === null ? 'text-ink-3' : row.pnl >= 0 ? 'text-up' : 'text-down';
                const confirming = confirmId === row.id;
                const qtyText = row.qty === null ? '--' : `${row.qty}`;
                const isCharted = Boolean(activeCode && activeCode === row.venueCode);
                return (
                  <tr key={row.id} data-current={confirming || isCharted ? '' : undefined}>
                    <td className="font-semibold text-ink">{row.symbol}</td>
                    <td>
                      <Tag tone={row.side === 'LONG' ? 'up' : 'down'}>
                        {row.side} {row.leverage === null ? '' : `${row.leverage}x`}
                      </Tag>
                    </td>
                    <td className="text-ink-3">{row.marginType ?? '--'}</td>
                    <td className="num">{qtyText}</td>
                    <td className="num">{formatPositionPrice(row.entry)}</td>
                    <td className="num text-ink">{formatPositionPrice(row.mark)}</td>
                    <td className="num text-ink-3">{formatPositionPrice(row.liq)}</td>
                    <td className="num">{formatUsdt(row.notional)}</td>
                    <td className="num">
                      <span className={`font-semibold ${pnlTone}`}>
                        {formatUsdt(row.pnl)}
                        {row.pnlPct !== null && <> ({formatPercent(row.pnlPct)})</>}
                      </span>
                    </td>
                    <td className="num">
                      <button
                        type="button"
                        onClick={() => openConfirm(confirming ? null : row.id)}
                        disabled={!readable || busyId !== null}
                        className="sf-btn sf-btn-secondary sf-btn-sm"
                      >
                        {t('execSections.pos.close')}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
