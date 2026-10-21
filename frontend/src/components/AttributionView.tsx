import React, { useEffect, useState } from 'react';
import {
  fetchAttribution,
  formatCell,
  type AttributionDimension,
  type AttributionKind,
  type AttributionResponse,
  type AttributionRow,
  type CellKind,
} from '../utils/attribution';

const KIND_LABEL: Record<AttributionKind, string> = {
  live_alpha: '成交（execution truth，含 testnet/demo）',
  paper_alpha: 'Paper（非经济真相）',
};

const TABLES: { dim: AttributionDimension; title: string; keyLabel: string }[] = [
  { dim: 'by-symbol', title: '按标的', keyLabel: 'Symbol' },
  { dim: 'by-regime', title: '按市场状态', keyLabel: 'Regime' },
  { dim: 'by-alpha', title: '按 Alpha', keyLabel: 'Alpha' },
];

const COLS: { field: string; label: string; kind: CellKind }[] = [
  { field: 'trades', label: 'Trades', kind: 'int' },
  { field: 'wins', label: 'Wins', kind: 'int' },
  { field: 'win_rate', label: 'Win rate', kind: 'pct' },
  { field: 'total_pnl_pct', label: 'Total PnL %', kind: 'pct' },
  { field: 'avg_pnl_pct', label: 'Avg PnL %', kind: 'pct' },
  { field: 'total_pnl_usdt', label: 'Total PnL USDT', kind: 'usdt' },
];

const rowKey = (r: AttributionRow): string => ('key' in r ? r.key : r.alpha_ref);

const cell = (r: AttributionRow, field: string, kind: CellKind): string => {
  const v = (r as unknown as Record<string, unknown>)[field];
  return formatCell(typeof v === 'number' ? v : null, kind);
};

type State = { loading: boolean; data?: AttributionResponse; error?: string };

const AttributionTable: React.FC<{
  title: string;
  keyLabel: string;
  state: State;
  dim: AttributionDimension;
}> = ({ title, keyLabel, state, dim }) => {
  const { data } = state;
  // by-alpha has no usdt field: drop the column rather than show a fake value.
  const cols = dim === 'by-alpha' ? COLS.filter(c => c.field !== 'total_pnl_usdt') : COLS;
  return (
    <section className="bg-slate-900/60 border border-slate-800 rounded-lg p-4 space-y-2">
      <h3 className="text-sm font-bold text-slate-200">{title}</h3>
      {state.loading && <p className="text-xs text-slate-500">加载中…</p>}
      {state.error && <p className="text-xs text-rose-400">请求失败：{state.error}</p>}
      {data && !data.available && <p className="text-xs text-amber-400">不可用：{data.reason ?? '--'}</p>}
      {data?.available && data.rows && (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="text-slate-400">
                  <th className="pr-3 py-1">{keyLabel}</th>
                  {cols.map(c => (
                    <th key={c.field} className="pr-3 py-1">
                      {c.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="text-slate-200">
                {data.rows.map(r => (
                  <tr key={rowKey(r)} className="border-t border-slate-800">
                    <td className="pr-3 py-1">{rowKey(r)}</td>
                    {cols.map(c => (
                      <td key={c.field} className="pr-3 py-1">
                        {cell(r, c.field, c.kind)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[10px] text-slate-500">
            records {formatCell(data.total_records, 'int')} · skipped {formatCell(data.skipped, 'int')} · source{' '}
            {data.source}
          </p>
        </>
      )}
    </section>
  );
};

export const AttributionView: React.FC = () => {
  const [kind, setKind] = useState<AttributionKind>('live_alpha');
  const [states, setStates] = useState<Record<string, State>>({});

  useEffect(() => {
    let cancelled = false;
    setStates({});
    TABLES.forEach(({ dim }) => {
      setStates(s => ({ ...s, [dim]: { loading: true } }));
      fetchAttribution(dim, kind)
        .then(data => {
          if (!cancelled) setStates(s => ({ ...s, [dim]: { loading: false, data } }));
        })
        .catch(e => {
          if (!cancelled)
            setStates(s => ({
              ...s,
              [dim]: { loading: false, error: e instanceof Error ? e.message : String(e) },
            }));
        });
    });
    return () => {
      cancelled = true;
    };
  }, [kind]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {(Object.keys(KIND_LABEL) as AttributionKind[]).map(k => (
          <button
            key={k}
            onClick={() => setKind(k)}
            aria-pressed={kind === k}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold border ${
              kind === k
                ? 'bg-cyan-950 text-cyan-300 border-cyan-800'
                : 'bg-slate-900/60 text-slate-400 border-slate-800/80'
            }`}
          >
            {KIND_LABEL[k]}
          </button>
        ))}
      </div>
      {TABLES.map(t => (
        <AttributionTable
          key={t.dim}
          title={t.title}
          keyLabel={t.keyLabel}
          dim={t.dim}
          state={states[t.dim] ?? { loading: true }}
        />
      ))}
      <section className="bg-slate-900/60 border border-slate-800 rounded-lg p-4">
        <h3 className="text-sm font-bold text-slate-200">按因子</h3>
        <p className="text-xs text-amber-400">未接线：成交记录无因子标签</p>
      </section>
      <p className="text-[10px] text-slate-500">只读归因，不参与任何门禁或授权。</p>
    </div>
  );
};
