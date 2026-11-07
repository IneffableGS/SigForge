import React, { useEffect, useState } from 'react';
import { HeartPulse, RefreshCw } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';
import {
  formatAge,
  formatMs,
  normaliseStatus,
  sortRows,
  statusClass,
  type SourceHealthReport,
  type SourceHealthRow,
} from '../utils/sourceHealth';

const StatusBadge: React.FC<{ status: SourceHealthRow['status'] }> = ({ status }) => {
  const s = normaliseStatus(status);
  return <span className={`text-[11px] px-1.5 py-0.5 rounded-full ${statusClass(s)}`}>{s}</span>;
};

export const SourceHealthPanel: React.FC = () => {
  const { t } = useI18n();
  const [report, setReport] = useState<SourceHealthReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiFetch('/api/data-sources/health');
      const contentType = res.headers.get('content-type') ?? '';
      if (!res.ok || !contentType.includes('application/json')) {
        setError(`HTTP ${res.status}`);
        setReport(null);
      } else {
        setReport(await res.json());
        setError(null);
      }
    } catch (exc) {
      setError(String(exc));
      setReport(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const rows = report ? sortRows([...report.local, ...report.sources]) : [];
  const observed = report?.observed ? sortRows(report.observed) : [];
  const gaps = report?.stream_gaps ?? null;

  return (
    <div className="bg-surface border border-slate-800 rounded-xl shadow-xl p-5">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center space-x-2">
          <HeartPulse className="w-4 h-4 text-cyan-400" />
          <h3 className="text-sm font-semibold text-slate-200">{t('sourceHealth.title')}</h3>
          {report && (
            <span className="text-[11px] text-slate-500">
              {t('sourceHealth.window', { hours: report.window_hours, age: formatAge(report.newest_probe_at) })}
            </span>
          )}
        </div>
        <button
          onClick={load}
          disabled={loading}
          title={t('sourceHealth.refresh')}
          aria-label={t('sourceHealth.refresh')}
          className="flex items-center space-x-1 text-xs px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>
      {error && <div className="text-xs text-red-300">{t('sourceHealth.unavailable', { error })}</div>}
      {gaps && (
        <div className="text-[11px] text-slate-400 mb-2">
          {t('sourceHealth.gaps', {
            symbols: gaps.symbols,
            gaps: gaps.gaps,
            minutes: gaps.missing_minutes,
            longest: gaps.longest_gap_minutes ?? '--',
            coverage: gaps.min_coverage_pct ?? '--',
            filled: gaps.trade_gaps_filled,
            age: formatAge(gaps.generated_at),
          })}
        </div>
      )}
      {report && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-slate-500 text-left">
                <th className="pb-1">{t('sourceHealth.col.source')}</th>
                <th>{t('sourceHealth.col.type')}</th>
                <th>{t('sourceHealth.col.status')}</th>
                <th>{t('sourceHealth.col.availability')}</th>
                <th>P50</th>
                <th>P95</th>
                <th>{t('sourceHealth.col.lastOk')}</th>
                <th>{t('sourceHealth.col.note')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.source_id} className="border-t border-slate-800/60">
                  <td className="py-1 text-slate-300">{r.name}</td>
                  <td className="text-slate-500">{r.category}</td>
                  <td><StatusBadge status={r.status} /></td>
                  <td className="font-mono text-slate-400">
                    {r.availability_pct === null || r.availability_pct === undefined ? '--' : `${r.availability_pct}%`}
                  </td>
                  <td className="font-mono text-slate-400">{formatMs(r.p50_ms)}</td>
                  <td className="font-mono text-slate-400">{formatMs(r.p95_ms)}</td>
                  <td className="text-slate-500">{formatAge(r.last_ok_at ?? r.updated_at)}</td>
                  <td className="text-slate-500 truncate max-w-[16rem]">{r.last_error ?? r.reason ?? r.detail ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {observed.length > 0 && (
            <>
              <div className="text-[11px] text-slate-500 mt-3 mb-1">{t('sourceHealth.observed')}</div>
              <table className="w-full text-xs">
                <tbody>
                  {observed.map(r => (
                    <tr key={`obs-${r.source_id}`} className="border-t border-slate-800/60">
                      <td className="py-1 text-slate-300">{r.name}</td>
                      <td><StatusBadge status={r.status} /></td>
                      <td className="font-mono text-slate-400">{r.availability_pct ?? '--'}%</td>
                      <td className="font-mono text-slate-400">{formatMs(r.p50_ms)}</td>
                      <td className="text-slate-500">{formatAge(r.last_ok_at)}</td>
                      <td className="text-slate-500 truncate max-w-[16rem]">{r.last_error ?? ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      )}
    </div>
  );
};
