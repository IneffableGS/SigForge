import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { ClaimVerdict } from '../types';
import {
  BookOpen,
  Database,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Play,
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
  Check,
  X,
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import { formatNum, isNum, NO_DATA } from '../utils/math';
import { useI18n } from '../i18n';

const isoDay = (v: unknown): string => {
  if (typeof v !== 'string' || !v) return NO_DATA;
  const t = new Date(v);
  return Number.isNaN(t.getTime()) ? NO_DATA : t.toISOString().slice(0, 10);
};
const windowText = (w: { start?: string; end?: string } | null | undefined): string =>
  w && w.start && w.end ? `${w.start.slice(5, 10)} - ${w.end.slice(5, 10)}` : NO_DATA;

export const ResearchEvidenceView: React.FC = () => {
  const {
    datasets,
    researchRuns,
    validationEvidence,
    certificationRecord,
    evaluateClaimGate,
    backendConnected,
    refreshBackendData,
  } = useSigForge();

  const { t } = useI18n();
  const [selectedHypothesis, setSelectedHypothesis] = useState<string>('HYP-FACTOR-RET4H');
  const [claimVerdict, setClaimVerdict] = useState<ClaimVerdict | null>(null);
  const [isEvaluating, setIsEvaluating] = useState<boolean>(false);

  // Research credibility states
  const [credibilityFolds, setCredibilityFolds] = useState<any[]>([]);
  const [credibilityZeroLeakage, setCredibilityZeroLeakage] = useState<boolean | null>(null);  // unknown until the walk-forward answers: never a default pass
  const [credibilityEvidenceChain, setCredibilityEvidenceChain] = useState<any>(null);
  const [credibilityDsr, setCredibilityDsr] = useState<any>(null);
  const [credibilityTrials, setCredibilityTrials] = useState<number>(10);
  const [credibilityLoading, setCredibilityLoading] = useState<boolean>(false);

  // The hypothesis whose evidence is on screen: shown in the panel header so it never reads as another one's.
  const [credibilityFor, setCredibilityFor] = useState<string | null>(null);
  const fetchCredibilityEvidence = async (hypId: string) => {
    setCredibilityFor(hypId);
    setCredibilityLoading(true);
    try {
      const [wfRes, chainRes, dsrRes] = await Promise.all([
        apiFetch('/api/research/walk-forward', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ symbol: 'SOLUSDT', hypothesis_id: hypId }),
        }),
        apiFetch(`/api/research/evidence-chain/${hypId}`),
        apiFetch('/api/research/deflated-sharpe', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ observed_sharpe: 1.15, number_of_trials: credibilityTrials }),
        }),
      ]);

      if (wfRes.ok) {
        const data = await wfRes.json();
        setCredibilityFolds(data.folds || []);
        setCredibilityZeroLeakage(typeof data.zero_leakage_verified === 'boolean' ? data.zero_leakage_verified : null);
      }
      if (chainRes.ok) {
        const data = await chainRes.json();
        setCredibilityEvidenceChain(data.evidence_chain || null);
      }
      if (dsrRes.ok) {
        const data = await dsrRes.json();
        setCredibilityDsr(data.analysis || null);
      }
    } finally {
      setCredibilityLoading(false);
    }
  };

  React.useEffect(() => {
    fetchCredibilityEvidence(selectedHypothesis === 'HYP-FACTOR-RET4H' ? 'HR-C1' : selectedHypothesis);
  }, [credibilityTrials]);

  const handleEvaluate = async (hypoId: string) => {
    setIsEvaluating(true);
    setSelectedHypothesis(hypoId);
    const verdict = await evaluateClaimGate(hypoId);
    setClaimVerdict(verdict);
    await fetchCredibilityEvidence(hypoId);
    setIsEvaluating(false);
  };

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
            <div className="flex items-center space-x-2 bg-slate-900 px-3 py-1.5 rounded-lg border border-slate-800 font-mono text-xs">
              <span className="text-slate-400">{t('evidence.minEdge')}</span>
              <span className="text-cyan-400 font-bold">22.0 bps</span>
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
              {t('evidence.invariantBody1')}<strong>NONE</strong>{t('evidence.invariantBody2')}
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
                  <span className="font-bold text-cyan-400">{ds.symbol ?? (ds as any).dataset_ref ?? NO_DATA} ({ds.timeframe ?? NO_DATA})</span>
                  {ds.pit_compliant === true ? (
                    <span className="px-1.5 py-0.5 rounded text-[11px] bg-emerald-950 text-emerald-400 border border-emerald-800 font-bold">
                      {t('evidence.datasets.pitOk')}
                    </span>
                  ) : (
                    <span className="px-1.5 py-0.5 rounded text-[11px] bg-slate-900 text-slate-400 border border-slate-700 font-bold">
                      {t('evidence.datasets.pitUnverified')}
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
            {researchRuns.map(run => (
              <div key={run.run_id} className="p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg text-xs font-mono space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-200">{run.run_id}</span>
                  <span className="text-[11px] text-cyan-400 font-mono">{run.code_version ?? NO_DATA}</span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-[11px] pt-1">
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
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Validation evidence & Alpha validity claim gate evaluator (decision record: ADR-0514) */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <div className="flex items-center space-x-2">
              <BarChart className="w-5 h-5 text-cyan-400" />
              <h3 className="font-bold text-base text-slate-100">
                {t('evidence.claim.title')}
              </h3>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              {t('evidence.claim.desc')}
            </p>
          </div>

          <div className="flex items-center space-x-2">
            <span className="text-xs font-mono text-slate-400">{t('evidence.claim.select')}</span>
            <select
              value={selectedHypothesis}
              onChange={e => handleEvaluate(e.target.value)}
              className="bg-slate-900 border border-slate-700 text-slate-100 text-xs rounded-lg px-2.5 py-1.5 font-mono"
            >
              <option value="HYP-FACTOR-RET4H">{`HYP-FACTOR-RET4H (ret_4h · ${t('evidence.claim.panel')})`}</option>
              <option value="HYP-FACTOR-RET24H">{`HYP-FACTOR-RET24H (ret_24h · ${t('evidence.claim.panel')})`}</option>
              <option value="HYP-FACTOR-VOL24H">{`HYP-FACTOR-VOL24H (vol_24h · ${t('evidence.claim.panel')})`}</option>
            </select>
            <button
              onClick={() => handleEvaluate(selectedHypothesis)}
              disabled={isEvaluating}
              className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs flex items-center space-x-1.5"
            >
              <Play className="w-3.5 h-3.5 fill-current" />
              <span>{isEvaluating ? t('evidence.claim.evaluating') : t('evidence.claim.run')}</span>
            </button>
          </div>
        </div>

        {/* Claim Verdict Output */}
        {claimVerdict && (
          <div className="mt-5 p-4 bg-slate-950/80 border border-slate-800 rounded-xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <span className="text-xs font-mono text-slate-400">{t('evidence.claim.verdictFor', { id: claimVerdict.hypothesis_id })}</span>
                <span
                  className={`px-2.5 py-1 rounded text-xs font-mono font-black border ${
                    claimVerdict.verdict === 'CLAIMED'
                      ? 'bg-emerald-950 text-emerald-400 border-emerald-800'
                      : claimVerdict.verdict === 'FALSIFIED'
                      ? 'bg-rose-950 text-rose-300 border-rose-800'
                      : 'bg-amber-950 text-amber-400 border-amber-800'
                  }`}
                >
                  {claimVerdict.verdict}
                </span>
              </div>
              <span className="text-[11px] font-mono text-slate-400">
                {t('evidence.claim.zeroWrite', { state: claimVerdict.is_zero_write ? t('evidence.claim.zeroWritePass') : t('evidence.claim.zeroWriteFail') })}
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
              <div className="p-2.5 bg-slate-900 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[11px]">{t('evidence.claim.icMean')}</span>
                <span className="font-bold text-slate-100">{claimVerdict.aggregate_ic_mean.toFixed(4)}</span>
              </div>
              <div className="p-2.5 bg-slate-900 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[11px]">{t('evidence.claim.ciLower')}</span>
                <span className={`font-bold ${claimVerdict.ci_95_lower > 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {claimVerdict.ci_95_lower.toFixed(4)}
                </span>
              </div>
              <div className="p-2.5 bg-slate-900 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[11px]">{t('evidence.claim.cycles')}</span>
                <span className="font-bold text-slate-100">{t('evidence.claim.cyclesValue', { n: claimVerdict.cycles_covered })}</span>
              </div>
              <div className="p-2.5 bg-slate-900 rounded-lg border border-slate-800">
                <span className="text-slate-400 block text-[11px]">{t('evidence.claim.evidence')}</span>
                <span className="font-bold text-cyan-400">{t('evidence.claim.evidenceValue', { n: claimVerdict.evaluated_evidence_count })}</span>
              </div>
            </div>

            <div className="space-y-1.5 pt-2">
              <span className="text-xs font-mono font-bold text-slate-300">{t('evidence.claim.reasons')}</span>
              <ul className="space-y-1 text-xs font-mono">
                {claimVerdict.reasons.map((reason, idx) => (
                  <li key={idx} className="flex items-start space-x-2 text-slate-400">
                    <span className="text-cyan-400">•</span>
                    <span>{reason}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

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
                  <th className="py-2.5 px-3">{t('evidence.history.col.action')}</th>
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
                    <td className="py-2.5 px-3">
                      <button
                        onClick={() => handleEvaluate(ev.hypothesis_id)}
                        className="text-cyan-400 hover:text-cyan-300 underline text-[11px]"
                      >
                        {t('evidence.history.audit')}
                      </button>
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

          {credibilityEvidenceChain && (
            <div className="flex items-center space-x-2 font-mono text-xs px-3 py-1.5 rounded bg-slate-900 border border-slate-800">
              <Lock className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-slate-400">{t('evidence.credibility.signature')}</span>
              <span className="text-emerald-400 font-bold">{credibilityEvidenceChain.chain_integrity_signature}</span>
            </div>
          )}
        </div>

        {/* 2-Column: Purged Walk-Forward Visualizer & Deflated Sharpe Calculator */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 font-mono text-xs">
          {/* Left: Purged Walk-Forward Cross-Validation Folds */}
          <div className="space-y-3 lg:pr-6 lg:border-r border-slate-800">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <GitBranch className="w-4 h-4 text-cyan-400" />
                <span>{t('evidence.credibility.folds')}</span>
              </span>
              <span
                className={`inline-flex items-center gap-1 text-[11px] font-semibold ${
                  credibilityZeroLeakage === null ? 'text-slate-500' : credibilityZeroLeakage ? 'text-emerald-400' : 'text-amber-400'
                }`}
              >
                {credibilityZeroLeakage === false ? <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" /> : <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />}
                {credibilityZeroLeakage === null
                  ? t('evidence.credibility.leakNotRun')
                  : credibilityZeroLeakage
                  ? t('evidence.credibility.zeroLeak')
                  : t('evidence.credibility.leak')}
              </span>
            </div>

            <div className="space-y-2.5">
              {credibilityFolds.length === 0 && <p className="py-6 text-center text-xs text-slate-500">{t('evidence.empty.folds')}</p>}
              {credibilityFolds.map(fold => (
                <div key={fold.fold_index} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800/80 space-y-1.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-slate-200">{t('evidence.credibility.fold', { n: fold.fold_index })}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[11px] font-bold ${
                        fold.passed_hurdle
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                          : 'bg-rose-950 text-rose-300 border border-rose-800'
                      }`}
                    >
                      {t('evidence.credibility.oosNet', { bps: fold.oos_net_edge_bps })}
                    </span>
                  </div>

                  {/* Visual timeline bar */}
                  <div className="grid grid-cols-12 h-5 rounded-md overflow-hidden text-[11px] font-semibold">
                    <div className="col-span-6 bg-cyan-600 text-slate-950 flex items-center justify-center" title={t('evidence.credibility.trainWin')}>
                      {t('evidence.credibility.barTrain')}
                    </div>
                    <div className="col-span-1 bg-slate-700 text-slate-200 flex items-center justify-center" title={t('evidence.credibility.purge')}>
                      P
                    </div>
                    <div className="col-span-1 bg-slate-800 text-slate-300 flex items-center justify-center" title={t('evidence.credibility.embargo')}>
                      E
                    </div>
                    <div className="col-span-4 bg-cyan-900 text-cyan-300 flex items-center justify-center" title={t('evidence.credibility.oosWin')}>
                      {t('evidence.credibility.barOos')}
                    </div>
                  </div>

                  <div className="flex justify-between text-[11px] text-slate-400 pt-1">
                    <span>{t('evidence.credibility.trainRange', { from: fold.train_window.start_utc.split('T')[0], to: fold.train_window.end_utc.split('T')[0] })}</span>
                    <span>{t('evidence.credibility.oosRange', { from: fold.oos_window.start_utc.split('T')[0], to: fold.oos_window.end_utc.split('T')[0] })}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Right: Deflated Sharpe Ratio (DSR) & Overfitting Tool */}
          <div className="space-y-3">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <Scale className="w-4 h-4 text-amber-400" />
                <span>{t('evidence.credibility.dsrTitle')}</span>
              </span>
              <span className="text-[11px] text-slate-400">{t('evidence.credibility.penalty')}</span>
            </div>

            <p className="text-[11px] text-slate-400 font-sans">
              {t('evidence.credibility.dsrDesc')}
            </p>

            <div className="flex items-center space-x-3 pt-1">
              <label className="text-[11px] text-slate-300">{t('evidence.credibility.trials')}</label>
              <input
                type="number"
                min={1}
                max={500}
                value={credibilityTrials}
                onChange={e => setCredibilityTrials(Math.max(1, parseInt(e.target.value) || 1))}
                className="w-20 bg-slate-950 border border-slate-700 rounded px-2 py-1 text-xs text-cyan-400 font-bold"
              />
              <span className="text-[11px] text-slate-500">{t('evidence.credibility.trialsHint')}</span>
            </div>

            {credibilityDsr && (
              <div className="p-3 rounded-lg bg-slate-950 space-y-2">
                <div className="grid grid-cols-2 gap-2 text-[11px]">
                  <div>
                    <span className="text-slate-500">{t('evidence.credibility.observed')}</span>{' '}
                    <span className="text-slate-200 font-bold">{credibilityDsr.observed_sharpe}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">{t('evidence.credibility.expectedMax')}</span>{' '}
                    <span className="text-amber-400 font-bold">{credibilityDsr.expected_maximum_sharpe}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">{t('evidence.credibility.dsr')}</span>{' '}
                    <span className="text-cyan-400 font-bold">{credibilityDsr.deflated_sharpe_ratio}</span>
                  </div>
                  <div>
                    <span className="text-slate-500">{t('evidence.credibility.pValue')}</span>{' '}
                    <span className={credibilityDsr.is_statistically_significant ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
                      {credibilityDsr.p_value} {credibilityDsr.is_statistically_significant ? t('evidence.credibility.pass') : t('evidence.credibility.overfit')}
                    </span>
                  </div>
                </div>

                <div
                  className={`p-2 rounded-lg text-[11px] flex items-start gap-1.5 ${
                    credibilityDsr.is_statistically_significant
                      ? 'bg-emerald-950/60 text-emerald-300 border border-emerald-800'
                      : 'bg-rose-950/60 text-rose-300 border border-rose-800'
                  }`}
                >
                  {credibilityDsr.is_statistically_significant ? (
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-px" aria-hidden="true" />
                  ) : (
                    <XCircle className="w-3.5 h-3.5 shrink-0 mt-px" aria-hidden="true" />
                  )}
                  <span>
                    {credibilityDsr.is_statistically_significant
                      ? t('evidence.credibility.verified')
                      : t('evidence.credibility.overfitDetected')}
                  </span>
                </div>
              </div>
            )}

            {/* Regime Stratification Breakdown */}
            {credibilityEvidenceChain?.regime_stratification && (
              <div className="space-y-1.5 pt-2 border-t border-slate-800 text-[11px]">
                <span className="font-bold text-slate-300">{t('evidence.credibility.regimeSlicing')}</span>
                <div className="grid grid-cols-2 gap-1.5">
                  {credibilityEvidenceChain.regime_stratification.map((r: any) => (
                    <div key={r.regime} className="p-1.5 rounded bg-slate-950/60 border border-slate-800/80 flex justify-between">
                      <span className="text-slate-400 capitalize">{r.regime}:</span>
                      <span className={`inline-flex items-center gap-1 ${r.passed_regime_hurdle ? 'text-emerald-400 font-bold' : 'text-amber-400 font-bold'}`}>
                        {r.net_edge_bps} bps
                        {r.passed_regime_hurdle ? <Check className="w-3 h-3" aria-hidden="true" /> : <X className="w-3 h-3" aria-hidden="true" />}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 22.0 bps Production Certification Gate & Cost Model Section */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <div className="flex items-center space-x-2">
              <ShieldAlert className="w-5 h-5 text-amber-400" />
              <h3 className="font-bold text-base text-slate-100">
                {t('evidence.gate.title')}
              </h3>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              {t('evidence.gate.desc1')}<strong>DEC-CERTAUTH-2026-09-16</strong>{t('evidence.gate.desc2')}<strong>HG-MQ-THRESHOLD-2026-09-26</strong>{t('evidence.gate.desc3')}
            </p>
          </div>

          <div className="flex items-center space-x-3 text-xs font-mono">
            <span className="text-slate-400">{t('evidence.gate.current')}</span>
            <span className="px-2.5 py-1 rounded font-bold bg-amber-950 text-amber-400 border border-amber-800">
              {certificationRecord?.status ?? 'NONE'}
            </span>
          </div>
        </div>

        {/* 3-Column Cost and Threshold Mechanism Explanation */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs font-mono">
          {/* Column 1: Transaction Cost Model (18.1 bps Floor) */}
          <div className="p-4 bg-slate-950/70 border border-slate-800 rounded-lg space-y-2.5">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800 text-slate-300 font-bold">
              <span>{t('evidence.gate.costTitle')}</span>
              <span className="text-rose-400 font-extrabold">{t('evidence.gate.costBase')}</span>
            </div>
            <div className="space-y-1.5 text-slate-400 text-[11px]">
              <div className="flex justify-between">
                <span>{t('evidence.gate.taker')}</span>
                <span className="text-slate-200 font-bold">10.0 bps</span>
              </div>
              <div className="flex justify-between">
                <span>{t('evidence.gate.spread')}</span>
                <span className="text-slate-200 font-bold">4.0 bps</span>
              </div>
              <div className="flex justify-between">
                <span>{t('evidence.gate.slippage')}</span>
                <span className="text-slate-200 font-bold">4.0 bps</span>
              </div>
              <div className="flex justify-between">
                <span>{t('evidence.gate.buffer')}</span>
                <span className="text-slate-200 font-bold">0.1 bps</span>
              </div>
              <div className="pt-2 border-t border-slate-800/80 text-slate-300">
                <span>{t('evidence.gate.total')}</span>
                <span className="text-rose-400 font-bold">18.1 bps</span>
              </div>
            </div>
          </div>

          {/* Column 2: Where 22.0 bps Acts (The Certification Gate) */}
          <div className="p-4 bg-slate-950/70 border border-slate-800 rounded-lg space-y-2.5">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800 text-slate-300 font-bold">
              <span>{t('evidence.gate.whereTitle')}</span>
              <span className="text-cyan-400 font-extrabold">{t('evidence.gate.whereBadge')}</span>
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              {t('evidence.gate.whereDesc1')}<strong>{t('evidence.gate.whereNot')}</strong>{t('evidence.gate.whereDesc2')}<strong>{t('evidence.gate.whereStrong')}</strong>{t('evidence.gate.whereDesc3')}
            </p>
            <div className="p-2 bg-slate-900 rounded text-[11px] text-cyan-300 space-y-1">
              <div>{t('evidence.gate.formula1')}</div>
              <div>{t('evidence.gate.formula2')}</div>
              <div>{t('evidence.gate.formula3')}</div>
            </div>
          </div>

          {/* Column 3: Why 22.0 bps is Critical (Capital Protection) */}
          <div className="p-4 bg-slate-950/70 border border-slate-800 rounded-lg space-y-2.5">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800 text-slate-300 font-bold">
              <span>{t('evidence.gate.safetyTitle')}</span>
              <span className="text-slate-300 font-extrabold">{t('evidence.gate.safetyBadge')}</span>
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              {t('evidence.gate.safetyDesc')}
            </p>
          </div>
        </div>

        {/* Current Empirical Verdict Callout */}
        <div className="p-3.5 bg-slate-900/90 border border-slate-800 rounded-lg text-xs font-mono space-y-1">
          <div className="text-slate-300 font-bold flex items-center justify-between">
            <span>{t('evidence.gate.baseline')}</span>
            <span className="text-amber-400 font-extrabold">CERTIFIED_CANDIDATE = NONE</span>
          </div>
          <p className="text-slate-400 text-[11px] pt-1">
            {t('evidence.gate.baselineBody1')}<strong>NONE</strong>{t('evidence.gate.baselineBody2')}
          </p>
        </div>
      </div>
    </div>
  );
};
