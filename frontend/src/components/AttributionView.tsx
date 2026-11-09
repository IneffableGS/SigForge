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
import { Panel } from './ui/Panel';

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
    <section className="py-4 first:pt-0 last:pb-0 space-y-2">
      <h4 className="sf-subhead">{t(title)}</h4>
      {state.loading && <p className="text-xs text-ink-4">{t('attribution.loading')}</p>}
      {state.error && <p className="sf-notice" data-tone="down">{t('attribution.requestFailed', { error: state.error })}</p>}
      {data && !data.available && <p className="sf-notice" data-tone="warn">{t('attribution.unavailable', { reason: data.reason ?? '--' })}</p>}
      {data?.available && data.rows && (
        <>
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t(keyLabel)}</th>
                  {cols.map(c => (
                    <th key={c.field} className="num">
                      {t(c.label)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.rows.map(r => (
                  <tr key={rowKey(r)}>
                    <td>{rowKey(r)}</td>
                    {cols.map(c => (
                      <td key={c.field} className="num">
                        {cell(r, c.field, c.kind)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[13px] text-ink-4">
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
    <div className="space-y-6">
      <div className="sf-seg">
        {KINDS.map(k => (
          <button
            key={k}
            onClick={() => setKind(k)}
            aria-pressed={kind === k}
          >
            {t(`attribution.kind.${k}`)}
          </button>
        ))}
      </div>
      <Panel>
        <div className="sf-rows">
          {TABLES.map(tb => (
            <AttributionTable
              key={tb.dim}
              title={tb.title}
              keyLabel={tb.keyLabel}
              dim={tb.dim}
              state={states[tb.dim] ?? { loading: true }}
            />
          ))}
          <section className="py-4 last:pb-0 space-y-2">
            <h4 className="sf-subhead">{t('attribution.byFactor')}</h4>
            <p className="sf-notice" data-tone="warn">{t('attribution.factorUnwired')}</p>
          </section>
        </div>
      </Panel>
      <p className="text-[13px] text-ink-4">{t('attribution.readOnly')}</p>
    </div>
  );
};
