import React from 'react';
import { AlertTriangle, ChevronDown, RefreshCw } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { useResearchWorkflow } from '../hooks/useResearchObjects';
import { useResearchRegistries, type ConfirmatoryTest, type DataUsageEntry } from '../hooks/useResearchRegistries';
import { useScreening } from '../hooks/useScreening';
import { isNum } from '../utils/math';
import {
  NO_DATA,
  decisionKind,
  decisionTone,
  isoMinute,
  linkedObjectHref,
  type WorkflowHypothesis,
} from '../utils/researchObjects';
import { unitProgress, unitStateLabel, unitTone } from '../utils/screening';
import { PROGRAMME_START, liveHypotheses, splitTests } from '../utils/validationViews';
import { HypothesisSection } from './hypotheses/HypothesisSection';
import { Go } from './ui/Go';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { StageLine } from './ui/StageLine';
import { Tag, type TagTone } from './ui/Tag';

// Hypotheses & validation (#/research/validation): the hypothesis form and records, the hypothesis table, the
// forward units in evaluation, the confirmatory test register and the data usage register. The only writes are
// the hypothesis records (HypothesisSection); the rest reads GET /api/research/workflow, /api/research/screening,
// /confirmatory-tests, /data-usage. A value that cannot be read is "--".
// Owner 2026-11-11: the old ledger section is gone, and old records are no longer listed. The registers
// themselves keep every record: the confirmatory entries all count as trials, the usage rows guard holdouts.

const LEVEL_TAG: Record<'ok' | 'warn' | 'bad' | 'missing', TagTone> = { ok: 'up', warn: 'warn', bad: 'down', missing: 'neutral' };
const criterionTone = (status: string): TagTone => (status === 'PASS' ? 'up' : status === 'FAIL' ? 'down' : 'neutral');
const bps1 = (v: unknown): string | null => (isNum(v) ? v.toFixed(1) : null);
/** "2020-01-02 → 2023-05-31, 2023-08-03 → 2025-09-30" from recorded holdout segments. */
const segmentsText = (segments: [string, string][] | null | undefined): string =>
  Array.isArray(segments) && segments.length ? segments.map(([a, b]) => `${a} → ${b}`).join(', ') : NO_DATA;

const KNOWN_STAGE_CODES = [
  'IN_LIBRARY', 'SCREENED', 'PENDING_PREREGISTRATION', 'PREREGISTERED', 'LAPSED', 'DECLINED',
  'IN_SCOPE', 'EVALUATED', 'DECLARED', 'WAITING', 'FINAL', 'WITHDRAWN', 'EVIDENCE_MISSING', 'OPEN', 'QUANTIFIED',
  'NO_PATH',
];

const BRIEF_IDS = new Set([
  'MOM-28D-1W', 'REV-7D-1W', 'LOWVOL-28D-1W', 'SIZE-QV90-1W', 'ILLIQ-28D-1W', 'FUNDING-7D-1W',
  'OI-CHG-7D-1W', 'TAKER-7D-1W', 'ACCOUNT-LS-7D-1W', 'TOPTRADER-7D-1W', 'MOM-14D-1W', 'HIGH-365D-1W',
  'MAX-28D-1W', 'ABNVOL-70D-1W', 'IVOL-28D-1W', 'SKEW-28D-1W', 'H-OICONF-4H', 'H-FUND-4H',
  'H-HLPOS-24H', 'H-LOWVOL-1W', 'H-XREV-4H', 'H-OFLOW-1H', 'H-TAKER-4H',
]);

export const HypothesisValidationView: React.FC<{}> = () => {
  const { locale, t } = useI18n();
  const wf = useResearchWorkflow();
  const screening = useScreening();
  const registries = useResearchRegistries();

  const hypotheses = liveHypotheses(wf.data?.hypotheses ?? null);
  const tests = splitTests(registries.tests.items);
  const units = screening.data?.units ?? null;
  const waiting = units ? units.filter(u => u.state === 'WAITING').length : null;
  const withdrawn = units ? units.filter(u => u.state === 'WITHDRAWN').length : null;
  const kindCount = (k: WorkflowHypothesis['kind']) => (hypotheses ? hypotheses.filter(h => h.kind === k).length : null);
  const checkedAt = screening.data?.units_checked_utc ? isoMinute(screening.data.units_checked_utc) : null;
  const loading = wf.loading || screening.loading;

  const reload = () => {
    void wf.refresh();
    void screening.refresh();
  };

  const stageLabel = (code: string | null): string => {
    if (!code) return NO_DATA;
    const norm = code.replace(' ', '_');
    return KNOWN_STAGE_CODES.includes(norm) ? t(`validation.hypotheses.stage.${norm}` as MessageKey) : code;
  };

  const verdictCell = (h: WorkflowHypothesis): React.ReactNode => {
    if (!h.verdict) return NO_DATA;
    if (h.kind === 'strategy') {
      const kind = decisionKind(h.verdict);
      const label =
        kind && kind !== 'other' ? t(`validation.hypotheses.verdict.${kind}` as MessageKey) : h.verdict;
      return (
        <Tag tone={decisionTone(kind)} title={h.verdict}>
          {label}
        </Tag>
      );
    }
    if (h.kind === 'factor' && (h.verdict === 'PASSED' || h.verdict === 'NOT_PASSED')) {
      return <Tag>{t(`validation.hypotheses.verdict.${h.verdict}` as MessageKey)}</Tag>;
    }
    return <Tag title={h.verdict}>{h.verdict}</Tag>;
  };

  const quantifiedCell = (h: WorkflowHypothesis): React.ReactNode => {
    const q = h.quantified_as;
    if (!q?.id) return NO_DATA;
    const href = linkedObjectHref(q.type, q.id);
    return href ? <Go to={href} arrow={false} className="font-code">{q.id}</Go> : <code className="font-code">{q.id}</code>;
  };

  const priorCell = (h: WorkflowHypothesis): React.ReactNode => {
    if (h.literature.length > 0) {
      return (
        <div className="flex flex-wrap gap-x-3 gap-y-1">
          {h.literature.map(id => (
            <Go key={id} to="#/research/literature" arrow={false} wrap className="font-code">
              {id}
            </Go>
          ))}
        </div>
      );
    }
    if (h.record) return <code className="font-code text-[12px] text-ink-3 break-all">{h.record}</code>;
    // a source that is not a paper of the library (a video, a book, an observation): its note, marked as such
    if (h.other_sources && h.other_sources.length > 0) {
      return <span className="text-[12px] text-ink-3 break-words">{t('validation.otherSource', { text: h.other_sources.map(s => s.note).join('; ') })}</span>;
    }
    return NO_DATA;
  };

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('validation.title')}
        lede={t('validation.lede')}
        actions={
          <button type="button" onClick={reload} disabled={loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{loading ? t('common.research.reading') : t('common.research.reload')}</span>
          </button>
        }
      >
        <StageLine stage={t('validation.stage.name')} input={t('validation.stage.input')} output={t('validation.stage.output')} />
        {(wf.error || screening.error) && (
          <div className="sf-notice flex-col gap-1" data-tone="down" role="alert">
            {wf.error && (
              <span className="flex items-start gap-2 break-all">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                {t('validation.readFailed', { what: t('validation.what.workflow'), error: wf.error })}
              </span>
            )}
            {screening.error && (
              <span className="flex items-start gap-2 break-all">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                {t('validation.readFailed', { what: t('validation.what.screening'), error: screening.error })}
              </span>
            )}
          </div>
        )}
        <Readout label={t('validation.title')}>
          <ReadoutItem lead label={t('validation.rail.evaluating')} value={waiting ?? NO_DATA} note={t('validation.rail.evaluatingNote', { at: checkedAt })} />
          <ReadoutItem label={t('validation.rail.withdrawn')} value={withdrawn ?? NO_DATA} note={t('validation.rail.withdrawnNote')} />
          <ReadoutItem
            label={t('validation.rail.tests')}
            value={registries.tests.source === null && registries.tests.items.length === 0 ? NO_DATA : registries.tests.items.length}
            note={t('validation.rail.testsNote')}
          />
          <ReadoutItem
            label={t('validation.rail.hypotheses')}
            value={hypotheses ? hypotheses.length : NO_DATA}
            note={t('validation.rail.hypothesesNote', { factor: kindCount('factor'), strategy: kindCount('strategy'), unit: kindCount('unit') })}
          />
        </Readout>
      </ScreenHead>

      <HypothesisSection onChanged={() => void wf.refresh()} />

      <Panel title={t('validation.hypotheses.title')} meta={t('validation.hypotheses.meta')} className="min-w-0">
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('validation.hypotheses.col.statement')}</th>
                <th>{t('validation.hypotheses.col.kind')}</th>
                <th>{t('validation.hypotheses.col.prior')}</th>
                <th>{t('validation.hypotheses.col.quantified')}</th>
                <th>{t('validation.hypotheses.col.stage')}</th>
                <th>{t('validation.hypotheses.col.verdict')}</th>
              </tr>
            </thead>
            <tbody>
              {hypotheses === null && (
                <tr>
                  <td colSpan={6} className="text-ink-3">{NO_DATA}</td>
                </tr>
              )}
              {hypotheses !== null && hypotheses.length === 0 && (
                <tr>
                  <td colSpan={6} className="text-ink-3">{t('validation.hypotheses.empty')}</td>
                </tr>
              )}
              {(hypotheses ?? []).map(h => {
                const showZhBrief = locale === 'zh-CN' && BRIEF_IDS.has(h.id);
                return (
                  <tr key={`${h.kind}:${h.id}`}>
                    <td className="min-w-[14rem]">
                      <div>
                        {h.kind === 'unit' ? <code className="font-code">{h.id}</code> : (h.statement ?? NO_DATA)}
                        {h.recorded && <code className="ml-2 font-code text-[12px] text-ink-4">{h.id}</code>}
                      </div>
                      {showZhBrief && (
                        <p className="m-0 mt-1 text-[12px] leading-snug text-ink-3">
                          {t(`validation.hypotheses.briefs.${h.id}` as MessageKey)}
                        </p>
                      )}
                    </td>
                  <td className="whitespace-nowrap text-ink-3">
                    {['factor', 'strategy', 'unit'].includes(h.kind) ? t(`validation.hypotheses.kind.${h.kind}` as MessageKey) : h.kind}
                  </td>
                  <td className="min-w-[10rem]">{priorCell(h)}</td>
                  <td className="whitespace-nowrap">{quantifiedCell(h)}</td>
                  <td className="whitespace-nowrap">{stageLabel(h.stage)}</td>
                  <td>{verdictCell(h)}</td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title={t('validation.units.title')} meta={t('validation.units.meta', { at: checkedAt })} className="min-w-0">
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('validation.units.col.unit')}</th>
                <th>{t('validation.units.col.status')}</th>
                <th>{t('validation.units.col.progress')}</th>
                <th>{t('validation.units.col.projected')}</th>
                <th>{t('validation.units.col.verdict')}</th>
              </tr>
            </thead>
            <tbody>
              {units === null && (
                <tr>
                  <td colSpan={5} className="text-ink-3">{NO_DATA}</td>
                </tr>
              )}
              {units !== null && units.length === 0 && (
                <tr>
                  <td colSpan={5} className="text-ink-3">{t('validation.units.empty')}</td>
                </tr>
              )}
              {(units ?? []).map(u => {
                const p = unitProgress(u);
                return (
                  <tr key={u.unit_id}>
                    <td className="text-ink">{u.unit_id}</td>
                    <td>
                      <Tag tone={LEVEL_TAG[unitTone(u)]}>{unitStateLabel(u.state)}</Tag>
                    </td>
                    <td>
                      {p === null ? (
                        NO_DATA
                      ) : (
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-32 overflow-hidden rounded bg-inset">
                            <div className="h-1.5 w-full origin-left bg-ink-3" style={{ transform: `scaleX(${p.toFixed(3)})` }} />
                          </div>
                          <span>{`${u.progress}/${u.required}`}</span>
                        </div>
                      )}
                    </td>
                    <td>{u.projected_completion ?? NO_DATA}</td>
                    <td>{u.verdict ?? (u.amendment ? t('validation.units.withdrawn', { amendment: u.amendment }) : NO_DATA)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      {/* Confirmatory tests: each pre-registered unit's single evaluation (the DSR trial count) */}
      <Panel title={t('validation.tests.title')} meta={t('validation.tests.meta')} className="min-w-0">
        <div className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h4 className="sf-subhead">{t('validation.programme.testsTitle', { n: tests.current.length })}</h4>
            <span className="text-[13px] text-ink-3">{t('validation.programme.testsNote')}</span>
          </div>
          {registries.tests.items.length === 0 && (
            <p className="text-[13px] text-ink-3">
              {t('validation.programme.unavailable', { detail: registries.tests.detail ?? registries.tests.source })}
            </p>
          )}
          <ul className="sf-rows">
            {tests.current.map((test: ConfirmatoryTest) => (
              <li key={test.unit_id} className="py-3 first:pt-0 text-xs space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-code font-semibold text-ink break-all">{test.unit_id}</span>
                  <span className="text-[13px] text-ink-3">{test.evaluated ?? NO_DATA}</span>
                </div>
                <p className="text-[13px] text-ink-2 leading-relaxed">{test.verdict ?? NO_DATA}</p>
                {test.holdout && (
                  <div className="space-y-1.5 pt-1">
                    <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-1.5 text-[13px]">
                      <div className="sm:col-span-2">
                        <dt className="text-ink-3">{t('validation.programme.oosWindow')}</dt>
                        <dd className="font-code text-ink">{segmentsText(test.holdout.segments)}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-3">{t('validation.programme.periods')}</dt>
                        <dd className="font-code text-ink">
                          {t('validation.programme.periodsValue', { n: test.holdout.n_periods, h: test.holdout.period_hours })}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-ink-3">{t('validation.programme.sharpe')}</dt>
                        <dd className="font-code text-ink">{bps1(test.holdout.sharpe_annualized) ?? NO_DATA}</dd>
                      </div>
                      <div className="sm:col-span-2">
                        <dt className="text-ink-3">{t('validation.programme.netMean')}</dt>
                        <dd className="font-code text-ink">
                          {t('validation.programme.netValue', {
                            mean: bps1(test.holdout.net_mean_bps),
                            lo: bps1(test.holdout.net_ci_low_bps),
                            hi: bps1(test.holdout.net_ci_high_bps),
                          })}
                        </dd>
                      </div>
                    </dl>
                    {test.holdout.criteria && (
                      <div className="flex flex-wrap gap-1.5">
                        {Object.entries(test.holdout.criteria).map(([key, status]) => (
                          <Tag key={key} tone={criterionTone(status)} className="font-code">
                            {key} {status}
                          </Tag>
                        ))}
                      </div>
                    )}
                    <code className="block font-code text-[13px] text-ink-4 break-all">{test.holdout.result_ref}</code>
                  </div>
                )}
                {test.evidence_ref && <code className="block font-code text-[13px] text-ink-4 break-all">{test.evidence_ref}</code>}
              </li>
            ))}
          </ul>
          {tests.earlier > 0 && (
            <p className="text-[13px] text-ink-3">
              {t('validation.programme.earlier', { n: tests.earlier, since: PROGRAMME_START, total: registries.tests.items.length })}
            </p>
          )}
        </div>
      </Panel>

      {/* Data usage registry: every data window research has used (no longer usable as a holdout) */}
      <Panel title={t('validation.usage.title')} meta={t('validation.usage.meta')} className="min-w-0">
        <details className="group">
          <summary className="flex flex-wrap items-baseline justify-between gap-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden">
            <div className="flex items-baseline gap-1.5">
              <ChevronDown className="w-3.5 h-3.5 self-center text-ink-4 transition-transform group-open:rotate-180" aria-hidden="true" />
              <h4 className="sf-subhead">{t('validation.programme.usageTitle', { n: registries.usage.items.length })}</h4>
            </div>
            <span className="text-[13px] text-ink-3">{t('validation.programme.usageNote')}</span>
          </summary>
          <div className="mt-3 space-y-3">
            {registries.usage.items.length === 0 && (
              <p className="text-[13px] text-ink-3">
                {t('validation.programme.unavailable', { detail: registries.usage.detail ?? registries.usage.source })}
              </p>
            )}
            <ul className="sf-rows">
              {registries.usage.items.map((entry: DataUsageEntry) => (
                <li key={entry.id} className="py-3 first:pt-0 text-xs space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-code font-semibold text-ink break-all">{entry.id}</span>
                    <Tag className="font-code">{entry.family}</Tag>
                  </div>
                  <div className="flex flex-wrap gap-x-3 text-[13px] text-ink-3">
                    <span>
                      {entry.start ?? t('validation.programme.unknownStart')} → {entry.end ?? t('validation.programme.ongoing')}
                    </span>
                    <span>
                      {entry.symbols === 'all'
                        ? t('validation.programme.allSymbols')
                        : entry.symbols.length > 4
                        ? `${entry.symbols.slice(0, 4).join(', ')} +${entry.symbols.length - 4}`
                        : entry.symbols.join(', ')}
                    </span>
                  </div>
                  {entry.used_by && <p className="text-[13px] text-ink-2 leading-relaxed">{entry.used_by}</p>}
                  {entry.evidence_ref && <code className="block font-code text-[13px] text-ink-4 break-all">{entry.evidence_ref}</code>}
                </li>
              ))}
            </ul>
          </div>
        </details>
      </Panel>
    </div>
  );
};
