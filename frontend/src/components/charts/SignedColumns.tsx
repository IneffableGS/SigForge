import React, { useState } from 'react';

import { useElementWidth } from '../../hooks/useMarketData';
import { CHART } from '../../theme/chartPalette';
import { niceTicks } from '../market/charts';

// One series of columns around a zero baseline (a rank IC per period, a mean return per bucket): values may be
// negative, which the market-overview ColumnChart does not draw. Same rules as the other charts: hairline grid,
// one y-axis, the series colour inside the plot only, a hover readout; the sign is read from the side of the
// baseline, not from a colour.

const PAD = { top: 16, right: 12, bottom: 26, left: 52 };
const FONT = { fontFamily: CHART.font, fontSize: 12 };

export const SignedColumns: React.FC<{
  categories: string[];
  values: (number | null)[];
  height?: number;
  yFormat: (v: number) => string;
  valueFormat?: (v: number) => string;
  /** The label under a column; consecutive columns with the same label show it once (years over weekly columns). */
  xLabel?: (category: string) => string;
  /** Write each value at its column's end (a handful of columns only). */
  direct?: boolean;
  ariaLabel: string;
}> = ({ categories, values, height = 180, yFormat, valueFormat = yFormat, xLabel = c => c, direct = false, ariaLabel }) => {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const present = values.filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const n = categories.length;
  const ticks = niceTicks(Math.min(0, ...present), Math.max(0, ...present));
  const yMin = Math.min(ticks[0] ?? 0, 0);
  const yMax = Math.max(ticks[ticks.length - 1] ?? 1, 0);
  const innerW = Math.max(0, width - PAD.left - PAD.right);
  const innerH = height - PAD.top - PAD.bottom;
  const band = n ? innerW / n : 0;
  const barW = Math.max(1, Math.min(24, band - (band > 6 ? 2 : 0.5)));
  const cx = (i: number) => PAD.left + band * (i + 0.5);
  const y = (v: number) => PAD.top + (1 - (v - yMin) / (yMax - yMin || 1)) * innerH;
  const labels = categories.map(xLabel);

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!n || band <= 0) return;
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left - PAD.left;
    setHover(Math.min(n - 1, Math.max(0, Math.floor(px / band))));
  };

  const hovered = hover !== null ? values[hover] : null;
  return (
    <div ref={ref} className="relative w-full" style={{ height }}>
      {width > 0 && n > 0 && present.length > 0 && (
        <svg width={width} height={height} role="img" aria-label={ariaLabel} onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
          {ticks.filter(v => v >= yMin && v <= yMax).map(v => (
            <g key={v}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke={v === 0 ? CHART.axis : CHART.grid} strokeWidth={1} />
              <text x={PAD.left - 8} y={y(v) + 4} textAnchor="end" fill={CHART.text} style={FONT}>{yFormat(v)}</text>
            </g>
          ))}
          {labels.map((label, i) => (label && label !== labels[i - 1] ? (
            <text key={`${label}-${i}`} x={cx(i)} y={height - 6} textAnchor={n > 20 ? 'start' : 'middle'} fill={CHART.text} style={FONT}>{label}</text>
          ) : null))}
          {values.map((v, i) => {
            if (typeof v !== 'number' || !Number.isFinite(v)) return null;
            const top = Math.min(y(0), y(v));
            const h = Math.max(0.75, Math.abs(y(v) - y(0)));
            return (
              <g key={i}>
                <rect x={cx(i) - barW / 2} y={top} width={barW} height={h} rx={barW >= 8 ? 3 : 0} fill={CHART.ma50} opacity={hover === null || hover === i ? 1 : 0.55} />
                {direct && (
                  <text x={cx(i)} y={v >= 0 ? top - 5 : top + h + 14} textAnchor="middle" fill={CHART.label} style={FONT}>{valueFormat(v)}</text>
                )}
              </g>
            );
          })}
        </svg>
      )}
      {hover !== null && typeof hovered === 'number' && Number.isFinite(hovered) && (
        <div
          className="pointer-events-none absolute top-1 z-10 rounded-md border border-line bg-surface px-3 py-2 text-[12px] shadow-sm whitespace-nowrap"
          style={{ left: Math.min(Math.max(cx(hover) + 12, 0), Math.max(0, width - 160)) }}
          role="status"
        >
          <div className="text-ink-3 tabular-nums">{categories[hover]}</div>
          <div className="font-semibold text-ink tabular-nums">{valueFormat(hovered)}</div>
        </div>
      )}
    </div>
  );
};
