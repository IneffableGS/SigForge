import React, { useMemo, useState } from 'react';

import { useI18n } from '../../../i18n';

export interface CurveSeries {
  id: string;
  label: string;
  color: string;
  points: { timestamp_ms: number; equity: number; drawdown?: number }[];
}

export type EquityRangePreset = 'ALL' | 'FIRST_HALF' | 'SECOND_HALF' | 'LAST_30';

const PALETTE = ['#0462d3', '#0d7a50', '#4e41bb', '#9a5c0a'];

function sliceRange<T>(arr: T[], preset: EquityRangePreset): T[] {
  if (arr.length < 2 || preset === 'ALL') return arr;
  const n = arr.length;
  if (preset === 'FIRST_HALF') return arr.slice(0, Math.max(2, Math.ceil(n * 0.5)));
  if (preset === 'SECOND_HALF') return arr.slice(Math.max(0, Math.floor(n * 0.5)));
  const start = Math.max(0, Math.floor(n * 0.7));
  return arr.slice(start);
}

function fmtDateShort(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return 'N/A';
  try {
    return new Date(ms).toISOString().slice(0, 10);
  } catch {
    return 'N/A';
  }
}

export const MultiEquitySvg: React.FC<{
  series: CurveSeries[];
  mode?: 'equity' | 'drawdown';
  emptyText: string;
  rangePreset?: EquityRangePreset;
  onRangeChange?: (r: EquityRangePreset) => void;
  showRangeControls?: boolean;
  hoverRatio?: number | null;
  onHoverRatioChange?: (ratio: number | null) => void;
  height?: number;
}> = ({
  series,
  mode = 'equity',
  emptyText,
  rangePreset: controlledRange,
  onRangeChange,
  showRangeControls = false,
  hoverRatio: controlledHover,
  onHoverRatioChange,
  height = 240,
}) => {
  const { t } = useI18n();
  const [internalRange, setInternalRange] = useState<EquityRangePreset>('ALL');
  const [internalHover, setInternalHover] = useState<number | null>(null);

  const range = controlledRange ?? internalRange;
  const setRange = (r: EquityRangePreset) => {
    setInternalRange(r);
    onRangeChange?.(r);
  };
  const hoverRatio = controlledHover !== undefined ? controlledHover : internalHover;
  const setHover = (r: number | null) => {
    setInternalHover(r);
    onHoverRatioChange?.(r);
  };

  const valid = useMemo(
    () =>
      series
        .map(s => ({ ...s, points: sliceRange(s.points, range) }))
        .filter(s => s.points.length >= 2),
    [series, range],
  );

  if (valid.length === 0) {
    return <p className="sf-empty">{emptyText}</p>;
  }

  const w = 780;
  const h = height;
  const pad = { l: 58, r: 16, t: 14, b: 26 };
  const innerW = w - pad.l - pad.r;
  const innerH = h - pad.t - pad.b;

  const normalized = valid.map((s, idx) => {
    const base = s.points[0].equity || 1;
    const ys = s.points.map(p => (mode === 'drawdown' ? -(p.drawdown ?? 0) * 100 : (p.equity / base - 1) * 100));
    return { ...s, color: s.color || PALETTE[idx % PALETTE.length], ys };
  });

  const allY = normalized.flatMap(s => s.ys);
  const minY = Math.min(...allY, mode === 'drawdown' ? -1 : 0);
  const maxY = Math.max(...allY, mode === 'drawdown' ? 0 : 1);
  const spanY = Math.max(maxY - minY, 1e-4);

  const yPos = (v: number) => pad.t + innerH - ((v - minY) / spanY) * innerH;
  const ticks = [minY, minY + spanY * 0.5, maxY];

  const primary = normalized[0];
  const startLabel = fmtDateShort(primary.points[0].timestamp_ms);
  const midLabel = fmtDateShort(primary.points[Math.floor(primary.points.length / 2)].timestamp_ms);
  const endLabel = fmtDateShort(primary.points[primary.points.length - 1].timestamp_ms);

  const hoverX = hoverRatio != null ? pad.l + hoverRatio * innerW : null;
  const hoverSnapshot =
    hoverRatio != null
      ? normalized.map(s => {
          const idx = Math.min(s.ys.length - 1, Math.max(0, Math.round(hoverRatio * (s.ys.length - 1))));
          return {
            id: s.id,
            label: s.label,
            color: s.color,
            val: s.ys[idx],
            ts: s.points[idx]?.timestamp_ms ?? 0,
            yCoord: yPos(s.ys[idx]),
          };
        })
      : null;

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const svgX = ((e.clientX - rect.left) / rect.width) * w;
    const ratio = Math.min(1, Math.max(0, (svgX - pad.l) / innerW));
    setHover(ratio);
  };

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-ink-2">
        <div className="flex flex-wrap gap-3.5">
          {normalized.map(s => {
            const snap = hoverSnapshot?.find(x => x.id === s.id);
            const displayVal = snap ? snap.val : s.ys[s.ys.length - 1];
            return (
              <span key={s.id} className="inline-flex items-center gap-1.5 font-code">
                <span className="inline-block h-2.5 w-2.5" style={{ backgroundColor: s.color }} />
                <span>{s.label}</span>
                <span className={displayVal >= 0 ? 'text-up font-medium' : 'text-down font-medium'}>
                  {displayVal >= 0 ? '+' : ''}
                  {displayVal.toFixed(2)}%
                </span>
              </span>
            );
          })}
          {hoverSnapshot && hoverSnapshot[0]?.ts > 0 && (
            <span className="font-code text-[11px] text-ink-3">@ {fmtDateShort(hoverSnapshot[0].ts)}</span>
          )}
        </div>

        {showRangeControls && (
          <div className="sf-wb-seg" role="group" aria-label="Time range">
            {(
              [
                ['ALL', t('csMaptWorkbench.charts.rangeAll')],
                ['FIRST_HALF', t('csMaptWorkbench.charts.rangeFirstHalf')],
                ['SECOND_HALF', t('csMaptWorkbench.charts.rangeSecondHalf')],
                ['LAST_30', t('csMaptWorkbench.charts.rangeLast30')],
              ] as [EquityRangePreset, string][]
            ).map(([key, lbl]) => (
              <button key={key} type="button" data-active={range === key} onClick={() => setRange(key)}>
                {lbl}
              </button>
            ))}
          </div>
        )}
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        className="w-full h-auto border border-line bg-surface block cursor-crosshair"
        role="img"
        aria-label={mode}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHover(null)}
      >
        {ticks.map((tk, i) => (
          <g key={i}>
            <line
              x1={pad.l}
              x2={w - pad.r}
              y1={yPos(tk)}
              y2={yPos(tk)}
              stroke="var(--color-line)"
              strokeDasharray="3 3"
            />
            <text
              x={pad.l - 6}
              y={yPos(tk) + 3.5}
              textAnchor="end"
              fontSize="10"
              fill="var(--color-ink-3)"
              fontFamily="var(--font-code)"
            >
              {tk.toFixed(1)}%
            </text>
          </g>
        ))}

        {minY < 0 && maxY > 0 && (
          <line x1={pad.l} x2={w - pad.r} y1={yPos(0)} y2={yPos(0)} stroke="var(--color-line-strong)" strokeWidth="1" />
        )}

        {mode === 'drawdown' && normalized[0] && (
          <path
            d={
              normalized[0].ys
                .map(
                  (v, i) =>
                    `${i === 0 ? 'M' : 'L'} ${(pad.l + (i / Math.max(1, normalized[0].ys.length - 1)) * innerW).toFixed(1)} ${yPos(v).toFixed(1)}`,
                )
                .join(' ') +
              ` L ${(pad.l + innerW).toFixed(1)} ${yPos(0).toFixed(1)} L ${pad.l.toFixed(1)} ${yPos(0).toFixed(1)} Z`
            }
            fill="var(--color-down-soft)"
          />
        )}

        {normalized.map(s => {
          const n = s.ys.length;
          const d = s.ys
            .map(
              (v, i) =>
                `${i === 0 ? 'M' : 'L'} ${(pad.l + (i / Math.max(1, n - 1)) * innerW).toFixed(1)} ${yPos(v).toFixed(1)}`,
            )
            .join(' ');
          return <path key={s.id} d={d} fill="none" stroke={s.color} strokeWidth={1.9} />;
        })}

        {hoverX != null && hoverSnapshot && (
          <g>
            <line
              x1={hoverX}
              x2={hoverX}
              y1={pad.t}
              y2={h - pad.b}
              stroke="var(--color-sim)"
              strokeDasharray="3 2"
              strokeWidth="1"
            />
            {hoverSnapshot.map(s => (
              <circle key={s.id} cx={hoverX} cy={s.yCoord} r={3.5} fill={s.color} stroke="var(--color-surface)" strokeWidth="1.5" />
            ))}
          </g>
        )}

        <text x={pad.l} y={h - 6} fontSize="10" fill="var(--color-ink-3)" fontFamily="var(--font-code)">
          {startLabel}
        </text>
        <text
          x={pad.l + innerW / 2}
          y={h - 6}
          textAnchor="middle"
          fontSize="10"
          fill="var(--color-ink-3)"
          fontFamily="var(--font-code)"
        >
          {midLabel}
        </text>
        <text
          x={w - pad.r}
          y={h - 6}
          textAnchor="end"
          fontSize="10"
          fill="var(--color-ink-3)"
          fontFamily="var(--font-code)"
        >
          {endLabel}
        </text>
      </svg>
    </div>
  );
};

export const FactorAttributionBarsSvg: React.FC<{
  entries: [string, number][];
  emptyText: string;
}> = ({ entries, emptyText }) => {
  if (entries.length === 0) return <p className="sf-empty">{emptyText}</p>;
  const top = entries.slice(0, 12);
  const maxAbs = Math.max(...top.map(([, v]) => Math.abs(v)), 1e-6);
  return (
    <div className="space-y-1.5">
      {top.map(([label, val]) => {
        const pct = Math.min(100, (Math.abs(val) / maxAbs) * 100);
        const positive = val >= 0;
        return (
          <div key={label} className="grid grid-cols-[110px_1fr_84px] items-center gap-2 text-[12px]">
            <span className="font-code text-ink truncate" title={label}>
              {label}
            </span>
            <div className="h-3 bg-surface-sunk border border-line overflow-hidden">
              <div
                className="h-full"
                style={{
                  width: `${pct.toFixed(1)}%`,
                  backgroundColor: positive ? 'var(--color-up)' : 'var(--color-down)',
                }}
              />
            </div>
            <span className={`font-code text-right ${positive ? 'text-up' : 'text-down'}`}>
              {val >= 0 ? '+' : ''}
              {val.toFixed(2)}
            </span>
          </div>
        );
      })}
    </div>
  );
};

export type SensitivityMetricKey = 'sharpe' | 'total_return' | 'max_drawdown' | 'delta_fz0';

export interface SensitivityGridResultItem {
  point: Record<string, unknown>;
  status?: string;
  summary?: Record<string, unknown> | null;
}

function extractMetric(item: SensitivityGridResultItem, metric: SensitivityMetricKey): number | null {
  const s = item.summary;
  if (!s) return null;
  if (metric === 'sharpe') {
    const v = s.sharpe ?? s.delta_fz0;
    return typeof v === 'number' && Number.isFinite(v) ? v : null;
  }
  const v = s[metric];
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

function formatMetricVal(v: number | null, metric: SensitivityMetricKey): string {
  if (v == null) return 'N/A';
  if (metric === 'total_return' || metric === 'max_drawdown') {
    return `${(v * 100).toFixed(2)}%`;
  }
  return v.toFixed(3);
}

function pointsEqual(a: Record<string, unknown>, b: Record<string, unknown> | null | undefined): boolean {
  if (!b) return false;
  const keys = Object.keys(a);
  if (keys.length === 0) return false;
  return keys.every(k => {
    const va = a[k];
    const vb = b[k];
    if (typeof va === 'number' && typeof vb === 'number') {
      return Math.abs(va - vb) < 1e-9;
    }
    return String(va) === String(vb);
  });
}

function shortAxisName(key: string, labels?: Record<string, string>): string {
  if (labels?.[key]) return labels[key];
  const parts = key.split('.');
  return parts[parts.length - 1] || key;
}

/**
 * Computes sign-aware continuous cell styling so positive values NEVER render red.
 */
function cellVisualStyle(
  v: number | null,
  metric: SensitivityMetricKey,
  maxPos: number,
  maxNegAbs: number,
  maxDd: number,
  status?: string,
): { style: React.CSSProperties; className: string } {
  if (status && status !== 'DONE' && status !== 'OK') {
    return { style: {}, className: 'bg-surface-sunk text-down border-dashed border-down/60' };
  }
  if (v == null) {
    return { style: {}, className: 'bg-surface-sunk text-ink-3 border-line' };
  }
  if (metric === 'max_drawdown') {
    if (v <= 1e-9) {
      return { style: { backgroundColor: 'rgba(13, 122, 80, 0.08)' }, className: 'text-up border-line' };
    }
    const ratio = maxDd > 1e-9 ? Math.min(1, v / maxDd) : 0.5;
    const alpha = (0.06 + ratio * 0.22).toFixed(3);
    return {
      style: { backgroundColor: `rgba(194, 44, 68, ${alpha})` },
      className: ratio > 0.55 ? 'text-down border-line' : 'text-ink border-line',
    };
  }
  if (metric === 'delta_fz0') {
    if (v < -1e-9) {
      const ratio = maxNegAbs > 1e-9 ? Math.min(1, Math.abs(v) / maxNegAbs) : 0.5;
      const alpha = (0.08 + ratio * 0.22).toFixed(3);
      return { style: { backgroundColor: `rgba(13, 122, 80, ${alpha})` }, className: 'text-up border-line' };
    }
    if (v > 1e-9) {
      const ratio = maxPos > 1e-9 ? Math.min(1, v / maxPos) : 0.5;
      const alpha = (0.08 + ratio * 0.22).toFixed(3);
      return { style: { backgroundColor: `rgba(194, 44, 68, ${alpha})` }, className: 'text-down border-line' };
    }
    return { style: {}, className: 'bg-surface-sunk text-ink-2 border-line' };
  }
  // sharpe & total_return (higher is better; positive values stay strictly in neutral->emerald ramp)
  if (v > 1e-9) {
    const ratio = maxPos > 1e-9 ? Math.min(1, v / maxPos) : 0.5;
    const alpha = (0.06 + ratio * 0.24).toFixed(3);
    return {
      style: { backgroundColor: `rgba(13, 122, 80, ${alpha})` },
      className: ratio >= 0.45 ? 'text-up border-line' : 'text-ink border-line',
    };
  }
  if (v < -1e-9) {
    const ratio = maxNegAbs > 1e-9 ? Math.min(1, Math.abs(v) / maxNegAbs) : 0.5;
    const alpha = (0.08 + ratio * 0.24).toFixed(3);
    return { style: { backgroundColor: `rgba(194, 44, 68, ${alpha})` }, className: 'text-down border-line' };
  }
  return { style: {}, className: 'bg-surface-sunk text-ink-2 border-line' };
}

export const SensitivityHeatmapSvg: React.FC<{
  results: SensitivityGridResultItem[];
  emptyText: string;
  metric?: SensitivityMetricKey;
  baselinePoint?: Record<string, unknown> | null;
  selectedIndex?: number | null;
  axisLabels?: Record<string, string>;
  onSelectResult?: (index: number, item: SensitivityGridResultItem) => void;
}> = ({
  results,
  emptyText,
  metric = 'sharpe',
  baselinePoint,
  selectedIndex = null,
  axisLabels,
  onSelectResult,
}) => {
  const { t } = useI18n();
  if (!results || results.length === 0) return <p className="sf-empty">{emptyText}</p>;
  const keys = Object.keys(results[0].point || {});

  const numericVals = results
    .filter(r => !r.status || r.status === 'DONE' || r.status === 'OK')
    .map(r => extractMetric(r, metric))
    .filter((v): v is number => v != null);

  const maxPos = numericVals.reduce((m, v) => (v > m ? v : m), 0);
  const maxNegAbs = numericVals.reduce((m, v) => (v < 0 && Math.abs(v) > m ? Math.abs(v) : m), 0);
  const maxDd = numericVals.reduce((m, v) => (v > m ? v : m), 0);

  const legendText =
    metric === 'max_drawdown'
      ? t('csMaptWorkbench.compareView.legendLowerBetterDd')
      : metric === 'delta_fz0'
        ? t('csMaptWorkbench.compareView.legendLowerBetterFz0')
        : t('csMaptWorkbench.compareView.legendHigherBetter');

  const legendBar = (
    <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-2" data-testid="heatmap-color-legend">
      <span>{legendText}</span>
      <div className="inline-flex items-center gap-1.5 font-code text-[10.5px]">
        {metric !== 'max_drawdown' && (
          <>
            <span className="inline-block h-2.5 w-4 border border-line" style={{ backgroundColor: 'rgba(194, 44, 68, 0.24)' }} />
            <span className="text-down">&lt;0</span>
            <span className="inline-block h-2.5 w-4 border border-line bg-surface-sunk" />
            <span className="text-ink-3">0</span>
          </>
        )}
        <span className="inline-block h-2.5 w-4 border border-line" style={{ backgroundColor: 'rgba(13, 122, 80, 0.08)' }} />
        <span className="inline-block h-2.5 w-4 border border-line" style={{ backgroundColor: 'rgba(13, 122, 80, 0.18)' }} />
        <span className="inline-block h-2.5 w-4 border border-line" style={{ backgroundColor: 'rgba(13, 122, 80, 0.30)' }} />
        <span className="text-up">{metric === 'delta_fz0' ? 'Δ<0' : metric === 'max_drawdown' ? '0%' : '+'}</span>
      </div>
    </div>
  );

  if (keys.length === 2) {
    const [k1, k2] = keys;
    const xVals = Array.from(new Set(results.map(r => String(r.point[k1]))));
    const yVals = Array.from(new Set(results.map(r => String(r.point[k2]))));
    const lookup = new Map<string, { idx: number; item: SensitivityGridResultItem }>();
    results.forEach((r, idx) => {
      lookup.set(`${String(r.point[k1])}|${String(r.point[k2])}`, { idx, item: r });
    });

    return (
      <div>
        {legendBar}
        <div className="overflow-x-auto">
          <table className="sf-table text-[12px] table-fixed w-full">
            <thead>
              <tr>
                <th
                  className="font-code w-[156px] truncate"
                  title={`${k2} \\ ${k1}`}
                >
                  {shortAxisName(k2, axisLabels)} \ {shortAxisName(k1, axisLabels)}
                </th>
                {xVals.map(xv => (
                  <th key={xv} className="font-code text-right">
                    {xv}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {yVals.map(yv => (
                <tr key={yv}>
                  <th className="font-code text-left w-[156px]">{yv}</th>
                  {xVals.map(xv => {
                    const hit = lookup.get(`${xv}|${yv}`);
                    if (!hit) {
                      return (
                        <td key={xv} className="font-code text-right text-ink-3 border border-dashed border-line bg-surface-sunk">
                          {t('csMaptWorkbench.charts.notRun')}
                        </td>
                      );
                    }
                    const { idx, item } = hit;
                    const val = extractMetric(item, metric);
                    const ret =
                      typeof item.summary?.total_return === 'number'
                        ? `${(item.summary.total_return * 100).toFixed(2)}%`
                        : null;
                    const isBase = pointsEqual(item.point, baselinePoint);
                    const isSelected = selectedIndex === idx;
                    const isFailed = item.status && item.status !== 'DONE' && item.status !== 'OK';
                    const visual = cellVisualStyle(val, metric, maxPos, maxNegAbs, maxDd, item.status);
                    return (
                      <td
                        key={xv}
                        style={visual.style}
                        onClick={() => onSelectResult?.(idx, item)}
                        className={`font-code text-right border px-2.5 py-2 transition-colors ${
                          onSelectResult ? 'cursor-pointer' : ''
                        } ${visual.className} ${
                          isSelected ? 'ring-2 ring-sim' : isBase ? 'outline outline-1 outline-tide' : ''
                        }`}
                      >
                        <div className="flex items-center justify-end gap-1">
                          {isBase && (
                            <span className="text-[9.5px] px-1 border border-tide text-tide bg-surface">
                              {t('csMaptWorkbench.charts.baselineTag')}
                            </span>
                          )}
                          <span className="font-semibold">
                            {isFailed ? item.status : formatMetricVal(val, metric)}
                          </span>
                        </div>
                        {!isFailed && ret && <div className="text-[11px] opacity-80">{ret}</div>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  return (
    <div>
      {legendBar}
      <div className="overflow-x-auto">
        <table className="sf-table text-[12px]">
          <thead>
            <tr>
              {keys.map(k => (
                <th key={k} className="font-code" title={k}>
                  {shortAxisName(k, axisLabels)}
                </th>
              ))}
              <th className="text-right">{t('csMaptWorkbench.charts.colStatus')}</th>
              <th className="text-right">{t('csMaptWorkbench.charts.colPrimaryMetric')}</th>
              <th className="text-right">{t('csMaptWorkbench.charts.colTotalReturn')}</th>
              <th className="text-right">{t('csMaptWorkbench.charts.colMaxDd')}</th>
            </tr>
          </thead>
          <tbody>
            {results.map((r, idx) => {
              const val = extractMetric(r, metric);
              const ret =
                typeof r.summary?.total_return === 'number'
                  ? `${(r.summary.total_return * 100).toFixed(2)}%`
                  : 'N/A';
              const dd =
                typeof r.summary?.max_drawdown === 'number'
                  ? `${(r.summary.max_drawdown * 100).toFixed(2)}%`
                  : 'N/A';
              const isBase = pointsEqual(r.point, baselinePoint);
              const isSelected = selectedIndex === idx;
              const visual = cellVisualStyle(val, metric, maxPos, maxNegAbs, maxDd, r.status);
              return (
                <tr
                  key={idx}
                  onClick={() => onSelectResult?.(idx, r)}
                  className={`${onSelectResult ? 'cursor-pointer hover:bg-surface-sunk' : ''} ${
                    isSelected ? 'bg-sim-soft' : ''
                  }`}
                >
                  {keys.map(k => (
                    <td key={k} className="font-code">
                      {String(r.point[k])}
                      {isBase && (
                        <span className="ml-1.5 text-[10px] px-1 border border-tide text-tide">
                          {t('csMaptWorkbench.charts.currentBaseline')}
                        </span>
                      )}
                    </td>
                  ))}
                  <td className="font-code text-right">{r.status ?? 'N/A'}</td>
                  <td style={visual.style} className={`font-code text-right font-medium ${visual.className}`}>
                    {formatMetricVal(val, metric)}
                  </td>
                  <td className="font-code text-right">{ret}</td>
                  <td className="font-code text-right">{dd}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
