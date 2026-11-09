import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { ChevronDown, RotateCcw } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { formatNum, isNum, NO_DATA } from '../utils/math';
import { useI18n, type MessageKey } from '../i18n';
import { useCostModel } from '../hooks/useCostModel';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';
import { useResearchRegistries, type ConfirmatoryTest, type DataUsageEntry, type DatasetRecord } from '../hooks/useResearchRegistries';

const isoDay = (v: unknown): string => {
  if (typeof v !== 'string' || !v) return NO_DATA;
  const t = new Date(v);
  return Number.isNaN(t.getTime()) ? NO_DATA : t.toISOString().slice(0, 10);
};
const windowText = (w: { start?: string; end?: string } | null | undefined): string =>
  w && w.start && w.end ? `${w.start.slice(5, 10)} - ${w.end.slice(5, 10)}` : NO_DATA;

/** "12.3 MB" for a byte count. */
const sizeText = (bytes: number): string =>
  bytes >= 1024 ** 3 ? `${(bytes / 1024 ** 3).toFixed(2)} GB` : bytes >= 1024 ** 2 ? `${(bytes / 1024 ** 2).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
/** A recorded value as text; long hashes are shortened (the full value is in the title). */
const recordValue = (v: unknown): string => {
  const text = v === null || v === undefined ? NO_DATA : String(v);
  return text.length > 20 ? `${text.slice(0, 12)}…` : text;
};
/** "2026-09-26 07:20 UTC" from an ISO timestamp; "--" when missing or unparseable. */
const utcMinute = (v: unknown): string => {
  if (typeof v !== 'string' || !v) return NO_DATA;
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? NO_DATA : `${d.toISOString().slice(0, 16).replace('T', ' ')} UTC`;
};
/** Readable names of RUN_KINDS (contracts/research_run.py); an unknown kind shows its code. */
const RUN_KIND_LABEL: Record<string, MessageKey> = {
  RESEARCH_DECLARATION: 'evidence.runs.kind.RESEARCH_DECLARATION',
  HISTORICAL_REMEASUREMENT: 'evidence.runs.kind.HISTORICAL_REMEASUREMENT',
  PAPER_SIMULATION_RUN: 'evidence.runs.kind.PAPER_SIMULATION_RUN',
};
/** "2020-01-02 → 2023-05-31, 2023-08-03 → 2025-09-30" from recorded holdout segments. */
const segmentsText = (segments: [string, string][] | null | undefined): string =>
  Array.isArray(segments) && segments.length ? segments.map(([a, b]) => `${a} → ${b}`).join(', ') : NO_DATA;
const bps1 = (v: unknown): string | null => (isNum(v) ? v.toFixed(1) : null);
const criterionTone = (status: string): TagTone => (status === 'PASS' ? 'up' : status === 'FAIL' ? 'down' : 'neutral');
// Absent values interpolate as "--" (translate renders nullish params as the no-data mark).
const num = (v: unknown): string | null => (isNum(v) ? String(v) : null);

export const ResearchEvidenceView: React.FC = () => {
  const {
    datasets,
    researchRuns,
    validationEvidence,
    certificationRecord,
    hypotheses,
    backendConnected,
    refreshBackendData,
  } = useSigForge();

  const { t } = useI18n();
  // The hypothesis on screen: one the Alpha Lifecycle Ledger holds (never a hard-coded id).
  const [selectedHypothesis, setSelectedHypothesis] = useState<string>('');

  // Research credibility: only what the backend holds for the selected hypothesis (its ledger chain).
  // Walk-forward is not wired (POST /api/research/walk-forward is an explicit 501) and DSR is computed
  // only at certification from a candidate's stored returns, so neither is requested with made-up inputs.
  const [credibilityEvidenceChain, setCredibilityEvidenceChain] = useState<any>(null);
  const [credibilityChainDetail, setCredibilityChainDetail] = useState<string | null>(null);
  const [credibilityLoading, setCredibilityLoading] = useState<boolean>(false);

  // The current research programme: confirmatory tests (with holdout results) and data usage.
  const registries = useResearchRegistries();
  // Certification standard: rendered from the backend constants, never from a copy in this file.
  const costModel = useCostModel();
  const standard = costModel?.certification_standard ?? null;
  const certificationLayers: { title: string; rows: { text: string; note?: string; key?: string; status?: string }[] }[] = [
    {
      title: t('evidence.gate.layerA'),
      rows: [
        { text: t('evidence.gate.samples', { n: num(standard?.min_samples) }), key: 'n_ge_50' },
        {
          text: t('evidence.gate.dsr', { dsr: num(standard?.dsr_min) }),
          note: t('evidence.gate.dsrTrials', { n: num(standard?.dsr_trials) }),
          key: 'dsr_ge_0_95',
        },
      ],
    },
    {
      title: t('evidence.gate.layerB'),
      rows: [
        { text: t('evidence.gate.sharpe', { sharpe: num(standard?.sharpe_annualized_min) }), key: 'sharpe_annualized_gt_1_5' },
        { text: t('evidence.gate.capacity', { usdt: num(costModel?.validated_order_notional_usdt) }), key: 'capacity_within_validated_notional' },
      ],
    },
    {
      title: t('evidence.gate.layerC'),
      rows: [
        { text: t('evidence.gate.stress', { k: num(standard?.cost_stress_multiplier) }), key: 'net_mean_gt_0_at_2x_cost' },
        { text: t('evidence.gate.costSource'), key: 'cost_source_single' },
      ],
    },
    {
      // Approved (proposal 2026-11-04 §5 D) but not built yet: built when the first candidate appears.
      title: t('evidence.gate.layerD'),
      rows: [
        { text: t('evidence.gate.layerDRule'), note: t('evidence.gate.layerDStops') },
        { text: t('evidence.gate.layerDStatus'), status: 'NOT_IMPLEMENTED' },
      ],
    },
    {
      title: t('evidence.gate.layerE'),
      rows: [
        {
          text: t('evidence.gate.perTrade', { edge: num(costModel?.production_min_edge_bps) }),
          note: t('evidence.gate.perTradeDetail', { cost: num(costModel?.conservative_cost_bps), buffer: num(costModel?.edge_buffer_bps) }),
        },
      ],
    },
  ];

  // The hypothesis whose evidence is on screen: shown in the panel header so it never reads as another one's.
  const [credibilityFor, setCredibilityFor] = useState<string | null>(null);
  const fetchCredibilityEvidence = async (hypId: string) => {
    setCredibilityFor(hypId);
    setCredibilityLoading(true);
    try {
      const res = await apiFetch(`/api/research/evidence-chain/${encodeURIComponent(hypId)}`);
      const data = res.ok ? await res.json() : null;
      setCredibilityEvidenceChain(data?.evidence_chain ?? null);
      setCredibilityChainDetail(data ? data.detail ?? data.source ?? null : `HTTP ${res.status}`);
    } catch {
      setCredibilityEvidenceChain(null);
      setCredibilityChainDetail(null);
    } finally {
      setCredibilityLoading(false);
    }
  };

  const selectHypothesis = (hypoId: string) => {
    setSelectedHypothesis(hypoId);
    fetchCredibilityEvidence(hypoId);
  };
  // The ledger answers after mount: start on its first hypothesis, keep a selection that is still there.
  React.useEffect(() => {
    if (hypotheses.length > 0 && !hypotheses.some(h => h.id === selectedHypothesis)) selectHypothesis(hypotheses[0].id);
  }, [hypotheses]);
  const claimPolicy = costModel?.claim_policy ?? null;
  // Research datasets: integrity records grouped by their dataset directory.
  const datasetGroups = Object.entries(
    registries.datasets.items.reduce<Record<string, DatasetRecord[]>>((acc, r) => {
      (acc[r.dataset] ??= []).push(r);
      return acc;
    }, {}),
  );

  return (
    <div className="space-y-6">
      <ScreenHead title={t('evidence.title')} lede={t('evidence.subtitle')}>
        <Readout label={t('evidence.title')}
          action={
            <button
              onClick={() => refreshBackendData()}
              className="sf-btn sf-btn-secondary"
              title={t('evidence.refresh')}
              aria-label={t('evidence.refresh')}
            >
              <RotateCcw className="w-4 h-4" />
            </button>
          }
        >
          <ReadoutItem lead tone="warn" label={t('evidence.certification')} value={certificationRecord?.status ?? 'NONE'} />
          {/* Hover: what the standard requires, from the backend constants (never a copy here) */}
          <ReadoutItem
            label={t('evidence.standard')}
            value={standard?.rules_version ?? NO_DATA}
            title={
              standard
                ? t('evidence.standardTitle', {
                    version: standard.rules_version,
                    n: num(standard.min_samples),
                    dsr: num(standard.dsr_min),
                    trials: num(standard.dsr_trials),
                    sharpe: num(standard.sharpe_annualized_min),
                    usdt: num(costModel?.validated_order_notional_usdt),
                    k: num(standard.cost_stress_multiplier),
                    edge: num(costModel?.production_min_edge_bps),
                    cost: num(costModel?.conservative_cost_bps),
                    buffer: num(costModel?.edge_buffer_bps),
                  })
                : t('evidence.gate.unavailable')
            }
          />
          <ReadoutItem label={t('evidence.datasets.title')} value={datasets.length} />
          <ReadoutItem label={t('evidence.runs.title')} value={researchRuns.length} />
        </Readout>

        <div className="sf-notice flex-col gap-1" data-tone="warn">
          <span className="font-semibold">{t('evidence.invariantTitle')}</span>
          <p>
            {t('evidence.invariantBody1')}<strong>{certificationRecord?.status ?? 'NONE'}</strong>{t('evidence.invariantBody2')}
          </p>
        </div>
      </ScreenHead>

      {/* Grid: Datasets & Research Runs */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        {/* Datasets with PIT Fingerprints */}
        <Panel className="min-w-0" title={t('evidence.datasets.title')} meta={t('evidence.datasets.count', { n: datasets.length })}>
          <div className="sf-rows">
            {datasets.length === 0 && <p className="sf-empty">{t('evidence.empty.datasets')}</p>}
            {datasets.map(ds => (
              <div key={ds.dataset_id} className="py-3 first:pt-0 text-xs space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink break-all">
                    {ds.symbol ?? ds.dataset_ref ?? NO_DATA}
                    {ds.timeframe ? ` (${ds.timeframe})` : ''}
                  </span>
                  {/* PIT: true = compliant, false = checked and not compliant, null = the identity records no check */}
                  {ds.pit_compliant === true ? (
                    <Tag tone="up">{t('evidence.datasets.pitOk')}</Tag>
                  ) : ds.pit_compliant === false ? (
                    <Tag tone="down">{t('evidence.datasets.pitFailed')}</Tag>
                  ) : (
                    <Tag tone="warn" title={t('evidence.datasets.pitUnrecordedTitle')}>
                      {t('evidence.datasets.pitUnrecorded')}
                    </Tag>
                  )}
                </div>
                <div className="text-ink-3 flex flex-wrap items-center gap-x-3 text-[13px] tabular-nums">
                  <span>{isoDay(ds.start_time_utc)} → {isoDay(ds.end_time_utc)}</span>
                  <span>{t('evidence.datasets.rows', { n: isNum(ds.row_count) ? ds.row_count.toLocaleString('en-US') : NO_DATA })}</span>
                </div>
                <div className="font-code text-[13px] text-ink-3 break-all">SHA256: {ds.fingerprint}</div>
              </div>
            ))}
          </div>

          {/* Research datasets: the data integrity records the research data jobs write in the workspace */}
          <div className="mt-6 pt-4 border-t border-line space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="sf-subhead">
                {t('evidence.datasets.recordsTitle', { n: datasetGroups.length })}
              </h4>
              <span className="text-[13px] text-ink-3">{t('evidence.datasets.recordsNote')}</span>
            </div>
            {datasetGroups.length === 0 && (
              <p className="text-[13px] text-ink-3">
                {t('evidence.programme.unavailable', { detail: registries.datasets.detail ?? registries.datasets.source })}
              </p>
            )}
            <ul className="sf-rows">
              {datasetGroups.map(([dataset, records]) => (
                <li key={dataset} className="py-3 first:pt-0 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-code font-semibold text-ink break-all">{dataset}</span>
                    <span className="text-[13px] text-ink-3 break-all">
                      {records[0].databases.map(db => `${db.file} (${sizeText(db.bytes)})`).join(', ') || NO_DATA}
                    </span>
                  </div>
                  {records.map(record => (
                    <div key={record.record} className="space-y-1">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <code className="font-code text-[13px] text-ink-3 break-all">{record.record}</code>
                        <span className="font-code text-[13px] text-ink-3 break-all">
                          {record.error ? record.error : t('evidence.datasets.finished', { time: utcMinute(record.finished_utc) })}
                        </span>
                      </div>
                      {(record.steps ?? []).length > 0 && (
                        <div className="flex flex-wrap gap-x-4 gap-y-1">
                          {(record.steps ?? []).map(step => (
                            <span
                              key={step.step}
                              className="font-code text-[13px] text-ink-2 break-all"
                              title={Object.entries(step).map(([k, v]) => `${k}: ${v}`).join('\n')}
                            >
                              {step.step}
                              {Object.entries(step)
                                .filter(([k]) => k !== 'step')
                                .slice(0, 3)
                                .map(([k, v]) => `, ${k} ${recordValue(v)}`)
                                .join('')}
                            </span>
                          ))}
                        </div>
                      )}
                      {record.summary && Object.keys(record.summary).length > 0 && (
                        <div className="font-code text-[13px] text-ink-3 break-all">
                          {Object.entries(record.summary).map(([k, v]) => (
                            <span key={k} className="mr-3" title={`${k}: ${v}`}>{`${k} ${recordValue(v)}`}</span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </li>
              ))}
            </ul>
          </div>

          {/* Data usage registry: every data window research has used (no longer usable as a holdout) */}
          <details className="group mt-6 pt-4 border-t border-line">
            <summary className="flex flex-wrap items-baseline justify-between gap-2 cursor-pointer list-none [&::-webkit-details-marker]:hidden">
              <div className="flex items-baseline gap-1.5">
                <ChevronDown className="w-3.5 h-3.5 self-center text-ink-4 transition-transform group-open:rotate-180" aria-hidden="true" />
                <h4 className="sf-subhead">
                  {t('evidence.programme.usageTitle', { n: registries.usage.items.length })}
                </h4>
              </div>
              <span className="text-[13px] text-ink-3">{t('evidence.programme.usageNote')}</span>
            </summary>
            <div className="mt-3 space-y-3">
              {registries.usage.items.length === 0 && (
                <p className="text-[13px] text-ink-3">
                  {t('evidence.programme.unavailable', { detail: registries.usage.detail ?? registries.usage.source })}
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
                        {entry.start ?? t('evidence.programme.unknownStart')} → {entry.end ?? t('evidence.programme.ongoing')}
                      </span>
                      <span>
                        {entry.symbols === 'all'
                          ? t('evidence.programme.allSymbols')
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

        {/* Reproducible Research Runs */}
        <Panel className="min-w-0" title={t('evidence.runs.title')} meta={t('evidence.runs.count', { n: researchRuns.length })}>
          <div className="sf-rows">
            {researchRuns.length === 0 && <p className="sf-empty">{t('evidence.empty.runs')}</p>}
            {researchRuns.map(run => {
              // Evidence produced from this run (same run id), e.g. a measured economic sample's net edge.
              const linked = validationEvidence.filter(e => e.run_id === run.run_id);
              const samples = linked.reduce((acc, e) => acc + (isNum(e.sample_n) ? e.sample_n : 0), 0);
              const netRaw = linked.map(e => e.edge_metrics?.net_bps).find(v => v !== null && v !== undefined);
              const net = netRaw !== undefined && netRaw !== null && Number.isFinite(Number(netRaw)) ? Number(netRaw).toFixed(2) : null;
              const hasWindows = !!(run.train_window || run.val_window || run.oos_window) || typeof run.is_oos_disjoint === 'boolean';
              return (
              <div key={run.run_id} className="py-3 first:pt-0 text-xs space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink">
                    {run.run_kind && RUN_KIND_LABEL[run.run_kind] ? t(RUN_KIND_LABEL[run.run_kind]) : (run.run_kind ?? NO_DATA)}
                    {run.run_kind && <span className="ml-1.5 font-code font-normal text-[12px] text-ink-3">{run.run_kind}</span>}
                  </span>
                  <span className="text-[13px] text-ink-3 font-code">{utcMinute(run.timestamp_utc)}</span>
                </div>
                <div className="font-code text-[13px] text-ink-2 break-all">{run.research_unit_ref ?? NO_DATA}</div>
                <div className="text-[13px] text-ink-3">{t('evidence.runs.producer', { who: run.producer_identity })}</div>
                {linked.length > 0 && (
                  <div className="text-[13px] text-ink-2">
                    {net !== null
                      ? t('evidence.runs.evidence', { n: linked.length, samples, net })
                      : t('evidence.runs.evidenceNoNet', { n: linked.length, samples })}
                  </div>
                )}
                {!hasWindows && <p className="text-[13px] text-ink-3">{t('evidence.runs.noWindows')}</p>}
                {hasWindows && (
                <dl className="grid grid-cols-3 gap-x-4 text-[13px] pt-1 tabular-nums">
                  <div>
                    <dt className="text-ink-3">{t('evidence.runs.train')}</dt>
                    <dd className="text-ink-2">{windowText(run.train_window)}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-3">{t('evidence.runs.val')}</dt>
                    <dd className="text-ink-2">{windowText(run.val_window)}</dd>
                  </div>
                  <div>
                    <dt className="text-ink-3">{t('evidence.runs.oos')}</dt>
                    <dd className={run.is_oos_disjoint === true ? 'text-up font-semibold' : run.is_oos_disjoint === false ? 'text-down font-semibold' : 'text-ink-3 font-semibold'}>
                      {run.is_oos_disjoint === true ? t('evidence.runs.verified') : run.is_oos_disjoint === false ? t('evidence.runs.failed') : NO_DATA}
                    </dd>
                  </div>
                </dl>
                )}
                <div className="font-code text-[13px] text-ink-4 break-all" title={run.run_id}>
                  {t('evidence.runs.id', { id: run.run_id })}
                </div>
              </div>
              );
            })}
          </div>

          {/* Confirmatory tests: each pre-registered unit's single evaluation (the DSR trial count) */}
          <div className="mt-6 pt-4 border-t border-line space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="sf-subhead">
                {t('evidence.programme.testsTitle', { n: registries.tests.items.length })}
              </h4>
              <span className="text-[13px] text-ink-3">{t('evidence.programme.testsNote')}</span>
            </div>
            {registries.tests.items.length === 0 && (
              <p className="text-[13px] text-ink-3">
                {t('evidence.programme.unavailable', { detail: registries.tests.detail ?? registries.tests.source })}
              </p>
            )}
            <ul className="sf-rows">
              {registries.tests.items.map((test: ConfirmatoryTest) => (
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
                          <dt className="text-ink-3">{t('evidence.programme.oosWindow')}</dt>
                          <dd className="font-code text-ink">{segmentsText(test.holdout.segments)}</dd>
                        </div>
                        <div>
                          <dt className="text-ink-3">{t('evidence.programme.periods')}</dt>
                          <dd className="font-code text-ink">
                            {t('evidence.programme.periodsValue', { n: test.holdout.n_periods, h: test.holdout.period_hours })}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-ink-3">{t('evidence.programme.sharpe')}</dt>
                          <dd className="font-code text-ink">{bps1(test.holdout.sharpe_annualized) ?? NO_DATA}</dd>
                        </div>
                        <div className="sm:col-span-2">
                          <dt className="text-ink-3">{t('evidence.programme.netMean')}</dt>
                          <dd className="font-code text-ink">
                            {t('evidence.programme.netValue', {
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
            {registries.tests.notCounted.length > 0 && (
              <p className="text-[13px] text-ink-3">{t('evidence.programme.notCounted', { n: registries.tests.notCounted.length })}</p>
            )}
          </div>
        </Panel>
      </div>

      {/* Alpha validity claim gate (decision record: ADR-0514). The web route is not wired
          (POST /api/research/claim-evaluate is an explicit 501): an evaluation needs a full claim
          submission, so the page names the hypothesis and the read-only CLI audit instead. */}
      <Panel
        className="min-w-0"
        title={t('evidence.claim.title')}
        meta={
          claimPolicy
            ? t('evidence.claim.desc', {
                version: claimPolicy.version,
                n: num(claimPolicy.sample_n_min),
                icir: num(claimPolicy.ic_ir_min),
                hit: num(claimPolicy.hit_rate_min),
                stab: num(claimPolicy.stability_min),
                ci: isNum(claimPolicy.ci_level) ? String(Math.round(claimPolicy.ci_level * 100)) : null,
                boot: num(claimPolicy.bootstrap_r),
                lo: num(claimPolicy.ci_lower_bound_min),
                cycles: num(claimPolicy.min_oos_cycles),
              })
            : t('evidence.claim.descUnavailable')
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label className="sf-label" htmlFor="claim-hypothesis">{t('evidence.claim.select')}</label>
            <select
              id="claim-hypothesis"
              value={selectedHypothesis}
              onChange={e => selectHypothesis(e.target.value)}
              disabled={hypotheses.length === 0}
              className="sf-field max-w-[18rem]"
            >
              {hypotheses.length === 0 && <option value="">{t('evidence.claim.noHypotheses')}</option>}
              {hypotheses.map(h => (
                <option key={h.id} value={h.id}>{`${h.id}, ${h.name}`}</option>
              ))}
            </select>
            <Tag tone="warn" className="font-code">NOT_WIRED</Tag>
          </div>
        }
      >
        <div className="space-y-1.5 text-[13px] text-ink-3 leading-relaxed">
          <p>{t('evidence.claim.notWired')}</p>
          <code className="block font-code text-[13px] text-ink-2 break-all">
            {`sf alpha claim assess --hypothesis ${selectedHypothesis || '<id>'} --help`}
          </code>
        </div>

        {/* Real-market factor panel evidence table */}
        <div className="mt-6">
          <h4 className="sf-subhead mb-3">{t('evidence.history.title')}</h4>

          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('evidence.history.col.id')}</th>
                  <th>{t('evidence.history.col.factor')}</th>
                  <th>{t('evidence.history.col.source')}</th>
                  <th className="num">{t('evidence.history.col.sampleN')}</th>
                  <th className="num">{t('evidence.history.col.icMean')}</th>
                  <th className="num">{t('evidence.history.col.icir')}</th>
                  <th className="num">{t('evidence.history.col.hitRate')}</th>
                  <th className="num">{t('evidence.history.col.stability')}</th>
                  <th className="num">{t('evidence.history.col.net')}</th>
                </tr>
              </thead>
              <tbody>
                {validationEvidence.length === 0 && (
                  <tr>
                    <td colSpan={9} className="text-ink-3">
                      {t('evidence.empty.evidence')}
                    </td>
                  </tr>
                )}
                {validationEvidence.map(ev => (
                  <tr key={ev.evidence_id}>
                    <td className="font-semibold text-ink">{ev.evidence_id}</td>
                    <td>{ev.factor_name ?? (ev as any).research_unit_ref ?? NO_DATA}</td>
                    <td>
                      <Tag>{ev.measurement_source ?? (ev as any).measurement_status ?? NO_DATA}</Tag>
                    </td>
                    <td className="num">{isNum(ev.sample_n) ? ev.sample_n : NO_DATA}</td>
                    <td className={`num font-semibold ${!isNum(ev.ic_mean) ? 'text-ink-3' : ev.ic_mean >= 0 ? 'text-up' : 'text-down'}`}>
                      {formatNum(ev.ic_mean, 3)}
                    </td>
                    <td className="num">{formatNum(ev.ic_ir, 2)}</td>
                    <td className="num">{isNum(ev.hit_rate) ? `${(ev.hit_rate * 100).toFixed(1)}%` : NO_DATA}</td>
                    <td className="num">{formatNum(ev.rolling_ic_stability, 2)}</td>
                    <td className="num">
                      {(() => {
                        const raw = ev.edge_metrics?.net_bps;
                        const v = raw === null || raw === undefined ? NaN : Number(raw);
                        return Number.isFinite(v) ? v.toFixed(2) : NO_DATA;
                      })()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </Panel>

      {/* Research credibility & overfitting protection suite */}
      <Panel
        className="min-w-0"
        title={t('evidence.credibility.title')}
        badge={<Tag>{t('evidence.credibility.badge', { id: credibilityFor ?? '--' })}</Tag>}
        meta={t('evidence.credibility.desc')}
        actions={
          credibilityEvidenceChain?.chain_integrity_signature ? (
            <div className="flex flex-wrap items-center gap-2 text-xs min-w-0">
              <span className="text-ink-3">{t('evidence.credibility.signature')}</span>
              <span className="font-code text-ink font-semibold break-all">{credibilityEvidenceChain.chain_integrity_signature}</span>
            </div>
          ) : undefined
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 md:gap-0 md:divide-x divide-line text-xs">
          {/* Ledger chain of the selected hypothesis: the only credibility evidence the backend holds today */}
          <div className="space-y-2.5 min-w-0 md:pr-6">
            <h4 className="sf-subhead">{t('evidence.credibility.chainTitle')}</h4>
            {credibilityEvidenceChain ? (
              <dl className="sf-kv text-[13px]">
                <dt>{t('evidence.credibility.chainStatus')}</dt>
                <dd className="font-code">{credibilityEvidenceChain.current_status ?? NO_DATA}</dd>
                <dt>{t('evidence.credibility.chainEvents')}</dt>
                <dd>{credibilityEvidenceChain.lifecycle_events?.length ?? NO_DATA}</dd>
                <dt>{t('evidence.credibility.chainEvidence')}</dt>
                <dd>{credibilityEvidenceChain.research_evidence?.length ?? NO_DATA}</dd>
                <dt>{t('evidence.credibility.chainDecisions')}</dt>
                <dd>{credibilityEvidenceChain.certification_decisions?.length ?? NO_DATA}</dd>
              </dl>
            ) : (
              <p className="text-[13px] text-ink-3 leading-relaxed">
                {credibilityChainDetail === 'HYPOTHESIS_NOT_IN_LEDGER'
                  ? t('evidence.credibility.notInLedger', { id: credibilityFor ?? NO_DATA })
                  : t('evidence.credibility.noChain', { detail: credibilityChainDetail })}
              </p>
            )}
          </div>

          {/* Purged / embargoed walk-forward: the backend route is an explicit 501, so no folds are shown */}
          <div className="space-y-2.5 min-w-0 md:px-6">
            <div className="flex items-baseline justify-between gap-2">
              <h4 className="sf-subhead">{t('evidence.credibility.folds')}</h4>
              <Tag tone="warn">NOT_WIRED</Tag>
            </div>
            <p className="text-[13px] text-ink-3 leading-relaxed">{t('evidence.credibility.foldsNotWired')}</p>
          </div>

          {/* Deflated Sharpe: computed at certification from the candidate's stored out-of-sample returns */}
          <div className="space-y-2.5 min-w-0 md:pl-6">
            <div className="flex items-baseline justify-between gap-2">
              <h4 className="sf-subhead">{t('evidence.credibility.dsrTitle')}</h4>
              <span className="font-code text-[13px] text-warn">
                {credibilityEvidenceChain?.deflated_sharpe ?? 'NOT_RUN'}
              </span>
            </div>
            <p className="text-[13px] text-ink-3 leading-relaxed">{t('evidence.credibility.dsrDesc')}</p>
            <dl className="sf-kv text-[13px]">
              <dt>{t('evidence.credibility.dsrGate')}</dt>
              <dd>{num(standard?.dsr_min) ?? NO_DATA}</dd>
              <dt>{t('evidence.credibility.dsrTrialsLabel')}</dt>
              <dd>{num(standard?.dsr_trials) ?? NO_DATA}</dd>
            </dl>
          </div>
        </div>
      </Panel>

      {/* Production certification standard: layered cert-v2 (CHG-2026-11-012). Every value comes from
          GET /api/research/cost-model; when the backend does not return it the values read "--". */}
      <Panel
        className="min-w-0"
        title={t('evidence.gate.title', { version: standard?.rules_version })}
        meta={t('evidence.gate.desc')}
        actions={
          <div className="flex items-center gap-3 text-xs">
            <span className="text-ink-3">{t('evidence.gate.current')}</span>
            <Tag tone="warn">{certificationRecord?.status ?? 'NONE'}</Tag>
          </div>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-x-6 gap-y-6 text-xs">
          {certificationLayers.map(layer => (
            <div key={layer.title} className="min-w-0 border-t border-line pt-3">
              <h4 className="sf-subhead mb-2.5">{layer.title}</h4>
              <ul className="space-y-2.5 text-[13px] text-ink-2 leading-relaxed">
                {layer.rows.map(row => (
                  <li key={row.text} className="space-y-0.5">
                    <div>{row.text}</div>
                    {row.note && <div className="text-[13px] text-ink-3">{row.note}</div>}
                    {row.status && <code className="block font-code text-[13px] text-warn">{row.status}</code>}
                    {row.key && standard?.criteria.includes(row.key) && (
                      <code className="block font-code text-[13px] text-ink-4 break-all">{row.key}</code>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-4 space-y-1 text-[13px] text-ink-3 leading-relaxed">
          <p className="font-code text-ink-4 break-all">
            {standard ? `${t('evidence.gate.source')} ${costModel?.source}` : t('evidence.gate.unavailable')}
          </p>
        </div>
      </Panel>
    </div>
  );
};
