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
import { useI18n, type MessageKey } from '../i18n';

const KINDS: AttributionKind[] = ['live_alpha', 'paper_alpha'];

const TABLES: { dim: AttributionDimension; title: MessageKey; keyLabel: MessageKey }[] = [
  { dim: 'by-symbol', title: 'attribution.table.bySymbol', keyLabel: 'attribution.key.symbol' },
  { dim: 'by-regime', title: 'attribution.table.byRegime', keyLabel: 'attribution.key.regime' },
  { dim: 'by-alpha', title: 'attribution.table.byAlpha', keyLabel: 'attribution.key.alpha' },
];

const COLS: { field: string; label: MessageKey; kind: CellKind }[] = [
  { field: 'trades', label: 'attribution.col.trades', kind: 'int' },
  { field: 'wins', label: 'attribution.col.wins', kind: 'int' },
  { field: 'win_rate', label: 'attribution.col.winRate', kind: 'pct' },
  { field: 'total_pnl_pct', label: 'attribution.col.totalPnlPct', kind: 'pct' },
  { field: 'avg_pnl_pct', label: 'attribution.col.avgPnlPct', kind: 'pct' },
  { field: 'total_pnl_usdt', label: 'attribution.col.totalPnlUsdt', kind: 'usdt' },
];

const rowKey = (r: AttributionRow): string => ('key' in r ? r.key : r.alpha_ref);

const cell = (r: AttributionRow, field: string, kind: CellKind): string => {
  const v = (r as unknown as Record<string, unknown>)[field];
  return formatCell(typeof v === 'number' ? v : null, kind);
};

type State = { loading: boolean; data?: AttributionResponse; error?: string };

const AttributionTable: React.FC<{
  title: MessageKey;
  keyLabel: MessageKey;
  state: State;
  dim: AttributionDimension;
}> = ({ title, keyLabel, state, dim }) => {
  const { t } = useI18n();
  const { data } = state;
  // by-alpha has no usdt field: drop the column rather than show a fake value.
  const cols = dim === 'by-alpha' ? COLS.filter(c => c.field !== 'total_pnl_usdt') : COLS;
  return (
    <section className="bg-surface border border-slate-800 rounded-xl shadow-xl p-5 space-y-2">
      <h3 className="text-sm font-bold text-slate-200">{t(title)}</h3>
      {state.loading && <p className="text-xs text-slate-500">{t('attribution.loading')}</p>}
      {state.error && <p className="text-xs text-rose-400">{t('attribution.requestFailed', { error: state.error })}</p>}
      {data && !data.available && <p className="text-xs text-amber-400">{t('attribution.unavailable', { reason: data.reason ?? '--' })}</p>}
      {data?.available && data.rows && (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="text-slate-400">
                  <th className="pr-3 py-1">{t(keyLabel)}</th>
                  {cols.map(c => (
                    <th key={c.field} className="pr-3 py-1">
                      {t(c.label)}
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
          <p className="text-[11px] text-slate-500">
            {t('attribution.footer', {
              records: formatCell(data.total_records, 'int'),
              skipped: formatCell(data.skipped, 'int'),
              source: data.source,
            })}
          </p>
        </>
      )}
    </section>
  );
};

export const AttributionView: React.FC = () => {
  const { t } = useI18n();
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
        {KINDS.map(k => (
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
            {t(`attribution.kind.${k}`)}
          </button>
        ))}
      </div>
      {TABLES.map(tb => (
        <AttributionTable
          key={tb.dim}
          title={tb.title}
          keyLabel={tb.keyLabel}
          dim={tb.dim}
          state={states[tb.dim] ?? { loading: true }}
        />
      ))}
      <section className="bg-surface border border-slate-800 rounded-xl shadow-xl p-5">
        <h3 className="text-sm font-bold text-slate-200">{t('attribution.byFactor')}</h3>
        <p className="text-xs text-amber-400">{t('attribution.factorUnwired')}</p>
      </section>
      <p className="text-[11px] text-slate-500">{t('attribution.readOnly')}</p>
    </div>
  );
};
