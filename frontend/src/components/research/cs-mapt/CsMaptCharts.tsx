import React from 'react';

export interface CurveSeries {
  id: string;
  label: string;
  color: string;
  points: { timestamp_ms: number; equity: number; drawdown?: number }[];
}

const PALETTE = ['#0462d3', '#0d7a50', '#4e41bb', '#9a5c0a'];

export const MultiEquitySvg: React.FC<{
  series: CurveSeries[];
  mode?: 'equity' | 'drawdown';
  emptyText: string;
}> = ({ series, mode = 'equity', emptyText }) => {
  const valid = series.filter(s => s.points.length >= 2);
  if (valid.length === 0) {
    return <p className="sf-empty">{emptyText}</p>;
  }
  const w = 760;
  const h = 240;
  const pad = { l: 58, r: 16, t: 16, b: 28 };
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

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-4 text-[12px] text-ink-2">
        {normalized.map(s => (
          <span key={s.id} className="inline-flex items-center gap-1.5 font-code">
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: s.color }} />
            {s.label} ({s.ys[s.ys.length - 1].toFixed(2)}%)
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto border border-line bg-white" role="img" aria-label={mode}>
        {ticks.map((tk, i) => (
          <g key={i}>
            <line x1={pad.l} x2={w - pad.r} y1={yPos(tk)} y2={yPos(tk)} stroke="#e2e8f0" strokeDasharray="3 3" />
            <text x={pad.l - 6} y={yPos(tk) + 4} textAnchor="end" fontSize="10" fill="#64748b" fontFamily="monospace">
              {tk.toFixed(1)}%
            </text>
          </g>
        ))}
        {normalized.map(s => {
          const n = s.ys.length;
          const d = s.ys
            .map((v, i) => `${i === 0 ? 'M' : 'L'} ${(pad.l + (i / Math.max(1, n - 1)) * innerW).toFixed(1)} ${yPos(v).toFixed(1)}`)
            .join(' ');
          return <path key={s.id} d={d} fill="none" stroke={s.color} strokeWidth={2} />;
        })}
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
            <span className="font-code text-ink truncate" title={label}>{label}</span>
            <div className="h-3 bg-[#f4f5f7] border border-line overflow-hidden">
              <div
                className="h-full"
                style={{ width: `${pct.toFixed(1)}%`, backgroundColor: positive ? '#0d7a50' : '#c22c44' }}
              />
            </div>
            <span className={`font-code text-right ${positive ? 'text-up' : 'text-down'}`}>
              {val >= 0 ? '+' : ''}{val.toFixed(2)}
            </span>
          </div>
        );
      })}
    </div>
  );
};

export const SensitivityHeatmapSvg: React.FC<{
  results: { point: Record<string, unknown>; status?: string; summary?: Record<string, unknown> | null }[];
  emptyText: string;
}> = ({ results, emptyText }) => {
  if (!results || results.length === 0) return <p className="sf-empty">{emptyText}</p>;
  const keys = Object.keys(results[0].point || {});
  const sharpes = results.map(r => Number(r.summary?.sharpe ?? r.summary?.delta_fz0 ?? 0));
  const minV = Math.min(...sharpes);
  const maxV = Math.max(...sharpes);
  const span = Math.max(maxV - minV, 1e-6);

  const toneFor = (v: number) => {
    const t = (v - minV) / span;
    if (t >= 0.66) return 'bg-[#e6f4ee] text-[#0d7a50] border-[#b7e2ce]';
    if (t <= 0.33) return 'bg-[#fbecee] text-[#c22c44] border-[#f2c2ca]';
    return 'bg-[#f4f5f7] text-ink border-line';
  };

  if (keys.length === 2) {
    const [k1, k2] = keys;
    const xVals = Array.from(new Set(results.map(r => String(r.point[k1]))));
    const yVals = Array.from(new Set(results.map(r => String(r.point[k2]))));
    const lookup = new Map<string, { val: number; ret: number }>();
    for (const r of results) {
      const val = Number(r.summary?.sharpe ?? r.summary?.delta_fz0 ?? 0);
      const ret = Number(r.summary?.total_return ?? 0) * 100;
      lookup.set(`${String(r.point[k1])}|${String(r.point[k2])}`, { val, ret });
    }
    return (
      <div className="overflow-x-auto">
        <table className="sf-table text-[12px]">
          <thead>
            <tr>
              <th className="font-code">{k2} \ {k1}</th>
              {xVals.map(xv => <th key={xv} className="font-code text-right">{xv}</th>)}
            </tr>
          </thead>
          <tbody>
            {yVals.map(yv => (
              <tr key={yv}>
                <th className="font-code text-left">{yv}</th>
                {xVals.map(xv => {
                  const cell = lookup.get(`${xv}|${yv}`);
                  if (!cell) return <td key={xv} className="font-code text-right text-ink-3">--</td>;
                  return (
                    <td key={xv} className={`font-code text-right border px-2 py-1.5 ${toneFor(cell.val)}`}>
                      <div>{cell.val.toFixed(3)}</div>
                      <div className="text-[11px] opacity-80">{cell.ret.toFixed(2)}%</div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="sf-table text-[12px]">
        <thead>
          <tr>
            {keys.map(k => <th key={k} className="font-code">{k}</th>)}
            <th className="text-right">Status</th>
            <th className="text-right">Sharpe / ΔFZ0</th>
            <th className="text-right">Total Return</th>
            <th className="text-right">Max DD</th>
          </tr>
        </thead>
        <tbody>
          {results.map((r, idx) => {
            const val = Number(r.summary?.sharpe ?? r.summary?.delta_fz0 ?? 0);
            const ret = r.summary?.total_return != null ? `${(Number(r.summary.total_return) * 100).toFixed(2)}%` : '--';
            const dd = r.summary?.max_drawdown != null ? `${(Number(r.summary.max_drawdown) * 100).toFixed(2)}%` : '--';
            return (
              <tr key={idx}>
                {keys.map(k => <td key={k} className="font-code">{String(r.point[k])}</td>)}
                <td className="font-code text-right">{r.status ?? '--'}</td>
                <td className={`font-code text-right ${toneFor(val)}`}>{val.toFixed(3)}</td>
                <td className="font-code text-right">{ret}</td>
                <td className="font-code text-right">{dd}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
