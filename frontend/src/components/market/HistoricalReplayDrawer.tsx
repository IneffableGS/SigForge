import React, { useCallback, useEffect, useState } from 'react';
import { Download, History, X } from 'lucide-react';
import { useI18n } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { toUiSymbol } from '../../utils/marketWorkbench';

interface HistoricalSnapshotResponse {
  ts: number;
  requestedTs: number;
  asOfBarTime: number | null;
  interval: string;
  serviceStatus?: 'OK' | 'UNAVAILABLE';
  observationMode?: 'HISTORICAL_RECONSTRUCTED';
  coverageStatus?: 'PARTIAL_CLOSED_BARS_ONLY' | 'UNAVAILABLE';
  status: 'HISTORICAL_RECONSTRUCTED' | 'UNAVAILABLE' | 'LIVE';
  universePolicy?: string;
  pitUniverseWarning?: string;
  alignedSymbolCount?: number;
  droppedSymbols?: string[];
  reconstructedFromClosedKlines: true;
  noLookaheadGuarantee: string;
  unavailableLiveFields: string[];
  breadth: { advances: number; declines: number; medianReturnPct: number };
  marketAvgCorr: number | null;
  medianRvAnnPct: number | null;
  rows: Array<{
    symbol: string;
    barCloseTime?: number;
    close: number;
    ret1BarPct: number | null;
    ret24BarPct: number | null;
    rvAnnPct: number | null;
    momentumRank: number | null;
    lowVolRank: number | null;
  }>;
}

interface Props {
  onClose: () => void;
  onSelectSymbol: (uiSymbol: string) => void;
}

const mono = 'font-code tabular-nums';

const PRESETS = [
  { key: 'workbench.replay.preset6h' as const, offsetMs: 6 * 3_600_000, interval: '1h' as const },
  { key: 'workbench.replay.preset24h' as const, offsetMs: 24 * 3_600_000, interval: '1h' as const },
  { key: 'workbench.replay.preset3d' as const, offsetMs: 72 * 3_600_000, interval: '4h' as const },
  { key: 'workbench.replay.preset7d' as const, offsetMs: 7 * 24 * 3_600_000, interval: '4h' as const },
  { key: 'workbench.replay.preset14d' as const, offsetMs: 14 * 24 * 3_600_000, interval: '1d' as const },
];

export const HistoricalReplayDrawer: React.FC<Props> = ({ onClose, onSelectSymbol }) => {
  const { t } = useI18n();
  const [targetTs, setTargetTs] = useState<number>(() => Date.now() - 24 * 3_600_000);
  const [interval, setInterval] = useState<'1h' | '4h' | '1d'>('1h');
  const [data, setData] = useState<HistoricalSnapshotResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSnapshot = useCallback(async (ts: number, tf: string) => {
    setLoading(true);
    try {
      const res = await apiFetch(`/api/market/historical-snapshot?ts=${Math.floor(ts)}&interval=${tf}`, {
        signal: AbortSignal.timeout(14_000),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData((await res.json()) as HistoricalSnapshotResponse);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSnapshot(targetTs, interval);
  }, [loadSnapshot, targetTs, interval]);

  const exportJson = () => {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `sigforge-pit-snapshot-${new Date(data.requestedTs).toISOString().slice(0, 16).replace(/[:T]/g, '-')}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="border border-line-strong bg-surface p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
        <div className="flex items-center gap-2">
          <History className="w-4 h-4 text-tide" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-ink">
            {t('workbench.replay.title')}
          </h3>
          <span className={`text-xs text-warn font-medium ${mono}`}>
            {t('workbench.replay.modeBadge')}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={exportJson} disabled={!data} className="sf-btn sf-btn-secondary sf-btn-sm">
            <Download className="w-3.5 h-3.5" aria-hidden="true" />
            <span>{t('workbench.replay.exportJson')}</span>
          </button>
          <button type="button" onClick={onClose} className="sf-btn sf-btn-quiet sf-btn-sm" aria-label={t('workbench.replay.close')}>
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-1">
          {PRESETS.map(p => (
            <button
              key={p.key}
              type="button"
              onClick={() => {
                setInterval(p.interval);
                setTargetTs(Date.now() - p.offsetMs);
              }}
              className="px-2.5 py-1 border border-line bg-canvas hover:bg-hover text-ink-2 cursor-pointer"
            >
              {t(p.key)}
            </button>
          ))}
        </div>

        <label className="inline-flex items-center gap-1.5 text-ink-3">
          <span>{t('workbench.replay.utcTarget')}</span>
          <input
            type="datetime-local"
            value={new Date(targetTs).toISOString().slice(0, 16)}
            onChange={e => {
              const parsed = Date.parse(e.target.value + ':00Z');
              if (Number.isFinite(parsed)) setTargetTs(parsed);
            }}
            className="sf-field py-1 text-xs"
          />
        </label>

        <div className="sf-seg">
          {(['1h', '4h', '1d'] as const).map(tf => (
            <button key={tf} type="button" onClick={() => setInterval(tf)} aria-pressed={interval === tf}>
              {tf}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="sf-notice" data-tone="down">{error}</div>}

      {data && (
        <>
          <div className="border border-line bg-canvas px-4 py-2.5 text-xs space-y-1">
            <div className="text-ink-2">{data.noLookaheadGuarantee}</div>
            {data.pitUniverseWarning && <div className="text-warn">{data.pitUniverseWarning}</div>}
            <div className="text-ink-4">
              {t('workbench.replay.excludedLivePrefix')}
              {data.unavailableLiveFields.join(' · ')}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-6 text-xs text-ink-3">
            <span>
              {t('workbench.replay.asOfClose')}:{' '}
              <strong className={`${mono} text-ink`}>{data.asOfBarTime ? new Date(data.asOfBarTime).toISOString().slice(0, 16) + ' UTC' : '--'}</strong>
            </span>
            {data.alignedSymbolCount !== undefined && (
              <span>
                {t('workbench.replay.alignedCount')}:{' '}
                <strong className={`${mono} text-ink`}>{data.alignedSymbolCount}</strong>
              </span>
            )}
            <span>
              {t('workbench.replay.breadth')}:{' '}
              <strong className={mono}>
                <span className="text-up">{data.breadth.advances}↑</span> / <span className="text-down">{data.breadth.declines}↓</span>
              </strong>
            </span>
            <span>
              {t('workbench.replay.medianWindow')}:{' '}
              <strong className={`${mono} ${data.breadth.medianReturnPct >= 0 ? 'text-up' : 'text-down'}`}>
                {data.breadth.medianReturnPct > 0 ? '+' : ''}{data.breadth.medianReturnPct}%
              </strong>
            </span>
            <span>
              {t('workbench.replay.avgCorr')}:{' '}
              <strong className={`${mono} text-ink`}>{data.marketAvgCorr !== null ? data.marketAvgCorr.toFixed(3) : '--'}</strong>
            </span>
            <span>
              {t('workbench.replay.medianRv')}:{' '}
              <strong className={`${mono} text-ink`}>{data.medianRvAnnPct !== null ? `${data.medianRvAnnPct}%` : '--'}</strong>
            </span>
          </div>

          <div className="sf-table-scroll max-h-64">
            <table className="sf-table text-[12px]">
              <thead>
                <tr>
                  <th>{t('workbench.replay.colContract')}</th>
                  <th className="num">{t('workbench.replay.colClose')}</th>
                  <th className="num">{t('workbench.replay.colRet1')}</th>
                  <th className="num">{t('workbench.replay.colRetWindow')}</th>
                  <th className="num">{t('workbench.replay.colRv')}</th>
                  <th className="num">{t('workbench.replay.colMomRank')}</th>
                  <th className="num">{t('workbench.replay.colLvRank')}</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map(r => (
                  <tr key={r.symbol}>
                    <td className={mono}>
                      <button
                        type="button"
                        onClick={() => onSelectSymbol(toUiSymbol(r.symbol))}
                        className="text-tide hover:underline font-medium cursor-pointer"
                      >
                        {r.symbol}
                      </button>
                    </td>
                    <td className={`num ${mono} text-ink`}>{r.close >= 10 ? r.close.toFixed(2) : r.close.toPrecision(5)}</td>
                    <td className={`num ${mono} ${(r.ret1BarPct ?? 0) >= 0 ? 'text-up' : 'text-down'}`}>
                      {r.ret1BarPct !== null ? `${r.ret1BarPct > 0 ? '+' : ''}${r.ret1BarPct}%` : '--'}
                    </td>
                    <td className={`num ${mono} ${(r.ret24BarPct ?? 0) >= 0 ? 'text-up' : 'text-down'}`}>
                      {r.ret24BarPct !== null ? `${r.ret24BarPct > 0 ? '+' : ''}${r.ret24BarPct}%` : '--'}
                    </td>
                    <td className={`num ${mono} text-ink-2`}>{r.rvAnnPct !== null ? `${r.rvAnnPct}%` : '--'}</td>
                    <td className={`num ${mono} text-ink-3`}>{r.momentumRank !== null ? `P${Math.round(r.momentumRank)}` : '--'}</td>
                    <td className={`num ${mono} text-ink-3`}>{r.lowVolRank !== null ? `P${Math.round(r.lowVolRank)}` : '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {loading && !data && <p className="sf-empty">{t('workbench.replay.loading')}</p>}
    </section>
  );
};
