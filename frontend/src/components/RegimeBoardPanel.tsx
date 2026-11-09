import React, { useEffect, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';
import { formatAge } from '../utils/sourceHealth';
import { sortByDistance, stateLabel, type RegimeBoard, type RegimeRow, type RegimeTimeframe } from '../utils/regimeBoard';
import { Panel } from './ui/Panel';
import { Tag, type TagTone } from './ui/Tag';

const TIMEFRAMES: RegimeTimeframe[] = ['1h', '4h', '1d'];

const stateTone = (row: RegimeRow): TagTone => {
  if (row.state === 'trending') return row.direction === 'down' ? 'down' : row.direction === 'up' ? 'up' : 'neutral';
  if (row.state === 'high_volatility') return 'warn';
  return 'neutral';
};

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
    <Panel
      title={t('regime.title')}
      meta={
        <>
          {t('regime.subtitle')}
          {board?.newest_bar_ts ? t('regime.newestBar', { age: formatAge(board.newest_bar_ts) }) : ''}
          {board?.stale ? t('regime.stale') : ''}
        </>
      }
      className="mb-6"
      actions={
        <>
          <div className="sf-seg">
            {TIMEFRAMES.map(tf => (
              <button
                key={tf}
                onClick={() => setTimeframe(tf)}
                aria-pressed={tf === timeframe}
              >
                {tf}
              </button>
            ))}
          </div>
          <button
            onClick={() => load(timeframe)}
            disabled={loading}
            title={t('regime.refresh')}
            aria-label={t('regime.refresh')}
            className="sf-btn sf-btn-secondary sf-btn-sm"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
          </button>
        </>
      }
    >
      {(error || (board && !board.available)) && (
        <div className="sf-notice" data-tone={error ? 'down' : 'warn'} role="status">
          <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
          <div className="min-w-0">
            <div className="font-medium">{t('regime.unavailable')}</div>
            <div className="max-w-[72ch] text-ink-3">
              <span>{t('regime.reasonLabel')}</span>
              <span className="font-code text-[11px] [overflow-wrap:anywhere]">{error ?? board?.reason ?? '--'}</span>
            </div>
          </div>
        </div>
      )}
      {board?.available && (
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('regime.col.symbol')}</th>
                <th>{t('regime.col.state')}</th>
                <th className="num">{t('regime.col.confidence')}</th>
                <th className="num">{t('regime.col.trendGap')}</th>
                <th className="num">{t('regime.col.range')}</th>
                <th>{t('regime.col.invalidation')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.symbol}>
                  <td className="text-ink">{r.symbol}</td>
                  <td><Tag tone={stateTone(r)}>{stateLabel(r)}</Tag></td>
                  <td className="num">{r.confidence === undefined ? '--' : `${Math.round(r.confidence * 100)}%`}</td>
                  <td className="num">{r.indicators?.trend_gap == null ? '--' : `${(r.indicators.trend_gap * 100).toFixed(2)}%`}</td>
                  <td className="num">{r.indicators?.volatility == null ? '--' : `${(r.indicators.volatility * 100).toFixed(2)}%`}</td>
                  <td className="text-ink-3 max-w-[22rem] break-words">{r.invalidation?.condition ?? r.reason ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
};
