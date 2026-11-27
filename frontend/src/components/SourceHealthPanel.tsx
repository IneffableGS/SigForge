import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';
import { Panel } from './ui/Panel';
import { Tag, type TagTone } from './ui/Tag';
import {
  formatAge,
  formatMs,
  normaliseStatus,
  sortRows,
  type SourceHealthReport,
  type SourceHealthRow,
} from '../utils/sourceHealth';

// Unknown and not-probed are neutral, never green.
const STATUS_TONE: Record<string, TagTone> = { OK: 'up', DEGRADED: 'warn', DOWN: 'down' };

const StatusBadge: React.FC<{ status: SourceHealthRow['status'] }> = ({ status }) => {
  const { t } = useI18n();
  const s = normaliseStatus(status);
  return <Tag tone={STATUS_TONE[s] ?? 'neutral'} title={s}>{t(`sourceHealth.status.${s}`)}</Tag>;
};

const noteOf = (r: SourceHealthRow): string =>
  [r.last_error, r.reason, r.detail].filter(Boolean).join(' · ');

/** Status counts and one chip per source; the full table (latency, last success, errors) on demand. */
export const SourceHealthPanel: React.FC = () => {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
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
  const count = (status: string) => rows.filter(r => normaliseStatus(r.status) === status).length;

  return (
    <Panel
      title={t('sourceHealth.title')}
      meta={report ? t('sourceHealth.window', { hours: report.window_hours, age: formatAge(report.newest_probe_at) }) : undefined}
      actions={
        <>
        {report && (
          <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open} className="sf-btn sf-btn-quiet sf-btn-sm">
            {open ? t('market.health.hide') : t('market.health.details')}
          </button>
        )}
        <button
          onClick={load}
          disabled={loading}
          title={t('sourceHealth.refresh')}
          aria-label={t('sourceHealth.refresh')}
          className="sf-btn sf-btn-secondary sf-btn-sm"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
        </button>
        </>
      }
    >
      {error && <div className="sf-notice" data-tone="down">{t('sourceHealth.unavailable', { error })}</div>}
      {report && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-ink-3">
            <span><Tag tone="up">{t('market.health.ok')}</Tag> <span className="tabular-nums text-ink">{count('OK')}</span></span>
            <span><Tag tone="warn">{t('market.health.degraded')}</Tag> <span className="tabular-nums text-ink">{count('DEGRADED')}</span></span>
            <span><Tag tone="down">{t('market.health.down')}</Tag> <span className="tabular-nums text-ink">{count('DOWN')}</span></span>
            <span><Tag>{t('market.health.unknown')}</Tag> <span className="tabular-nums text-ink">{count('UNKNOWN')}</span></span>
            <span><Tag>{t('market.health.notProbed')}</Tag> <span className="tabular-nums text-ink">{count('NOT_PROBED')}</span></span>
          </div>
          <ul className="flex flex-wrap gap-1.5">
            {rows.map(r => (
              <li key={r.source_id}>
                <Tag tone={STATUS_TONE[normaliseStatus(r.status)] ?? 'neutral'} title={noteOf(r) || undefined}>
                  {r.name}
                </Tag>
              </li>
            ))}
          </ul>
        </div>
      )}
      {open && gaps && (
        <p className="text-xs text-ink-3 mb-3">
          {t('sourceHealth.gaps', {
            symbols: gaps.symbols,
            gaps: gaps.gaps,
            minutes: gaps.missing_minutes,
            longest: gaps.longest_gap_minutes ?? '--',
            coverage: gaps.min_coverage_pct ?? '--',
            filled: gaps.trade_gaps_filled,
            age: formatAge(gaps.generated_at),
          })}
        </p>
      )}
      {open && report && (
        <div className="space-y-6 mt-5">
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('sourceHealth.col.source')}</th>
                  <th>{t('sourceHealth.col.type')}</th>
                  <th>{t('sourceHealth.col.status')}</th>
                  <th className="num">{t('sourceHealth.col.availability')}</th>
                  <th className="num">P50</th>
                  <th className="num">P95</th>
                  <th>{t('sourceHealth.col.lastOk')}</th>
                  <th>{t('sourceHealth.col.note')}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(r => (
                  <tr key={r.source_id}>
                    <td className="text-ink-2">{r.name}</td>
                    <td className="text-ink-3">{r.category}</td>
                    <td><StatusBadge status={r.status} /></td>
                    <td className="num text-ink-3 tabular-nums">
                      {r.availability_pct === null || r.availability_pct === undefined ? '--' : `${r.availability_pct}%`}
                    </td>
                    <td className="num text-ink-3 tabular-nums">{formatMs(r.p50_ms)}</td>
                    <td className="num text-ink-3 tabular-nums">{formatMs(r.p95_ms)}</td>
                    <td className="text-ink-3">{formatAge(r.last_ok_at ?? r.updated_at)}</td>
                    <td className="text-ink-3 whitespace-normal break-words max-w-[26rem] text-[12px] leading-relaxed">{noteOf(r)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {observed.length > 0 && (
            <div>
              <h4 className="sf-subhead mb-2">{t('sourceHealth.observed')}</h4>
              <div className="sf-table-scroll">
                <table className="sf-table">
                  <tbody>
                    {observed.map(r => (
                      <tr key={`obs-${r.source_id}`}>
                        <td className="text-ink-2">{r.name}</td>
                        <td><StatusBadge status={r.status} /></td>
                        <td className="num text-ink-3 tabular-nums">{r.availability_pct ?? '--'}%</td>
                        <td className="num text-ink-3 tabular-nums">{formatMs(r.p50_ms)}</td>
                        <td className="text-ink-3">{formatAge(r.last_ok_at)}</td>
                        <td className="text-ink-3 whitespace-normal break-words max-w-[26rem] text-[12px] leading-relaxed">{noteOf(r)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </Panel>
  );
};
