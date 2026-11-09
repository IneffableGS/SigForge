import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import {
  Brain,
  Sparkles,
  GitBranch,
  ShieldAlert,
  ShieldCheck,
  Activity,
  Layers,
  ArrowRight,
  TrendingUp,
  Clock,
  RotateCcw,
  Zap,
  BarChart2,
  Lock,
  Database,
  AlertOctagon,
  Check,
  AlertTriangle,
} from 'lucide-react';
import { CopilotPanel } from './CopilotPanel';
import { ComputeInfraView } from './ComputeInfraView';
import { apiFetch } from '../utils/api';
import { formatBps, isNum, NO_DATA } from '../utils/math';
import { useI18n } from '../i18n';

/** A HUD value's colour: neutral when missing (DESIGN.md: The Neutral Absence Rule). */
const tone = (v: unknown, present: string) => (v === null || v === undefined ? 'text-slate-500' : present);

export const AIModelRegistryView: React.FC = () => {
  const {
    models,
    experiments,
    observabilityMetrics,
    compareModels,
  } = useSigForge();
  const { t } = useI18n();

  // Model comparison state
  const [benchmarkId, setBenchmarkId] = useState<string>('');  // picked from the registered models, never a preset id
  const [challengerId, setChallengerId] = useState<string>('');
  const [comparisonResult, setComparisonResult] = useState<any>(null);
  const [comparing, setComparing] = useState(false);

  // Baseline seal state
  const [baselineReport, setBaselineReport] = useState<any>(null);
  // The verify endpoint answers 501 NOT_WIRED until a REST runner exists: show that, never a constant "verified".
  const [baselineError, setBaselineError] = useState<string | null>(null);
  const [verifyingBaseline, setVerifyingBaseline] = useState(false);

  const handleVerifyBaseline = async () => {
    setVerifyingBaseline(true);
    try {
      const res = await apiFetch('/api/baseline/verify');
      if (res.ok) {
        const data = await res.json();
        setBaselineReport(data.verification ?? null);
        setBaselineError(data.verification ? null : `HTTP ${res.status}`);
      } else {
        let detail = `HTTP ${res.status}`;
        try {
          const body = await res.json();
          if (body?.detail) detail = `HTTP ${res.status}: ${body.detail}`;
        } catch {
          // keep the status
        }
        setBaselineReport(null);
        setBaselineError(detail);
      }
    } catch (exc) {
      setBaselineReport(null);
      setBaselineError(String(exc));
    } finally {
      setVerifyingBaseline(false);
    }
  };

  // Strategy lifecycle states
  const [lifecycleDecay, setLifecycleDecay] = useState<any[]>([]);
  const [lifecycleDrift, setLifecycleDrift] = useState<any[]>([]);
  const [lifecycleKnowledge, setLifecycleKnowledge] = useState<any[]>([]);
  const [lifecycleRecs, setLifecycleRecs] = useState<any[]>([]);

  const fetchLifecycleData = async () => {
    try {
      const [dRes, drRes, kRes, rRes] = await Promise.all([
        apiFetch('/api/lifecycle/decay'),
        apiFetch('/api/lifecycle/drift'),
        apiFetch('/api/lifecycle/knowledge-base'),
        apiFetch('/api/lifecycle/recommendations'),
      ]);
      if (dRes.ok) setLifecycleDecay((await dRes.json()).decay_trackers || []);
      if (drRes.ok) setLifecycleDrift((await drRes.json()).drift_metrics || []);
      if (kRes.ok) setLifecycleKnowledge((await kRes.json()).knowledge || []);
      if (rRes.ok) setLifecycleRecs((await rRes.json()).recommendations || []);
    } catch {
      // ignore
    }
  };

  // Foundation model benchmarks (Kronos vs Chronos-Bolt)
  const [benchmarks, setBenchmarks] = useState<any[]>([]);
  const [runningBenchmark, setRunningBenchmark] = useState(false);

  const fetchBenchmarks = async () => {
    try {
      const res = await apiFetch('/api/models/benchmark/results');
      if (res.ok) {
        const data = await res.json();
        setBenchmarks(data.results || []);
      }
    } catch {
      // ignore
    }
  };

  const handleRunBenchmark = async () => {
    setRunningBenchmark(true);
    try {
      const res = await apiFetch('/api/models/benchmark/run', { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setBenchmarks(data.results || []);
      }
    } finally {
      setRunningBenchmark(false);
    }
  };

  React.useEffect(() => {
    fetchLifecycleData();
    fetchBenchmarks();
  }, []);

  const handleApproveRecommendation = async (recId: string) => {
    try {
      const res = await apiFetch('/api/lifecycle/recommendations/approve', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ recommendation_id: recId, approver: 'HUMAN_GOVERNOR' }),
      });
      if (res.ok) {
        await fetchLifecycleData();
      }
    } catch {
      // ignore
    }
  };

  const handleRunComparison = async () => {
    setComparing(true);
    try {
      const result = await compareModels(benchmarkId, challengerId);
      setComparisonResult(result);
    } finally {
      setComparing(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Platform Title & Invariant Banner */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <Brain className="w-5 h-5 text-cyan-400" />
            <h2 className="text-lg font-bold text-slate-100">{t('models.title')}</h2>
            <span className="text-[11px] px-2 py-0.5 rounded-md bg-slate-900 text-slate-400 border border-slate-800">
              {t('models.badge')}
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            {t('models.subtitle')}
          </p>
        </div>

        {/* Strict Invariant Callout */}
        <div className="flex items-center space-x-2 px-3 py-1.5 rounded-lg bg-amber-950/40 border border-amber-800/60 text-amber-300 text-xs font-mono">
          <Lock className="w-4 h-4 text-amber-400 flex-shrink-0" />
          <span>{t('models.invariant')}</span>
        </div>
      </div>

      {/* Observability & Telemetry HUD */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 font-mono">
        <div className="bg-surface border border-slate-800/80 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">{t('models.hud.uptime')}</div>
          <div className="text-base font-bold text-slate-200 mt-1 flex items-center space-x-1">
            <Clock className="w-3.5 h-3.5 text-cyan-400" />
            <span>{observabilityMetrics?.server_uptime_seconds != null ? `${observabilityMetrics.server_uptime_seconds}s` : '--'}</span>
          </div>
        </div>

        <div className="bg-surface border border-slate-800/80 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">{t('models.hud.api')}</div>
          <div className={`text-base font-bold mt-1 flex items-center space-x-1 ${tone(observabilityMetrics?.total_api_requests, 'text-slate-200')}`}>
            <Activity className="w-3.5 h-3.5" />
            <span>{observabilityMetrics?.total_api_requests ?? '--'}</span>
          </div>
        </div>

        <div className="bg-surface border border-slate-800/80 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">{t('models.hud.auths')}</div>
          <div className={`text-base font-bold mt-1 ${tone(observabilityMetrics?.active_authorizations, 'text-slate-200')}`}>
            {observabilityMetrics?.active_authorizations ?? '--'}
          </div>
        </div>

        <div className="bg-surface border border-slate-800/80 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">{t('models.hud.attempts')}</div>
          <div className={`text-base font-bold mt-1 ${tone(observabilityMetrics?.consumed_attempts, 'text-slate-200')}`}>
            {observabilityMetrics?.consumed_attempts ?? '--'}
          </div>
        </div>

        <div className="bg-surface border border-slate-800/80 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">{t('models.hud.reconciled')}</div>
          {/* missing -> neutral "--"; desync is a failure, never pass-green */}
          <div
            className={`text-base font-bold mt-1 flex items-center space-x-1 ${
              observabilityMetrics?.reconciliation_balanced == null
                ? 'text-slate-500'
                : observabilityMetrics.reconciliation_balanced
                ? 'text-emerald-400'
                : 'text-rose-400'
            }`}
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>
              {observabilityMetrics?.reconciliation_balanced == null
                ? '--'
                : observabilityMetrics.reconciliation_balanced
                ? t('models.hud.balanced')
                : t('models.hud.desync')}
            </span>
          </div>
        </div>

        <div className="bg-surface border border-slate-800/80 rounded-lg p-3">
          <div className="text-[11px] text-slate-400">{t('models.hud.gate')}</div>
          <div className={`text-base font-bold mt-1 ${tone(observabilityMetrics?.production_min_edge_bps, 'text-slate-200')}`}>
            {observabilityMetrics?.production_min_edge_bps != null ? `${observabilityMetrics.production_min_edge_bps} bps` : '--'}
          </div>
        </div>
      </div>

      {/* Baseline seal & integrity verification panel */}
      <div className="bg-surface border border-slate-800 rounded-xl p-4 shadow-lg flex flex-col md:flex-row items-start md:items-center justify-between gap-4 font-mono text-xs">
        <div className="space-y-1">
          <div className="flex items-center space-x-2">
            <ShieldCheck className="w-4 h-4 text-slate-400" />
            <span className="font-bold text-slate-200">{t('models.baseline.title')}</span>
            <span
              className={`px-1.5 py-0.5 rounded-md border text-[11px] ${
                baselineReport
                  ? 'bg-emerald-950 text-emerald-400 border-emerald-800'
                  : baselineError
                  ? 'bg-amber-950 text-amber-400 border-amber-800'
                  : 'bg-slate-900 text-slate-400 border-slate-800'
              }`}
            >
              {baselineReport ? t('models.baseline.verified') : baselineError ? t('models.baseline.notWired') : t('models.baseline.notRun')}
            </span>
          </div>
          <p className="text-[11px] text-slate-400 font-sans">
            {t('models.baseline.desc')}
          </p>
          {baselineError && !baselineReport && (
            <div className="pt-1.5 text-[11px] text-amber-400 font-code [overflow-wrap:anywhere]">{baselineError}</div>
          )}
          {baselineReport && (
            <div className="pt-1.5 text-[11px] text-emerald-400 flex items-center gap-1">
              <Check className="w-3.5 h-3.5" aria-hidden="true" /> {baselineReport.evidence_summary} ({baselineReport.verified_at_utc.split('T')[1].split('.')[0]} UTC)
            </div>
          )}
        </div>

        <button
          onClick={handleVerifyBaseline}
          disabled={verifyingBaseline}
          className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold border border-slate-700 flex items-center space-x-1.5 flex-shrink-0 transition-all text-xs"
        >
          {verifyingBaseline ? (
            <RotateCcw className="w-3.5 h-3.5 animate-spin text-cyan-400" />
          ) : (
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
          )}
          <span>{verifyingBaseline ? t('models.baseline.verifying') : t('models.baseline.verify')}</span>
        </button>
      </div>

      {/* Foundation time-series benchmark suite (AAAI 2026 Kronos vs Chronos-Bolt) */}
      <div className="bg-surface border border-cyan-900/60 rounded-xl p-5 shadow-xl space-y-4">
        <div className="flex flex-wrap items-center justify-between pb-3 border-b border-slate-800 gap-3">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-5 h-5 text-cyan-400" />
            <div>
              <div className="flex items-center space-x-2">
                <h3 className="font-extrabold text-sm text-slate-100">
                  {t('models.bench.title')}
                </h3>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-800">
                  {t('models.bench.badge')}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                {t('models.bench.desc')}
              </p>
            </div>
          </div>

          <button
            onClick={handleRunBenchmark}
            disabled={runningBenchmark}
            className="px-3.5 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs flex items-center gap-1.5 transition-all shadow-md"
          >
            <RotateCcw className={`w-3.5 h-3.5 ${runningBenchmark ? 'animate-spin' : ''}`} />
            <span>{runningBenchmark ? t('models.bench.running') : t('models.bench.run')}</span>
          </button>
        </div>

        {/* Benchmark Matrix Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 text-[11px]">
                <th className="pb-2">{t('models.bench.col.model')}</th>
                <th className="pb-2">{t('models.bench.col.horizon')}</th>
                <th className="pb-2">RankIC</th>
                <th className="pb-2">IC_IR</th>
                <th className="pb-2">{t('models.bench.col.dirAcc')}</th>
                <th className="pb-2">{t('models.bench.col.gross')}</th>
                <th className="pb-2">{t('models.bench.col.friction')}</th>
                <th className="pb-2">{t('models.bench.col.net')}</th>
                <th className="pb-2">{t('models.bench.col.gate')}</th>
                <th className="pb-2">ONNX SHA-256</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {!benchmarks.length && (
                <tr>
                  <td colSpan={10} className="py-6 text-center text-xs text-slate-400 font-sans">{t('models.empty.bench')}</td>
                </tr>
              )}
              {benchmarks.map(b => {
                const passed = b.gate_passed_22bps;
                return (
                  <tr key={b.model_id} className="hover:bg-slate-900/40 transition-colors">
                    <td className="py-2.5 pr-2 font-bold text-slate-200">
                      {b.model_name}
                    </td>
                    <td className="py-2.5 pr-2 text-cyan-300 font-bold">{b.horizon}</td>
                    <td className="py-2.5 pr-2 text-slate-300">{b.rank_ic.toFixed(3)}</td>
                    <td className="py-2.5 pr-2 text-slate-300">{b.ic_ir.toFixed(2)}</td>
                    <td className="py-2.5 pr-2 text-slate-300">{b.directional_accuracy_pct.toFixed(1)}%</td>
                    <td className="py-2.5 pr-2 text-slate-300">+{b.gross_edge_bps.toFixed(1)} bps</td>
                    <td className="py-2.5 pr-2 text-rose-400">-{b.friction_floor_bps.toFixed(1)} bps</td>
                    <td className={`py-2.5 pr-2 font-bold ${passed ? 'text-emerald-400' : 'text-amber-400'}`}>
                      {b.net_edge_bps > 0 ? '+' : ''}{b.net_edge_bps.toFixed(1)} bps
                    </td>
                    <td className="py-2.5 pr-2">
                      <span
                        className={`px-2 py-0.5 rounded text-[11px] font-bold border ${
                          passed
                            ? 'bg-emerald-950/80 text-emerald-300 border-emerald-800'
                            : 'bg-rose-950/80 text-rose-300 border-rose-800'
                        }`}
                      >
                        {b.adr0514_verdict}
                      </span>
                    </td>
                    <td className="py-2.5 text-[11px] text-slate-400">
                      <code>{b.onnx_artifact_sha256.substring(0, 10)}...</code>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div className="p-3 bg-slate-950/60 border border-slate-800/80 rounded-lg text-xs font-mono flex items-center justify-between text-slate-400">
          <div>
            {t('models.bench.friction1')}<strong>18.1 bps</strong>{t('models.bench.friction2')}
          </div>
          <div>
            {t('models.bench.gate1')}<strong>{t('models.bench.gate2')}</strong>{t('models.bench.gate3')}<code>docs/research/timeseries_benchmark_report.md</code>
          </div>
        </div>
      </div>

      {/* Model Catalog Grid */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-extrabold text-slate-300 flex items-center space-x-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            <span>{t('models.catalog.title', { n: models.length })}</span>
          </h3>
          <span className="text-xs text-slate-400 font-mono">{t('models.catalog.lineage')}</span>
        </div>

        {!models.length && <div className="py-6 text-center text-xs text-slate-400">{t('models.empty.catalog')}</div>}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {models.map(m => (
            <div
              key={m.model_id}
              className="bg-surface border border-slate-800 rounded-xl p-4 flex flex-col justify-between hover:border-slate-700 transition-all shadow-md"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-bold text-slate-100 line-clamp-1">{m.name}</span>
                  <span
                    className={`text-[11px] font-mono px-1.5 py-0.5 rounded font-bold ${
                      m.status === 'ACTIVE_CANDIDATE'
                        ? 'bg-cyan-950 text-cyan-300 border border-cyan-800'
                        : m.status === 'VALIDATING'
                        ? 'bg-amber-950 text-amber-300 border border-amber-800'
                        : m.status === 'BENCHMARK'
                        ? 'bg-blue-950 text-blue-300 border border-blue-800'
                        : 'bg-rose-950 text-rose-300 border border-rose-800'
                    }`}
                  >
                    {m.status.replace('_', ' ')}
                  </span>
                </div>

                <div className="text-[11px] font-mono text-slate-400 mt-1 flex items-center justify-between">
                  <span>{m.model_id}</span>
                  <span className="text-slate-300">v{m.version}</span>
                </div>

                <p className="text-xs text-slate-400 mt-2 line-clamp-2">{m.description}</p>

                <div className="mt-3 pt-3 border-t border-slate-800/80 space-y-1.5 font-mono text-xs">
                  <div className="flex justify-between text-slate-400">
                    <span>{t('models.catalog.arch')}</span>
                    <span className="text-slate-200 text-[11px]">{m.architecture.split('_')[0]}</span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>{t('models.catalog.horizon')}</span>
                    <span className="text-slate-200">{m.prediction_horizon} • {m.target_symbol}</span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>IC / IC_IR:</span>
                    <span className="text-cyan-400 font-bold">
                      {m.metrics.information_coefficient_ic.toFixed(3)} / {m.metrics.ic_information_ratio.toFixed(2)}
                    </span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>{t('models.catalog.directional')}</span>
                    <span className="text-emerald-400 font-bold">
                      {m.metrics.directional_accuracy_pct}%
                    </span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>{t('models.catalog.netEdge')}</span>
                    <span
                      className={`font-bold ${
                        m.metrics.simulated_net_edge_bps >= 22.0 ? 'text-emerald-400' : 'text-amber-400'
                      }`}
                    >
                      {m.metrics.simulated_net_edge_bps.toFixed(1)} / 22.0
                    </span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>{t('models.catalog.latency')}</span>
                    <span className="text-slate-300">{m.metrics.inference_latency_ms} ms</span>
                  </div>
                </div>
              </div>

              <div className="mt-3 pt-2 text-[11px] text-slate-500 font-mono truncate">
                {t('models.catalog.features', { list: m.features_used.join(', ') })}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Two Column Layout: Model Comparison & Experiment Tracker */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: Benchmark vs. Challenger Model Comparison */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <BarChart2 className="w-4 h-4 text-cyan-400" />
              <h3 className="font-bold text-sm text-slate-100">{t('models.compare.title')}</h3>
            </div>
            <span className="text-[11px] font-mono text-slate-400">{t('models.compare.badge')}</span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-mono text-slate-400 block mb-1">{t('models.compare.benchmark')}</label>
              <select
                value={benchmarkId}
                onChange={e => setBenchmarkId(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-xs font-mono text-slate-200"
              >
                <option value="">{models.length ? t('models.compare.choose') : t('models.empty.catalog')}</option>
                {models.map(m => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.name.substring(0, 28)}...
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-[11px] font-mono text-slate-400 block mb-1">{t('models.compare.challenger')}</label>
              <select
                value={challengerId}
                onChange={e => setChallengerId(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-xs font-mono text-slate-200"
              >
                <option value="">{models.length ? t('models.compare.choose') : t('models.empty.catalog')}</option>
                {models.map(m => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.name.substring(0, 28)}...
                  </option>
                ))}
              </select>
            </div>
          </div>

          <button
            onClick={handleRunComparison}
            disabled={comparing || models.length < 2 || !benchmarkId || !challengerId || benchmarkId === challengerId}
            className="w-full py-2 bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 disabled:text-slate-500 text-slate-950 font-bold rounded-lg text-xs font-mono transition-all flex items-center justify-center space-x-1.5"
          >
            {comparing ? <RotateCcw className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5" />}
            <span>{comparing ? t('models.compare.evaluating') : t('models.compare.run')}</span>
          </button>

          {comparisonResult && (
            <div className="space-y-3 pt-2">
              <div className="flex items-center justify-between text-xs font-mono p-2.5 rounded-lg bg-slate-900 border border-slate-800">
                <span className="text-slate-400">{t('models.compare.outcome')}</span>
                <span
                  className={`font-bold px-2 py-0.5 rounded ${
                    comparisonResult.overall_winner === 'CHALLENGER'
                      ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                      : comparisonResult.overall_winner === 'BENCHMARK'
                      ? 'bg-blue-950 text-blue-400 border border-blue-800'
                      : 'bg-slate-800 text-slate-300'
                  }`}
                >
                  {t('models.compare.winner', { w: comparisonResult.overall_winner })}
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead className="text-[11px] text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2">{t('models.compare.col.metric')}</th>
                      <th className="py-2 text-right">{t('models.compare.col.benchmark')}</th>
                      <th className="py-2 text-right">{t('models.compare.col.challenger')}</th>
                      <th className="py-2 text-right">{t('models.compare.col.delta')}</th>
                      <th className="py-2 text-right">{t('models.compare.col.advantage')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {comparisonResult.comparisons.map((c: any) => (
                      <tr key={c.metric_name} className="hover:bg-slate-800/30">
                        <td className="py-2 text-slate-300">{c.metric_name}</td>
                        <td className="py-2 text-right text-slate-400">{c.benchmark_value}</td>
                        <td className="py-2 text-right text-slate-200 font-bold">{c.challenger_value}</td>
                        <td
                          className={`py-2 text-right font-bold ${
                            c.delta > 0 ? 'text-emerald-400' : c.delta < 0 ? 'text-rose-400' : 'text-slate-400'
                          }`}
                        >
                          {c.delta > 0 ? `+${c.delta}` : c.delta}
                        </td>
                        <td className="py-2 text-right">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[11px] font-bold ${
                              c.winner === 'CHALLENGER'
                                ? 'bg-emerald-950 text-emerald-400'
                                : 'bg-blue-950 text-blue-400'
                            }`}
                          >
                            {c.winner}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="space-y-1 text-[11px] font-mono text-slate-400 pt-2 border-t border-slate-800/80">
                {comparisonResult.notes.map((note: string, idx: number) => (
                  <p key={idx}>• {note}</p>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right: Experiment Run Tracker & Lineage */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <GitBranch className="w-4 h-4 text-cyan-400" />
              <h3 className="font-bold text-sm text-slate-100">{t('models.exp.title')}</h3>
            </div>
            <span className="text-[11px] font-mono text-slate-400">{t('models.exp.badge')}</span>
          </div>

          <div className="space-y-3">
            {!experiments.length && <div className="py-6 text-center text-xs text-slate-400">{t('models.empty.exp')}</div>}
            {experiments.map(exp => (
              <div
                key={exp.experiment_id}
                className="bg-slate-900/80 border border-slate-800 rounded-lg p-3.5 space-y-2 font-mono text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-200">{exp.experiment_id}</span>
                  <span
                    className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                      exp.meets_oos_criteria
                        ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                        : 'bg-rose-950 text-rose-300 border border-rose-800'
                    }`}
                  >
                    {t('models.exp.gate', { state: exp.meets_oos_criteria ? t('models.exp.pass') : t('models.exp.fail') })}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-400">
                  <div>
                    <span className="text-slate-500">{t('models.exp.model')}</span> {exp.model_id}
                  </div>
                  <div>
                    <span className="text-slate-500">{t('models.exp.hypothesis')}</span> {exp.hypothesis_ref}
                  </div>
                  <div className="col-span-2 truncate">
                    <span className="text-slate-500">{t('models.exp.dataset')}</span> {exp.dataset_manifest_ref}
                  </div>
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-slate-800 text-[11px]">
                  <span className="text-slate-400">
                    {t('models.exp.oosWindow', { from: exp.oos_window.start_utc.split('T')[0], to: exp.oos_window.end_utc.split('T')[0] })}
                  </span>
                  <span className="text-amber-400 font-bold">
                    {t('models.exp.netEdge', { bps: exp.metrics.simulated_net_edge_bps })}
                  </span>
                </div>

                <p className="text-[11px] text-slate-400 italic bg-slate-950/60 p-2 rounded border border-slate-800/60">
                  "{exp.notes}"
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>

      <CopilotPanel />

      {/* Strategy lifecycle dashboard */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <div className="flex items-center space-x-2">
              <Activity className="w-5 h-5 text-cyan-400" />
              <h3 className="font-extrabold text-base text-slate-100">
                {t('models.lc.title')}
              </h3>
              <span className="px-2 py-0.5 rounded-md text-[11px] font-bold bg-slate-900 text-slate-400 border border-slate-800">
                {t('models.lc.badge')}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              {t('models.lc.desc')}
            </p>
          </div>
          <div className="flex items-center space-x-2 text-xs font-mono text-slate-400">
            <Lock className="w-3.5 h-3.5 text-amber-400" />
            <span>{t('models.lc.boundary')}</span>
          </div>
        </div>

        {/* 2-Column: Alpha Decay & Data Drift */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 font-mono text-xs">
          {/* Alpha Decay Monitor */}
          <div className="space-y-3 bg-slate-900/70 p-4 rounded-xl border border-slate-800">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <AlertOctagon className="w-4 h-4 text-amber-400" />
                <span>{t('models.lc.decayTitle')}</span>
              </span>
              <span className="text-[11px] text-slate-400">{t('models.lc.threshold')}</span>
            </div>

            <div className="space-y-2.5">
              {!lifecycleDecay.length && <div className="py-4 text-center text-xs text-slate-400">{t('lifecycle.empty.decay')}</div>}
              {lifecycleDecay.map(d => (
                <div key={d.hypothesis_id ?? d.tracker_id} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-200">{d.strategy_identity ?? d.tracker_id} ({d.symbol})</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[11px] font-bold ${
                        d.decay_status === 'HEALTHY'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                          : d.decay_status === 'DECAYING'
                          ? 'bg-amber-950 text-amber-400 border border-amber-800'
                          : d.decay_status === 'INSUFFICIENT'
                          ? 'bg-slate-900 text-slate-400 border border-slate-700'
                          : 'bg-rose-950 text-rose-300 border border-rose-800'
                      }`}
                    >
                      {d.decay_status}
                    </span>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-[11px] text-slate-400 pt-1">
                    <div>{t('models.lc.baseline')}<span className="text-slate-200">{formatBps(d.baseline_net_edge_bps)}</span></div>
                    <div>{t('models.lc.realized')}<span className={!isNum(d.current_realized_edge_bps) ? 'text-slate-400 font-bold' : d.current_realized_edge_bps >= 22 ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>{formatBps(d.current_realized_edge_bps)}</span></div>
                    <div>{t('models.lc.breaches')}<span className="text-amber-400 font-bold">{d.consecutive_sub_threshold_observations ?? NO_DATA}/{d.max_tolerated_sub_threshold ?? NO_DATA}</span></div>
                  </div>

                  {isNum(d.consecutive_sub_threshold_observations) && isNum(d.max_tolerated_sub_threshold) && d.consecutive_sub_threshold_observations >= d.max_tolerated_sub_threshold && (
                    <div className="text-[11px] text-rose-400 pt-1 flex items-start gap-1">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                      <span>{t('models.lc.killEngaged')}</span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Feature & Data Drift Monitor */}
          <div className="space-y-3 bg-slate-900/70 p-4 rounded-xl border border-slate-800">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <Activity className="w-4 h-4 text-cyan-400" />
                <span>{t('models.lc.driftTitle')}</span>
              </span>
              <span className="text-[11px] text-slate-400">{t('models.lc.psiAlert')}</span>
            </div>

            <div className="space-y-2.5">
              {!lifecycleDrift.length && <div className="py-4 text-center text-xs text-slate-400">{t('lifecycle.empty.drift')}</div>}
              {lifecycleDrift.map(dr => (
                <div key={dr.feature_name} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-200">{dr.feature_name} ({dr.symbol})</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[11px] font-bold ${
                        dr.drift_status === 'STABLE'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                          : dr.drift_status === 'MODERATE_DRIFT'
                          ? 'bg-amber-950 text-amber-400 border border-amber-800'
                          : 'bg-rose-950 text-rose-300 border border-rose-800'
                      }`}
                    >
                      {dr.drift_status}
                    </span>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-[11px] text-slate-400 pt-1">
                    <div>{t('models.lc.ks')}<span className="text-slate-200">{dr.ks_statistic}</span></div>
                    <div>{t('models.lc.psi')}<span className="text-cyan-400 font-bold">{dr.psi_index}</span></div>
                    <div>{t('models.lc.baselineMean')}<span className="text-slate-300">{dr.baseline_mean}</span></div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* 2-Column: Falsification Knowledge Base & Experiment Recommendations Queue */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 font-mono text-xs">
          {/* Falsification Knowledge Base */}
          <div className="space-y-3 bg-slate-900/70 p-4 rounded-xl border border-slate-800">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <Database className="w-4 h-4 text-rose-400" />
                <span>{t('models.lc.kbTitle')}</span>
              </span>
              <span className="text-[11px] text-slate-400">{t('models.lc.lessons', { n: lifecycleKnowledge.length })}</span>
            </div>

            <div className="space-y-2.5 max-h-64 overflow-y-auto">
              {!lifecycleKnowledge.length && <div className="py-4 text-center text-xs text-slate-400">{t('lifecycle.empty.kb')}</div>}
              {lifecycleKnowledge.map(k => (
                <div key={k.failure_id} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-slate-200">{k.factor_name}</span>
                    <span className="text-rose-400 font-bold text-[11px]">{k.failure_category}</span>
                  </div>
                  <p className="text-[11px] text-slate-400 font-sans">{k.rejection_root_cause}</p>
                  <p className="text-[11px] text-amber-300/90 font-sans italic pt-1">
                    {t('models.lc.rule', { rule: k.lessons_learned })}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {/* AI Experiment Recommendations & Human Approval Gate */}
          <div className="space-y-3 bg-slate-900/70 p-4 rounded-xl border border-slate-800">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <Sparkles className="w-4 h-4 text-cyan-400" />
                <span>{t('models.lc.propTitle')}</span>
              </span>
              <span className="text-[11px] text-slate-400">{t('models.lc.governed')}</span>
            </div>

            <div className="space-y-2.5 max-h-64 overflow-y-auto">
              {!lifecycleRecs.length && <div className="py-4 text-center text-xs text-slate-400">{t('lifecycle.empty.recs')}</div>}
              {lifecycleRecs.map(rec => (
                <div key={rec.recommendation_id} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 space-y-2">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-slate-200">{rec.recommendation_id}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[11px] font-bold ${
                        rec.approval_status === 'APPROVED'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                          : 'bg-amber-950 text-amber-400 border border-amber-800'
                      }`}
                    >
                      {rec.approval_status}
                    </span>
                  </div>

                  <p className="text-[11px] text-slate-300 font-sans">{rec.proposed_variation}</p>
                  <p className="text-[11px] text-emerald-400 font-mono">{t('models.lc.impact', { impact: rec.expected_improvement })}</p>

                  <div className="flex items-center justify-between pt-1">
                    <span className="text-[11px] text-slate-500">
                      {rec.approved_by ? t('models.lc.approvedBy', { by: rec.approved_by }) : t('models.lc.pending')}
                    </span>
                    {rec.approval_status !== 'APPROVED' && (
                      <button
                        onClick={() => handleApproveRecommendation(rec.recommendation_id)}
                        className="px-2.5 py-1 rounded bg-cyan-700 hover:bg-cyan-600 text-slate-950 font-bold text-[11px] flex items-center space-x-1"
                      >
                        <Check className="w-3 h-3" />
                        <span>{t('models.lc.approve')}</span>
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Compute infrastructure console */}
      <ComputeInfraView />
    </div>
  );
};
