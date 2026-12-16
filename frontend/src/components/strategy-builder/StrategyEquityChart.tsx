import React, { useMemo, useState } from 'react';
import { useI18n } from '../../i18n';
import type { EquityPoint } from '../../utils/strategyBuilderApi';

interface Props {
  points: EquityPoint[];
}

function fmtPct(v: number | undefined): string {
  if (v === undefined || !Number.isFinite(v)) return '--';
  const sign = v > 0 ? '+' : '';
  return `${sign}${v.toFixed(2)}%`;
}

function fmtTs(ts: number): string {
  const d = new Date(ts);
  const mm = String(d.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(d.getUTCDate()).padStart(2, '0');
  const hh = String(d.getUTCHours()).padStart(2, '0');
  const mi = String(d.getUTCMinutes()).padStart(2, '0');
  return `${mm}-${dd} ${hh}:${mi} UTC`;
}

export const StrategyEquityChart: React.FC<Props> = ({ points }) => {
  const { t } = useI18n();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const width = 920;
  const topHeight = 200;
  const ddHeight = 82;
  const padL = 56;
  const padR = 16;
  const padT = 16;
  const padB = 22;
  const gapY = 22;
  const totalHeight = padT + topHeight + gapY + ddHeight + padB;
  const plotW = width - padL - padR;

  const geometry = useMemo(() => {
    if (points.length < 2) return null;
    const allRet: number[] = [0];
    let minDd = 0;
    const normDd = (v: number) => (v > 0 ? -v : v);
    for (const p of points) {
      allRet.push(p.returnPct, p.benchmarkReturnPct);
      if (p.cost2xReturnPct !== undefined) allRet.push(p.cost2xReturnPct);
      const dd = normDd(p.drawdownPct);
      if (dd < minDd) minDd = dd;
    }
    const rawMin = Math.min(...allRet);
    const rawMax = Math.max(...allRet);
    const span = Math.max(2, rawMax - rawMin);
    const minY = rawMin - span * 0.08;
    const maxY = rawMax + span * 0.08;
    const ddFloor = Math.min(-2, minDd * 1.15);

    const xOf = (i: number) => padL + (i / (points.length - 1)) * plotW;
    const yRet = (v: number) => padT + ((maxY - v) / (maxY - minY)) * topHeight;
    const ddTop = padT + topHeight + gapY;
    const yDd = (v: number) => ddTop + (normDd(v) / ddFloor) * ddHeight;

    const toPath = (getter: (p: EquityPoint) => number | undefined) => {
      const cmds: string[] = [];
      for (let i = 0; i < points.length; i++) {
        const val = getter(points[i]);
        if (val === undefined || !Number.isFinite(val)) continue;
        cmds.push(`${cmds.length === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yRet(val).toFixed(1)}`);
      }
      return cmds.join(' ');
    };

    const ddLine = points
      .map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yDd(p.drawdownPct).toFixed(1)}`)
      .join(' ');
    const ddArea = `${ddLine} L${xOf(points.length - 1).toFixed(1)},${ddTop.toFixed(1)} L${xOf(0).toFixed(1)},${ddTop.toFixed(1)} Z`;

    const yTicks = [maxY, (maxY + minY) / 2, 0, minY]
      .filter((v, idx, arr) => arr.findIndex(x => Math.abs(x - v) < span * 0.08) === idx)
      .sort((a, b) => b - a);

    const xTickIdx = [0, Math.floor(points.length * 0.33), Math.floor(points.length * 0.66), points.length - 1];

    return {
      xOf,
      yRet,
      yDd,
      ddTop,
      ddFloor,
      path1x: toPath(p => p.returnPct),
      path2x: toPath(p => p.cost2xReturnPct),
      pathBench: toPath(p => p.benchmarkReturnPct),
      ddLine,
      ddArea,
      yTicks,
      xTickIdx,
      zeroY: yRet(0),
    };
  }, [points, plotW]);

  if (!geometry) return null;

  const activePt = hoverIdx !== null ? points[hoverIdx] : points[points.length - 1];
  const activeX = hoverIdx !== null ? geometry.xOf(hoverIdx) : null;

  return (
    <div className="border border-line bg-surface p-3 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2">
        <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.results.chartTitle')}</div>
        <div className="flex flex-wrap items-center gap-3 text-[11px] font-code tabular-nums text-ink-2">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-3 h-0.5 bg-[#0f6a48]" />
            {t('strategyBuilder.results.legendStrat1x')}:{' '}
            <strong className={activePt.returnPct >= 0 ? 'text-up' : 'text-down'}>{fmtPct(activePt.returnPct)}</strong>
          </span>
          {activePt.cost2xReturnPct !== undefined && (
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block w-3 h-0.5 border-t border-dashed border-[#b45309]" />
              {t('strategyBuilder.results.legendStrat2x')}:{' '}
              <strong className={activePt.cost2xReturnPct >= 0 ? 'text-up' : 'text-down'}>
                {fmtPct(activePt.cost2xReturnPct)}
              </strong>
            </span>
          )}
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-3 h-0.5 bg-[#64748b]" />
            {t('strategyBuilder.results.legendBenchmark')}:{' '}
            <strong>{fmtPct(activePt.benchmarkReturnPct)}</strong>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-3 h-2 bg-[#dc2626]/25 border border-[#dc2626]" />
            {t('strategyBuilder.results.legendDrawdown')}:{' '}
            <strong className="text-down">{fmtPct(activePt.drawdownPct)}</strong>
          </span>
          <span className="text-ink-3">{fmtTs(activePt.ts)}</span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${totalHeight}`}
        className="w-full h-auto block select-none"
        onMouseLeave={() => setHoverIdx(null)}
        onMouseMove={e => {
          const rect = e.currentTarget.getBoundingClientRect();
          const relX = ((e.clientX - rect.left) / rect.width) * width;
          const frac = Math.max(0, Math.min(1, (relX - padL) / plotW));
          setHoverIdx(Math.round(frac * (points.length - 1)));
        }}
      >
        {/* Top grid lines & Y labels */}
        {geometry.yTicks.map((tick, idx) => {
          const y = geometry.yRet(tick);
          const isZero = Math.abs(tick) < 0.001;
          return (
            <g key={idx}>
              <line
                x1={padL}
                x2={width - padR}
                y1={y}
                y2={y}
                stroke={isZero ? '#94a3b8' : '#e2e8f0'}
                strokeWidth={isZero ? 1 : 0.75}
                strokeDasharray={isZero ? '3 3' : undefined}
              />
              <text
                x={padL - 6}
                y={y + 3}
                textAnchor="end"
                className="fill-[#64748b] text-[10px] font-code"
              >
                {tick > 0 ? `+${tick.toFixed(1)}%` : `${tick.toFixed(1)}%`}
              </text>
            </g>
          );
        })}

        {/* Benchmark, 2x stress, 1x strategy lines */}
        <path d={geometry.pathBench} fill="none" stroke="#64748b" strokeWidth="1.25" opacity="0.85" />
        {geometry.path2x && (
          <path d={geometry.path2x} fill="none" stroke="#b45309" strokeWidth="1.35" strokeDasharray="4 3" />
        )}
        <path d={geometry.path1x} fill="none" stroke="#0f6a48" strokeWidth="2" />

        {/* Drawdown panel frame & area */}
        <line
          x1={padL}
          x2={width - padR}
          y1={geometry.ddTop}
          y2={geometry.ddTop}
          stroke="#cbd5e1"
          strokeWidth="1"
        />
        <line
          x1={padL}
          x2={width - padR}
          y1={geometry.ddTop + ddHeight}
          y2={geometry.ddTop + ddHeight}
          stroke="#e2e8f0"
          strokeWidth="0.75"
        />
        <text x={padL - 6} y={geometry.ddTop + 8} textAnchor="end" className="fill-[#64748b] text-[10px] font-code">
          0.0%
        </text>
        <text
          x={padL - 6}
          y={geometry.ddTop + ddHeight}
          textAnchor="end"
          className="fill-[#b91c1c] text-[10px] font-code"
        >
          {geometry.ddFloor.toFixed(1)}%
        </text>
        <path d={geometry.ddArea} fill="#dc2626" opacity="0.16" />
        <path d={geometry.ddLine} fill="none" stroke="#dc2626" strokeWidth="1.25" />

        {/* X axis ticks */}
        {geometry.xTickIdx.map((ptIdx, idx) => (
          <text
            key={idx}
            x={geometry.xOf(ptIdx)}
            y={totalHeight - 5}
            textAnchor={idx === 0 ? 'start' : idx === geometry.xTickIdx.length - 1 ? 'end' : 'middle'}
            className="fill-[#64748b] text-[10px] font-code"
          >
            {fmtTs(points[ptIdx].ts).slice(0, 11)}
          </text>
        ))}

        {/* Interactive hover crosshair */}
        {activeX !== null && (
          <g>
            <line
              x1={activeX}
              x2={activeX}
              y1={padT}
              y2={geometry.ddTop + ddHeight}
              stroke="#334155"
              strokeWidth="0.9"
              strokeDasharray="2 2"
            />
            <circle
              cx={activeX}
              cy={geometry.yRet(activePt.returnPct)}
              r="3.5"
              fill="#0f6a48"
              stroke="#ffffff"
              strokeWidth="1.2"
            />
          </g>
        )}
      </svg>
    </div>
  );
};
