import React, { useState } from 'react';

import { CHART } from '../../theme/chartPalette';
import { useElementWidth } from '../../hooks/useMarketData';

// Small SVG charts for the market overview (dataviz rules: hairline recessive grid, 2px lines,
// columns <= 24px with a 4px rounded data end and a 2px surface gap, one y-axis, a legend for
// two or more series, a hover readout that lists every series at the pointer).

export interface LineSeries {
  key: string;
  label: string;
  color: string;
  points: { t: number; v: number }[];
}

const PAD = { top: 12, right: 12, bottom: 26, left: 52 };
const FONT = { fontFamily: CHART.font, fontSize: 12 };

export function niceTicks(min: number, max: number, count = 4): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [];
  if (max === min) {
    const pad = Math.abs(max) * 0.1 || 1;
    min -= pad;
    max += pad;
  }
  const raw = (max - min) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) ?? 10 * mag;
  const start = Math.floor(min / step) * step;
  const ticks: number[] = [];
  for (let v = start; v <= max + step * 0.5; v += step) ticks.push(Number(v.toFixed(10)));
  return ticks;
}

export const Legend: React.FC<{ items: { label: string; color: string; kind?: 'line' | 'rect' }[] }> = ({ items }) => (
  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-ink-3">
    {items.map(i => (
      <span key={i.label} className="inline-flex items-center gap-1.5">
        {i.kind === 'line' ? (
          <span className="inline-block w-3.5 h-0.5 rounded-full" style={{ background: i.color }} aria-hidden="true" />
        ) : (
          <span className="inline-block w-2.5 h-2.5 rounded-[3px]" style={{ background: i.color }} aria-hidden="true" />
        )}
        {i.label}
      </span>
    ))}
  </div>
);

const Tooltip: React.FC<{ x: number; width: number; title: string; rows: { label: string; value: string; color: string }[] }> = ({ x, width, title, rows }) => {
  const left = Math.min(Math.max(x + 12, 0), Math.max(0, width - 200));
  return (
    <div
      className="pointer-events-none absolute top-1 z-10 min-w-[10rem] rounded-md border border-line bg-surface px-3 py-2 text-[12px] shadow-sm"
      style={{ left }}
      role="status"
    >
      <div className="text-ink-3 mb-1 tabular-nums">{title}</div>
      {rows.map(r => (
        <div key={r.label} className="flex items-center justify-between gap-3">
          <span className="inline-flex items-center gap-1.5 text-ink-3">
            <span className="inline-block w-3 h-0.5 rounded-full" style={{ background: r.color }} aria-hidden="true" />
            {r.label}
          </span>
          <span className="font-semibold text-ink tabular-nums">{r.value}</span>
        </div>
      ))}
    </div>
  );
};

/** Multi-series line chart over shared timestamps; optional reference line (e.g. a 1.0 ratio). */
export const LineChart: React.FC<{
  series: LineSeries[];
  height?: number;
  yFormat: (v: number) => string;
  xFormat: (t: number) => string;
  reference?: { value: number; label: string };
  /** Single-series wash under the line. */
  area?: boolean;
  yDomain?: [number, number];
  ariaLabel: string;
}> = ({ series, height = 200, yFormat, xFormat, reference, area, yDomain, ariaLabel }) => {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const base = series.find(s => s.points.length)?.points ?? [];
  const all = series.flatMap(s => s.points.map(p => p.v)).concat(reference ? [reference.value] : []);
  const ticks = yDomain ? niceTicks(yDomain[0], yDomain[1]) : niceTicks(Math.min(...all), Math.max(...all));
  const yMin = yDomain ? yDomain[0] : ticks[0];
  const yMax = yDomain ? yDomain[1] : ticks[ticks.length - 1];
  const innerW = Math.max(0, width - PAD.left - PAD.right);
  const innerH = height - PAD.top - PAD.bottom;
  const tMin = base[0]?.t ?? 0;
  const tMax = base[base.length - 1]?.t ?? 1;
  const x = (t: number) => PAD.left + (tMax === tMin ? innerW / 2 : ((t - tMin) / (tMax - tMin)) * innerW);
  const y = (v: number) => PAD.top + (1 - (v - yMin) / (yMax - yMin || 1)) * innerH;
  const xLabelEvery = Math.max(1, Math.ceil(base.length / Math.max(1, Math.floor(innerW / 90))));

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!base.length) return;
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
    let best = 0;
    base.forEach((p, i) => {
      if (Math.abs(x(p.t) - px) < Math.abs(x(base[best].t) - px)) best = i;
    });
    setHover(best);
  };

  return (
    <div ref={ref} className="relative w-full" style={{ height }}>
      {width > 0 && base.length > 0 && (
        <svg width={width} height={height} role="img" aria-label={ariaLabel} onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
          {ticks.filter(v => v >= yMin && v <= yMax).map(v => (
            <g key={v}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke={CHART.grid} strokeWidth={1} />
              <text x={PAD.left - 8} y={y(v) + 4} textAnchor="end" fill={CHART.text} style={FONT}>{yFormat(v)}</text>
            </g>
          ))}
          {reference && (
            <g>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(reference.value)} y2={y(reference.value)} stroke={CHART.midline} strokeWidth={1} />
              <text x={width - PAD.right} y={y(reference.value) - 4} textAnchor="end" fill={CHART.label} style={FONT}>{reference.label}</text>
            </g>
          )}
          {base.map((p, i) => (i % xLabelEvery === 0 ? (
            <text key={p.t} x={x(p.t)} y={height - 6} textAnchor="middle" fill={CHART.text} style={FONT}>{xFormat(p.t)}</text>
          ) : null))}
          {series.map(s => {
            if (!s.points.length) return null;
            const d = s.points.map((p, i) => `${i ? 'L' : 'M'}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join('');
            return (
              <g key={s.key}>
                {area && series.length === 1 && (
                  <path d={`${d}L${x(s.points[s.points.length - 1].t)},${PAD.top + innerH}L${x(s.points[0].t)},${PAD.top + innerH}Z`} fill={s.color} opacity={0.1} />
                )}
                <path d={d} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
              </g>
            );
          })}
          {hover !== null && base[hover] && (
            <g>
              <line x1={x(base[hover].t)} x2={x(base[hover].t)} y1={PAD.top} y2={PAD.top + innerH} stroke={CHART.crosshair} strokeWidth={1} />
              {series.map(s => {
                const p = s.points.find(q => q.t === base[hover].t);
                return p ? <circle key={s.key} cx={x(p.t)} cy={y(p.v)} r={4} fill={s.color} stroke={CHART.background} strokeWidth={2} /> : null;
              })}
            </g>
          )}
        </svg>
      )}
      {hover !== null && base[hover] && (
        <Tooltip
          x={x(base[hover].t)}
          width={width}
          title={xFormat(base[hover].t)}
          rows={series.map(s => {
            const p = s.points.find(q => q.t === base[hover].t);
            return { label: s.label, value: p ? yFormat(p.v) : '--', color: s.color };
          })}
        />
      )}
    </div>
  );
};

export interface ColumnSeries {
  key: string;
  label: string;
  color: string;
  values: number[];
}

/**
 * Columns per category, stacked or side by side. `positions` (numeric, increasing) place `markers`
 * between categories by interpolation (an index price between two strikes).
 */
export const ColumnChart: React.FC<{
  categories: string[];
  series: ColumnSeries[];
  stacked?: boolean;
  height?: number;
  yFormat: (v: number) => string;
  valueFormat?: (v: number) => string;
  positions?: number[];
  markers?: { value: number; label: string }[];
  ariaLabel: string;
}> = ({ categories, series, stacked = false, height = 220, yFormat, valueFormat = yFormat, positions, markers = [], ariaLabel }) => {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const n = categories.length;
  const totals = categories.map((_, i) => (stacked ? series.reduce((a, s) => a + (s.values[i] ?? 0), 0) : Math.max(...series.map(s => s.values[i] ?? 0))));
  const ticks = niceTicks(0, Math.max(1e-9, ...totals));
  const yMax = ticks[ticks.length - 1] || 1;
  const innerW = Math.max(0, width - PAD.left - PAD.right);
  const innerH = height - PAD.top - PAD.bottom;
  const band = n ? innerW / n : 0;
  const groupW = Math.min(stacked ? 24 : 24 * series.length + 2 * (series.length - 1), band * 0.8);
  const barW = stacked ? groupW : Math.max(1, (groupW - 2 * (series.length - 1)) / series.length);
  const y = (v: number) => PAD.top + (1 - v / yMax) * innerH;
  const cx = (i: number) => PAD.left + band * (i + 0.5);
  const labelEvery = Math.max(1, Math.ceil(n / Math.max(1, Math.floor(innerW / 64))));
  const markerX = (value: number): number | null => {
    if (!positions || positions.length < 2) return null;
    if (value < positions[0] || value > positions[positions.length - 1]) return null;
    const j = positions.findIndex(p => p >= value);
    if (j <= 0) return cx(0);
    const f = (value - positions[j - 1]) / (positions[j] - positions[j - 1]);
    return cx(j - 1) + f * band;
  };

  // A column with a 4px rounded data end and a square base.
  const column = (x0: number, w: number, top: number, bottom: number, rounded: boolean) => {
    const h = Math.max(0, bottom - top);
    if (h <= 0) return '';
    const r = rounded ? Math.min(4, w / 2, h) : 0;
    return `M${x0},${bottom}V${top + r}Q${x0},${top} ${x0 + r},${top}H${x0 + w - r}Q${x0 + w},${top} ${x0 + w},${top + r}V${bottom}Z`;
  };

  return (
    <div ref={ref} className="relative w-full" style={{ height }}>
      {width > 0 && n > 0 && (
        <svg width={width} height={height} role="img" aria-label={ariaLabel} onPointerLeave={() => setHover(null)}>
          {ticks.map(v => (
            <g key={v}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke={v === 0 ? CHART.axis : CHART.grid} strokeWidth={1} />
              <text x={PAD.left - 8} y={y(v) + 4} textAnchor="end" fill={CHART.text} style={FONT}>{yFormat(v)}</text>
            </g>
          ))}
          {categories.map((c, i) => {
            const left = cx(i) - groupW / 2;
            let acc = 0;
            const visible = series.filter(s => (s.values[i] ?? 0) > 0);
            const topKey = visible.length ? visible[visible.length - 1].key : null;
            return (
              // the position keeps the key unique: hourly labels ("11:00") repeat across days
              <g key={`${i}-${c}`} onPointerEnter={() => setHover(i)}>
                <rect x={cx(i) - band / 2} y={PAD.top} width={band} height={innerH} fill={hover === i ? 'rgb(20 20 20 / 0.035)' : 'transparent'} />
                {series.map((s, k) => {
                  const v = s.values[i] ?? 0;
                  if (v <= 0) return null;
                  if (stacked) {
                    const bottom = y(acc) - (acc > 0 ? 2 : 0);
                    acc += v;
                    return <path key={s.key} d={column(left, barW, y(acc), bottom, s.key === topKey)} fill={s.color} />;
                  }
                  return <path key={s.key} d={column(left + k * (barW + 2), barW, y(v), y(0), true)} fill={s.color} />;
                })}
                {i % labelEvery === 0 && (
                  <text x={cx(i)} y={height - 6} textAnchor="middle" fill={CHART.text} style={FONT}>{c}</text>
                )}
              </g>
            );
          })}
          {markers.map(m => {
            const mx = markerX(m.value);
            if (mx === null) return null;
            return (
              <g key={m.label}>
                <line x1={mx} x2={mx} y1={PAD.top} y2={PAD.top + innerH} stroke={CHART.crosshair} strokeWidth={1} />
                <text x={mx + 4} y={PAD.top + 10} fill={CHART.label} style={FONT}>{m.label}</text>
              </g>
            );
          })}
        </svg>
      )}
      {hover !== null && (
        <Tooltip
          x={cx(hover)}
          width={width}
          title={categories[hover]}
          rows={series.map(s => ({ label: s.label, value: valueFormat(s.values[hover] ?? 0), color: s.color }))}
        />
      )}
    </div>
  );
};
