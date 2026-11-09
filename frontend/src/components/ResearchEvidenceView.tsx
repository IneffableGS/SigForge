import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import {
  BookOpen,
  Database,
  RotateCcw,
  Layers,
  Fingerprint,
  Calendar,
  BarChart,
  ShieldAlert,
  GitBranch,
  ShieldCheck,
  Scale,
  Lock,
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import { formatNum, isNum, NO_DATA } from '../utils/math';
import { useI18n, type MessageKey } from '../i18n';
import { useCostModel } from '../hooks/useCostModel';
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
const criterionTone = (status: string): string =>
  status === 'PASS' ? 'text-emerald-400 border-emerald-800' : status === 'FAIL' ? 'text-rose-400 border-rose-800' : 'text-slate-400 border-slate-800';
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
      {/* Top Banner: Goal 1 Reproducible Research Mandate & Certification Truth */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <div className="flex items-center space-x-2">
              <BookOpen className="w-5 h-5 text-cyan-400" />
              <h2 className="text-lg font-black text-slate-100">
                {t('evidence.title')}
              </h2>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              {t('evidence.subtitle')}
            </p>
          </div>

          <div className="flex items-center space-x-3">
            <div className="flex items-center space-x-2 bg-slate-900 px-3 py-1.5 rounded-lg border border-slate-800 font-mono text-xs">
              <span className="text-slate-400">{t('evidence.certification')}</span>
              <span className="px-2 py-0.5 rounded font-bold bg-amber-950/80 text-amber-400 border border-amber-800">
                {certificationRecord?.status ?? 'NONE'}
              </span>
            </div>
            {/* Hover: what the standard requires, from the backend constants (never a copy here) */}
            <div
              className="flex items-center space-x-2 bg-slate-900 px-3 py-1.5 rounded-lg border border-slate-800 font-mono text-xs cursor-help"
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
            >
              <span className="text-slate-400">{t('evidence.standard')}</span>
              <span className="text-cyan-400 font-bold">{standard?.rules_version ?? NO_DATA}</span>
            </div>
            <button
              onClick={() => refreshBackendData()}
              className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300"
              title={t('evidence.refresh')}
            >
              <RotateCcw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Status Callout */}
        <div className="mt-4 p-3 bg-amber-950/20 border border-amber-900/40 rounded-lg text-xs text-amber-300/90 flex items-start space-x-3">
          <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <span className="font-bold">{t('evidence.invariantTitle')}</span>
            <p className="text-slate-300">
              {t('evidence.invariantBody1')}<strong>{certificationRecord?.status ?? 'NONE'}</strong>{t('evidence.invariantBody2')}
            </p>
          </div>
        </div>
      </div>

      {/* Grid: Datasets & Research Runs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Datasets with PIT Fingerprints */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Database className="w-4 h-4 text-cyan-400" />
              <h3 className="font-bold text-sm text-slate-100">{t('evidence.datasets.title')}</h3>
            </div>
            <span className="text-[11px] font-mono text-slate-400">
              {t('evidence.datasets.count', { n: datasets.length })}
            </span>
          </div>

          <div className="mt-4 space-y-3">
            {datasets.length === 0 && <p className="py-6 text-center text-xs text-slate-500">{t('evidence.empty.datasets')}</p>}
            {datasets.map(ds => (
              <div key={ds.dataset_id} className="p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg text-xs font-mono space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-cyan-400 break-all">
                    {ds.symbol ?? ds.dataset_ref ?? NO_DATA}
                    {ds.timeframe ? ` (${ds.timeframe})` : ''}
                  </span>
                  {/* PIT: true = compliant, false = checked and not compliant, null = the identity records no check */}
                  {ds.pit_compliant === true ? (
                    <span className="shrink-0 px-1.5 py-0.5 rounded text-[11px] bg-emerald-950 text-emerald-400 border border-emerald-800 font-bold">
                      {t('evidence.datasets.pitOk')}
                    </span>
                  ) : ds.pit_compliant === false ? (
                    <span className="shrink-0 px-1.5 py-0.5 rounded text-[11px] bg-rose-950 text-rose-400 border border-rose-800 font-bold">
                      {t('evidence.datasets.pitFailed')}
                    </span>
                  ) : (
                    <span
                      className="shrink-0 px-1.5 py-0.5 rounded text-[11px] bg-slate-900 text-slate-400 border border-slate-700 font-bold cursor-help"
                      title={t('evidence.datasets.pitUnrecordedTitle')}
                    >
                      {t('evidence.datasets.pitUnrecorded')}
                    </span>
                  )}
                </div>
                <div className="text-slate-400 flex items-center gap-2 text-[11px]">
                  <Calendar className="w-3 h-3 text-slate-400" />
                  <span>{isoDay(ds.start_time_utc)} → {isoDay(ds.end_time_utc)}</span>
                  <span>{t('evidence.datasets.rows', { n: isNum(ds.row_count) ? ds.row_count.toLocaleString('en-US') : NO_DATA })}</span>
                </div>
                <div className="text-slate-400 flex items-center gap-1.5 text-[11px] break-all">
                  <Fingerprint className="w-3 h-3 text-slate-400 shrink-0" />
                  <span className="text-slate-400">SHA256: {ds.fingerprint}</span>
                </div>
              </div>
            ))}
          </div>

          {/* Research datasets: the data integrity records the research data jobs write in the workspace */}
          <div className="mt-5 pt-4 border-t border-slate-800 space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="font-bold text-xs text-slate-200">
                {t('evidence.datasets.recordsTitle', { n: datasetGroups.length })}
              </h4>
              <span className="text-[11px] text-slate-400">{t('evidence.datasets.recordsNote')}</span>
            </div>
            {datasetGroups.length === 0 && (
              <p className="text-[12px] text-slate-400">
                {t('evidence.programme.unavailable', { detail: registries.datasets.detail ?? registries.datasets.source })}
              </p>
            )}
            <ul className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
              {datasetGroups.map(([dataset, records]) => (
                <li key={dataset} className="p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-code font-bold text-slate-200">{dataset}</span>
                    <span className="text-[11px] text-slate-400">
                      {records[0].databases.map(db => `${db.file} (${sizeText(db.bytes)})`).join(' · ') || NO_DATA}
                    </span>
                  </div>
                  {records.map(record => (
                    <div key={record.record} className="space-y-1">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <code className="font-code text-[11px] text-slate-400 break-all">{record.record}</code>
                        <span className="font-code text-[11px] text-slate-400">
                          {record.error ? record.error : t('evidence.datasets.finished', { time: utcMinute(record.finished_utc) })}
                        </span>
                      </div>
                      {(record.steps ?? []).length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {(record.steps ?? []).map(step => (
                            <span
                              key={step.step}
                              className="px-1.5 py-0.5 rounded border border-slate-800 font-code text-[11px] text-slate-300"
                              title={Object.entries(step).map(([k, v]) => `${k}: ${v}`).join('\n')}
                            >
                              {step.step}
                              {Object.entries(step)
                                .filter(([k]) => k !== 'step')
                                .slice(0, 3)
                                .map(([k, v]) => ` · ${k} ${recordValue(v)}`)
                                .join('')}
                            </span>
                          ))}
                        </div>
                      )}
                      {record.summary && Object.keys(record.summary).length > 0 && (
                        <div className="font-code text-[11px] text-slate-400 break-all">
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
          <div className="mt-5 pt-4 border-t border-slate-800 space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="font-bold text-xs text-slate-200">
                {t('evidence.programme.usageTitle', { n: registries.usage.items.length })}
              </h4>
              <span className="text-[11px] text-slate-400">{t('evidence.programme.usageNote')}</span>
            </div>
            {registries.usage.items.length === 0 && (
              <p className="text-[12px] text-slate-400">
                {t('evidence.programme.unavailable', { detail: registries.usage.detail ?? registries.usage.source })}
              </p>
            )}
            <ul className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
              {registries.usage.items.map((entry: DataUsageEntry) => (
                <li key={entry.id} className="p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg text-xs space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-code font-bold text-slate-200 break-all">{entry.id}</span>
                    <span className="px-1.5 py-0.5 rounded border border-slate-800 text-[11px] font-code text-slate-300">{entry.family}</span>
                  </div>
                  <div className="flex flex-wrap gap-x-3 text-[11px] text-slate-400">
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
                  {entry.used_by && <p className="text-[12px] text-slate-300 leading-relaxed">{entry.used_by}</p>}
                  {entry.evidence_ref && <code className="block font-code text-[11px] text-slate-500 break-all">{entry.evidence_ref}</code>}
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Reproducible Research Runs */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Layers className="w-4 h-4 text-cyan-400" />
              <h3 className="font-bold text-sm text-slate-100">{t('evidence.runs.title')}</h3>
            </div>
            <span className="text-[11px] font-mono text-slate-400">
              {t('evidence.runs.count', { n: researchRuns.length })}
            </span>
          </div>

          <div className="mt-4 space-y-3">
            {researchRuns.length === 0 && <p className="py-6 text-center text-xs text-slate-500">{t('evidence.empty.runs')}</p>}
            {researchRuns.map(run => {
              // Evidence produced from this run (same run id), e.g. a measured economic sample's net edge.
              const linked = validationEvidence.filter(e => e.run_id === run.run_id);
              const samples = linked.reduce((acc, e) => acc + (isNum(e.sample_n) ? e.sample_n : 0), 0);
              const netRaw = linked.map(e => e.edge_metrics?.net_bps).find(v => v !== null && v !== undefined);
              const net = netRaw !== undefined && netRaw !== null && Number.isFinite(Number(netRaw)) ? Number(netRaw).toFixed(2) : null;
              const hasWindows = !!(run.train_window || run.val_window || run.oos_window) || typeof run.is_oos_disjoint === 'boolean';
              return (
              <div key={run.run_id} className="p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg text-xs space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-slate-100">
                    {run.run_kind && RUN_KIND_LABEL[run.run_kind] ? t(RUN_KIND_LABEL[run.run_kind]) : (run.run_kind ?? NO_DATA)}
                    {run.run_kind && <span className="ml-1.5 font-code font-normal text-[11px] text-slate-400">{run.run_kind}</span>}
                  </span>
                  <span className="text-[11px] text-slate-400 font-code">{utcMinute(run.timestamp_utc)}</span>
                </div>
                <div className="font-code text-[11px] text-slate-200 break-all">{run.research_unit_ref ?? NO_DATA}</div>
                <div className="text-[11px] text-slate-400">{t('evidence.runs.producer', { who: run.producer_identity })}</div>
                {linked.length > 0 && (
                  <div className="text-[12px] text-slate-300">
                    {net !== null
                      ? t('evidence.runs.evidence', { n: linked.length, samples, net })
                      : t('evidence.runs.evidenceNoNet', { n: linked.length, samples })}
                  </div>
                )}
                {!hasWindows && <p className="text-[11px] text-slate-400">{t('evidence.runs.noWindows')}</p>}
                {hasWindows && (
                <div className="grid grid-cols-3 gap-2 text-[11px] pt-1 font-mono">
                  <div className="bg-slate-900 p-1.5 rounded border border-slate-800">
                    <span className="text-slate-400 block">{t('evidence.runs.train')}</span>
                    <span className="text-slate-300">{windowText(run.train_window)}</span>
                  </div>
                  <div className="bg-slate-900 p-1.5 rounded border border-slate-800">
                    <span className="text-slate-400 block">{t('evidence.runs.val')}</span>
                    <span className="text-slate-300">{windowText(run.val_window)}</span>
                  </div>
                  <div className="bg-slate-900 p-1.5 rounded border border-slate-800">
                    <span className="text-slate-400 block">{t('evidence.runs.oos')}</span>
                    <span className={run.is_oos_disjoint === true ? 'text-emerald-400 font-bold' : run.is_oos_disjoint === false ? 'text-rose-400 font-bold' : 'text-slate-400 font-bold'}>
                      {run.is_oos_disjoint === true ? t('evidence.runs.verified') : run.is_oos_disjoint === false ? t('evidence.runs.failed') : NO_DATA}
                    </span>
                  </div>
                </div>
                )}
                <div className="font-code text-[11px] text-slate-500 truncate" title={run.run_id}>
                  {t('evidence.runs.id', { id: run.run_id })}
                </div>
              </div>
              );
            })}
          </div>

          {/* Confirmatory tests: each pre-registered unit's single evaluation (the DSR trial count) */}
          <div className="mt-5 pt-4 border-t border-slate-800 space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="font-bold text-xs text-slate-200">
                {t('evidence.programme.testsTitle', { n: registries.tests.items.length })}
              </h4>
              <span className="text-[11px] text-slate-400">{t('evidence.programme.testsNote')}</span>
            </div>
            {registries.tests.items.length === 0 && (
              <p className="text-[12px] text-slate-400">
                {t('evidence.programme.unavailable', { detail: registries.tests.detail ?? registries.tests.source })}
              </p>
            )}
            <ul className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
              {registries.tests.items.map((test: ConfirmatoryTest) => (
                <li key={test.unit_id} className="p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg text-xs space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-code font-bold text-slate-200">{test.unit_id}</span>
                    <span className="text-[11px] text-slate-400">{test.evaluated ?? NO_DATA}</span>
                  </div>
                  <p className="text-[12px] text-slate-300 leading-relaxed">{test.verdict ?? NO_DATA}</p>
                  {test.holdout && (
                    <div className="space-y-1.5 pt-1">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-[11px]">
                        <div className="bg-slate-900 p-1.5 rounded border border-slate-800 sm:col-span-2">
                          <span className="text-slate-400 block">{t('evidence.programme.oosWindow')}</span>
                          <span className="font-code text-slate-200">{segmentsText(test.holdout.segments)}</span>
                        </div>
                        <div className="bg-slate-900 p-1.5 rounded border border-slate-800">
                          <span className="text-slate-400 block">{t('evidence.programme.periods')}</span>
                          <span className="font-code text-slate-200">
                            {t('evidence.programme.periodsValue', { n: test.holdout.n_periods, h: test.holdout.period_hours })}
                          </span>
                        </div>
                        <div className="bg-slate-900 p-1.5 rounded border border-slate-800">
                          <span className="text-slate-400 block">{t('evidence.programme.sharpe')}</span>
                          <span className="font-code text-slate-200">{bps1(test.holdout.sharpe_annualized) ?? NO_DATA}</span>
                        </div>
                        <div className="bg-slate-900 p-1.5 rounded border border-slate-800 sm:col-span-2">
                          <span className="text-slate-400 block">{t('evidence.programme.netMean')}</span>
                          <span className="font-code text-slate-200">
                            {t('evidence.programme.netValue', {
                              mean: bps1(test.holdout.net_mean_bps),
                              lo: bps1(test.holdout.net_ci_low_bps),
                              hi: bps1(test.holdout.net_ci_high_bps),
                            })}
                          </span>
                        </div>
                      </div>
                      {test.holdout.criteria && (
                        <div className="flex flex-wrap gap-1.5">
                          {Object.entries(test.holdout.criteria).map(([key, status]) => (
                            <span key={key} className={`px-1.5 py-0.5 rounded border font-code text-[11px] ${criterionTone(status)}`}>
                              {key} {status}
                            </span>
                          ))}
                        </div>
                      )}
                      <code className="block font-code text-[11px] text-slate-500 break-all">{test.holdout.result_ref}</code>
                    </div>
                  )}
                  {test.evidence_ref && <code className="block font-code text-[11px] text-slate-500 break-all">{test.evidence_ref}</code>}
                </li>
              ))}
            </ul>
            {registries.tests.notCounted.length > 0 && (
              <p className="text-[11px] text-slate-400">{t('evidence.programme.notCounted', { n: registries.tests.notCounted.length })}</p>
            )}
          </div>
        </div>
      </div>

      {/* Alpha validity claim gate (decision record: ADR-0514). The web route is not wired
          (POST /api/research/claim-evaluate is an explicit 501): an evaluation needs a full claim
          submission, so the page names the hypothesis and the read-only CLI audit instead. */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-start justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="max-w-3xl">
            <div className="flex items-center space-x-2">
              <BarChart className="w-5 h-5 text-cyan-400" />
              <h3 className="font-bold text-base text-slate-100">
                {t('evidence.claim.title')}
              </h3>
            </div>
            <p className="text-xs text-slate-400 mt-1 leading-relaxed">
              {claimPolicy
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
                : t('evidence.claim.descUnavailable')}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="text-xs font-mono text-slate-400" htmlFor="claim-hypothesis">{t('evidence.claim.select')}</label>
            <select
              id="claim-hypothesis"
              value={selectedHypothesis}
              onChange={e => selectHypothesis(e.target.value)}
              disabled={hypotheses.length === 0}
              className="bg-slate-900 border border-slate-700 text-slate-100 text-xs rounded-lg px-2.5 py-1.5 font-mono max-w-[18rem]"
            >
              {hypotheses.length === 0 && <option value="">{t('evidence.claim.noHypotheses')}</option>}
              {hypotheses.map(h => (
                <option key={h.id} value={h.id}>{`${h.id} · ${h.name}`}</option>
              ))}
            </select>
            <span className="font-code text-[11px] text-slate-500">NOT_WIRED</span>
          </div>
        </div>

        <div className="mt-4 space-y-1.5 text-[12px] text-slate-400 leading-relaxed">
          <p>{t('evidence.claim.notWired')}</p>
          <code className="block font-code text-[11px] text-slate-300 break-all">
            {`sf alpha claim assess --hypothesis ${selectedHypothesis || '<id>'} --help`}
          </code>
        </div>

        {/* Real-market factor panel evidence table */}
        <div className="mt-6">
          <h4 className="text-xs font-mono font-bold text-slate-300 mb-3 flex items-center space-x-2">
            <span>{t('evidence.history.title')}</span>
          </h4>

          <div className="overflow-x-auto border border-slate-800 rounded-lg">
            <table className="w-full text-xs font-mono text-left">
              <thead className="bg-slate-900 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2.5 px-3">{t('evidence.history.col.id')}</th>
                  <th className="py-2.5 px-3">{t('evidence.history.col.factor')}</th>
                  <th className="py-2.5 px-3">{t('evidence.history.col.source')}</th>
                  <th className="py-2.5 px-3">{t('evidence.history.col.sampleN')}</th>
                  <th className="py-2.5 px-3">{t('evidence.history.col.icMean')}</th>
                  <th className="py-2.5 px-3">{t('evidence.history.col.icir')}</th>
                  <th className="py-2.5 px-3">{t('evidence.history.col.hitRate')}</th>
                  <th className="py-2.5 px-3">{t('evidence.history.col.stability')}</th>
                  <th className="py-2.5 px-3">{t('evidence.history.col.net')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 bg-slate-950/40">
                {validationEvidence.length === 0 && (
                  <tr>
                    <td colSpan={9} className="py-6 text-center text-slate-500">
                      {t('evidence.empty.evidence')}
                    </td>
                  </tr>
                )}
                {validationEvidence.map(ev => (
                  <tr key={ev.evidence_id} className="hover:bg-slate-900/50">
                    <td className="py-2.5 px-3 font-bold text-slate-200">{ev.evidence_id}</td>
                    <td className="py-2.5 px-3 text-cyan-400">{ev.factor_name ?? (ev as any).research_unit_ref ?? NO_DATA}</td>
                    <td className="py-2.5 px-3">
                      <span className="px-1.5 py-0.5 rounded text-[11px] bg-cyan-950 text-cyan-300 border border-cyan-800">
                        {ev.measurement_source ?? (ev as any).measurement_status ?? NO_DATA}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-300">{isNum(ev.sample_n) ? ev.sample_n : NO_DATA}</td>
                    <td className={`py-2.5 px-3 font-bold ${!isNum(ev.ic_mean) ? 'text-slate-400' : ev.ic_mean >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {formatNum(ev.ic_mean, 3)}
                    </td>
                    <td className="py-2.5 px-3 text-slate-300">{formatNum(ev.ic_ir, 2)}</td>
                    <td className="py-2.5 px-3 text-slate-300">{isNum(ev.hit_rate) ? `${(ev.hit_rate * 100).toFixed(1)}%` : NO_DATA}</td>
                    <td className="py-2.5 px-3 text-slate-300">{formatNum(ev.rolling_ic_stability, 2)}</td>
                    <td className="py-2.5 px-3 text-slate-300">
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
      </div>

      {/* Research credibility & overfitting protection suite */}
      <div className="bg-surface border border-cyan-900/50 rounded-xl p-5 shadow-2xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <div className="flex items-center space-x-2">
              <Scale className="w-5 h-5 text-cyan-400" />
              <h3 className="font-extrabold text-base text-slate-100">
                {t('evidence.credibility.title')}
              </h3>
              <span className="px-2 py-0.5 rounded-md text-[11px] font-bold bg-slate-900 text-slate-300 border border-slate-800">
                {t('evidence.credibility.badge', { id: credibilityFor ?? '--' })}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              {t('evidence.credibility.desc')}
            </p>
          </div>

          {credibilityEvidenceChain?.chain_integrity_signature && (
            <div className="flex items-center space-x-2 font-mono text-xs px-3 py-1.5 rounded bg-slate-900 border border-slate-800">
              <Lock className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-slate-400">{t('evidence.credibility.signature')}</span>
              <span className="text-emerald-400 font-bold">{credibilityEvidenceChain.chain_integrity_signature}</span>
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-xs">
          {/* Ledger chain of the selected hypothesis: the only credibility evidence the backend holds today */}
          <div className="space-y-2.5">
            <div className="flex items-center space-x-1.5 pb-2 border-b border-slate-800 font-bold text-slate-200">
              <Fingerprint className="w-4 h-4 text-cyan-400" />
              <span>{t('evidence.credibility.chainTitle')}</span>
            </div>
            {credibilityEvidenceChain ? (
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-[12px]">
                <dt className="text-slate-400">{t('evidence.credibility.chainStatus')}</dt>
                <dd className="font-code text-slate-200">{credibilityEvidenceChain.current_status ?? NO_DATA}</dd>
                <dt className="text-slate-400">{t('evidence.credibility.chainEvents')}</dt>
                <dd className="text-slate-200">{credibilityEvidenceChain.lifecycle_events?.length ?? NO_DATA}</dd>
                <dt className="text-slate-400">{t('evidence.credibility.chainEvidence')}</dt>
                <dd className="text-slate-200">{credibilityEvidenceChain.research_evidence?.length ?? NO_DATA}</dd>
                <dt className="text-slate-400">{t('evidence.credibility.chainDecisions')}</dt>
                <dd className="text-slate-200">{credibilityEvidenceChain.certification_decisions?.length ?? NO_DATA}</dd>
              </dl>
            ) : (
              <p className="text-[12px] text-slate-400 leading-relaxed">
                {credibilityChainDetail === 'HYPOTHESIS_NOT_IN_LEDGER'
                  ? t('evidence.credibility.notInLedger', { id: credibilityFor ?? NO_DATA })
                  : t('evidence.credibility.noChain', { detail: credibilityChainDetail })}
              </p>
            )}
          </div>

          {/* Purged / embargoed walk-forward: the backend route is an explicit 501, so no folds are shown */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <GitBranch className="w-4 h-4 text-cyan-400" />
                <span>{t('evidence.credibility.folds')}</span>
              </span>
              <span className="font-code text-[11px] text-slate-500">NOT_WIRED</span>
            </div>
            <p className="text-[12px] text-slate-400 leading-relaxed">{t('evidence.credibility.foldsNotWired')}</p>
          </div>

          {/* Deflated Sharpe: computed at certification from the candidate's stored out-of-sample returns */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <Scale className="w-4 h-4 text-amber-400" />
                <span>{t('evidence.credibility.dsrTitle')}</span>
              </span>
              <span className="font-code text-[11px] text-slate-500">
                {credibilityEvidenceChain?.deflated_sharpe ?? 'NOT_RUN'}
              </span>
            </div>
            <p className="text-[12px] text-slate-400 leading-relaxed">{t('evidence.credibility.dsrDesc')}</p>
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-[12px]">
              <dt className="text-slate-400">{t('evidence.credibility.dsrGate')}</dt>
              <dd className="text-slate-200">{num(standard?.dsr_min) ?? NO_DATA}</dd>
              <dt className="text-slate-400">{t('evidence.credibility.dsrTrialsLabel')}</dt>
              <dd className="text-slate-200">{num(standard?.dsr_trials) ?? NO_DATA}</dd>
            </dl>
          </div>
        </div>
      </div>

      {/* Production certification standard: layered cert-v2 (CHG-2026-11-012). Every value comes from
          GET /api/research/cost-model; when the backend does not return it the values read "--". */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="max-w-3xl">
            <div className="flex items-center space-x-2">
              <ShieldCheck className="w-5 h-5 text-cyan-400" />
              <h3 className="font-bold text-base text-slate-100">
                {t('evidence.gate.title', { version: standard?.rules_version })}
              </h3>
            </div>
            <p className="text-xs text-slate-400 mt-1 leading-relaxed">{t('evidence.gate.desc')}</p>
          </div>

          <div className="flex items-center space-x-3 text-xs font-mono">
            <span className="text-slate-400">{t('evidence.gate.current')}</span>
            <span className="px-2.5 py-1 rounded font-bold bg-amber-950 text-amber-400 border border-amber-800">
              {certificationRecord?.status ?? 'NONE'}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-4 text-xs">
          {certificationLayers.map(layer => (
            <div key={layer.title} className="p-4 bg-slate-950/70 border border-slate-800 rounded-lg space-y-2.5">
              <div className="pb-2 border-b border-slate-800 text-slate-200 font-bold">{layer.title}</div>
              <ul className="space-y-2.5 text-[12px] text-slate-300 leading-relaxed">
                {layer.rows.map(row => (
                  <li key={row.text} className="space-y-0.5">
                    <div>{row.text}</div>
                    {row.note && <div className="text-[11px] text-slate-400">{row.note}</div>}
                    {row.status && <code className="block font-code text-[11px] text-slate-500">{row.status}</code>}
                    {row.key && standard?.criteria.includes(row.key) && (
                      <code className="block font-code text-[11px] text-slate-500">{row.key}</code>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="space-y-1 text-[11px] text-slate-400 leading-relaxed">
          <p className="font-code text-slate-500">
            {standard ? `${t('evidence.gate.source')} ${costModel?.source}` : t('evidence.gate.unavailable')}
          </p>
        </div>
      </div>
    </div>
  );
};
