import React, { useEffect, useState } from 'react';
import { AlertTriangle, Compass, RefreshCw } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';
import { formatAge } from '../utils/sourceHealth';
import { sortByDistance, stateClass, stateLabel, type RegimeBoard, type RegimeTimeframe } from '../utils/regimeBoard';

const TIMEFRAMES: RegimeTimeframe[] = ['1h', '4h', '1d'];

export const RegimeBoardPanel: React.FC = () => {
  const { t } = useI18n();
  const [timeframe, setTimeframe] = useState<RegimeTimeframe>('4h');
  const [board, setBoard] = useState<RegimeBoard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = async (tf: RegimeTimeframe) => {
    setLoading(true);
    try {
      const res = await apiFetch(`/api/regime/board?timeframe=${tf}`);
      const contentType = res.headers.get('content-type') ?? '';
      if (!res.ok || !contentType.includes('application/json')) {
        setError(`HTTP ${res.status}`);
        setBoard(null);
      } else {
        setBoard(await res.json());
        setError(null);
      }
    } catch (exc) {
      setError(String(exc));
      setBoard(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(timeframe);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [timeframe]);

  const rows = board?.rows ? sortByDistance(board.rows) : [];

  return (
    <div className="bg-surface border border-slate-800 rounded-xl shadow-xl p-5 mb-6">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center space-x-2">
          <Compass className="w-4 h-4 text-cyan-400" />
          <h3 className="text-sm font-semibold text-slate-200">{t('regime.title')}</h3>
          <span className="text-[11px] text-slate-500">
            {t('regime.subtitle')}
            {board?.newest_bar_ts ? t('regime.newestBar', { age: formatAge(board.newest_bar_ts) }) : ''}
            {board?.stale ? t('regime.stale') : ''}
          </span>
        </div>
        <div className="flex items-center space-x-1">
          {TIMEFRAMES.map(tf => (
            <button
              key={tf}
              onClick={() => setTimeframe(tf)}
              className={`text-xs px-2 py-1 rounded-lg ${tf === timeframe ? 'bg-cyan-900 text-cyan-200' : 'bg-slate-800 text-slate-400 hover:bg-slate-700'}`}
            >
              {tf}
            </button>
          ))}
          <button
            onClick={() => load(timeframe)}
            disabled={loading}
            title={t('regime.refresh')}
            aria-label={t('regime.refresh')}
            className="text-xs px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>
      {(error || (board && !board.available)) && (
        <div className="py-3 text-xs flex items-start gap-2.5">
          <AlertTriangle className={`w-4 h-4 mt-px shrink-0 ${error ? 'text-rose-400' : 'text-amber-400'}`} />
          <div className="space-y-1 min-w-0">
            <div className={`font-semibold ${error ? 'text-rose-400' : 'text-amber-300'}`}>{t('regime.unavailable')}</div>
            <div className="max-w-[72ch] text-slate-500">
              <span>{t('regime.reasonLabel')}</span>
              <span className="font-code text-[11px] [overflow-wrap:anywhere]">{error ?? board?.reason ?? '--'}</span>
            </div>
          </div>
        </div>
      )}
      {board?.available && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-slate-500 text-left">
                <th className="pb-1">{t('regime.col.symbol')}</th>
                <th>{t('regime.col.state')}</th>
                <th>{t('regime.col.confidence')}</th>
                <th>{t('regime.col.trendGap')}</th>
                <th>{t('regime.col.range')}</th>
                <th>{t('regime.col.invalidation')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.symbol} className="border-t border-slate-800/60">
                  <td className="py-1 text-slate-300">{r.symbol}</td>
                  <td><span className={`text-[11px] px-1.5 py-0.5 rounded-full ${stateClass(r)}`}>{stateLabel(r)}</span></td>
                  <td className="font-mono text-slate-400">{r.confidence === undefined ? '--' : `${Math.round(r.confidence * 100)}%`}</td>
                  <td className="font-mono text-slate-400">{r.indicators?.trend_gap == null ? '--' : `${(r.indicators.trend_gap * 100).toFixed(2)}%`}</td>
                  <td className="font-mono text-slate-400">{r.indicators?.volatility == null ? '--' : `${(r.indicators.volatility * 100).toFixed(2)}%`}</td>
                  <td className="text-slate-500 truncate max-w-[22rem]">{r.invalidation?.condition ?? r.reason ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
