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
} from 'lucide-react';
import { AIResearchRequest, AIResearchResponse } from '../types';
import { ComputeInfraP4View } from './ComputeInfraP4View';
import { apiFetch } from '../utils/api';
import { formatBps, isNum, NO_DATA } from '../utils/math';

export const AIModelRegistryView: React.FC = () => {
  const {
    models,
    experiments,
    observabilityMetrics,
    compareModels,
    askAIAssistant,
    selectedSymbol,
  } = useSigForge();

  // Model comparison state
  const [benchmarkId, setBenchmarkId] = useState<string>('MOD-BASIS-SSM-1H-V1');
  const [challengerId, setChallengerId] = useState<string>('MOD-CHRONOS2-1H-V2');
  const [comparisonResult, setComparisonResult] = useState<any>(null);
  const [comparing, setComparing] = useState(false);

  // AI Assistant state
  const [queryType, setQueryType] = useState<AIResearchRequest['query_type']>('COST_EDGE_OPTIMIZATION');
  const [selectedHypothesis, setSelectedHypothesis] = useState<string>('HR-C1');
  const [customPrompt, setCustomPrompt] = useState<string>('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiResponse, setAiResponse] = useState<AIResearchResponse | null>(null);

  // P0 Baseline state
  const [baselineReport, setBaselineReport] = useState<any>(null);
  const [verifyingBaseline, setVerifyingBaseline] = useState(false);

  const handleVerifyBaseline = async () => {
    setVerifyingBaseline(true);
    try {
      const res = await apiFetch('/api/baseline/verify');
      if (res.ok) {
        const data = await res.json();
        setBaselineReport(data.verification);
      }
    } finally {
      setVerifyingBaseline(false);
    }
  };

  // P3 Continuous Research & Lifecycle states
  const [p3Decay, setP3Decay] = useState<any[]>([]);
  const [p3Drift, setP3Drift] = useState<any[]>([]);
  const [p3Knowledge, setP3Knowledge] = useState<any[]>([]);
  const [p3Recs, setP3Recs] = useState<any[]>([]);

  const fetchP3Data = async () => {
    try {
      const [dRes, drRes, kRes, rRes] = await Promise.all([
        apiFetch('/api/lifecycle/p3/decay'),
        apiFetch('/api/lifecycle/p3/drift'),
        apiFetch('/api/lifecycle/p3/knowledge-base'),
        apiFetch('/api/lifecycle/p3/recommendations'),
      ]);
      if (dRes.ok) setP3Decay((await dRes.json()).decay_trackers || []);
      if (drRes.ok) setP3Drift((await drRes.json()).drift_metrics || []);
      if (kRes.ok) setP3Knowledge((await kRes.json()).knowledge || []);
      if (rRes.ok) setP3Recs((await rRes.json()).recommendations || []);
    } catch {
      // ignore
    }
  };

  // P4 Foundation Model Benchmarks (Kronos vs Chronos-Bolt)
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
    fetchP3Data();
    fetchBenchmarks();
  }, []);

  const handleApproveRecommendation = async (recId: string) => {
    try {
      const res = await apiFetch('/api/lifecycle/p3/recommendations/approve', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ recommendation_id: recId, approver: 'HUMAN_GOVERNOR' }),
      });
      if (res.ok) {
        await fetchP3Data();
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

  const handleAskAI = async () => {
    setAiLoading(true);
    try {
      const res = await askAIAssistant({
        query_type: queryType,
        hypothesis_id: selectedHypothesis,
        target_symbol: selectedSymbol,
        additional_prompt: customPrompt || undefined,
      });
      setAiResponse(res);
    } finally {
      setAiLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Platform Title & Invariant Banner */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <Brain className="w-5 h-5 text-cyan-400" />
            <h2 className="text-lg font-bold text-slate-100">AI Model Registry & Unified Observability</h2>
            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
              Goal 3 Architecture
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Authoritative registry of multi-horizon quantitative forecasters, reproducible experiment lineage, and L3 AI research capabilities.
          </p>
        </div>

        {/* Strict Invariant Callout */}
        <div className="flex items-center space-x-2 px-3 py-1.5 rounded-lg bg-amber-950/40 border border-amber-800/60 text-amber-300 text-xs font-mono">
          <Lock className="w-4 h-4 text-amber-400 flex-shrink-0" />
          <span>INVARIANT: Model outputs are ASSISTIVE_ONLY. Trade authority requires explicit D7 governance.</span>
        </div>
      </div>

      {/* Observability & Telemetry HUD */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 font-mono">
        <div className="bg-[#0e1626] border border-slate-800/80 rounded-lg p-3">
          <div className="text-[10px] text-slate-400 uppercase">Uptime</div>
          <div className="text-base font-bold text-slate-200 mt-1 flex items-center space-x-1">
            <Clock className="w-3.5 h-3.5 text-cyan-400" />
            <span>{observabilityMetrics?.server_uptime_seconds ?? 0}s</span>
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/80 rounded-lg p-3">
          <div className="text-[10px] text-slate-400 uppercase">API Invocations</div>
          <div className="text-base font-bold text-cyan-400 mt-1 flex items-center space-x-1">
            <Activity className="w-3.5 h-3.5" />
            <span>{observabilityMetrics?.total_api_requests ?? 0}</span>
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/80 rounded-lg p-3">
          <div className="text-[10px] text-slate-400 uppercase">Active Authorizations</div>
          <div className="text-base font-bold text-emerald-400 mt-1">
            {observabilityMetrics?.active_authorizations ?? 0}
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/80 rounded-lg p-3">
          <div className="text-[10px] text-slate-400 uppercase">Consumed Attempts</div>
          <div className="text-base font-bold text-amber-400 mt-1">
            {observabilityMetrics?.consumed_attempts ?? 0}
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/80 rounded-lg p-3">
          <div className="text-[10px] text-slate-400 uppercase">State Reconciled</div>
          <div className="text-base font-bold text-emerald-400 mt-1 flex items-center space-x-1">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            <span>{observabilityMetrics?.reconciliation_balanced ? 'BALANCED' : 'DESYNC'}</span>
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/80 rounded-lg p-3">
          <div className="text-[10px] text-slate-400 uppercase">Production Gate</div>
          <div className="text-base font-bold text-rose-300 mt-1">
            {observabilityMetrics?.production_min_edge_bps ?? 22.0} bps
          </div>
        </div>
      </div>

      {/* P0 Baseline Seal & Integrity Verification Panel */}
      <div className="bg-[#0d1527] border border-slate-800 rounded-xl p-4 shadow-lg flex flex-col md:flex-row items-start md:items-center justify-between gap-4 font-mono text-xs">
        <div className="space-y-1">
          <div className="flex items-center space-x-2">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <span className="font-bold text-slate-200">P0 Baseline Seal: Frozen Architecture & Evidence Ledger</span>
            <span className="px-1.5 py-0.2 rounded bg-emerald-950 text-emerald-400 border border-emerald-800 text-[10px]">
              VERIFIED
            </span>
          </div>
          <p className="text-[11px] text-slate-400 font-sans">
            Sealed via SHA-256 hashes of core governance contracts, package.json, bun.lock, and non-negotiable ADR-0514 22.0 bps gate.
          </p>
          {baselineReport && (
            <div className="pt-1.5 text-[11px] text-emerald-400">
              ✓ {baselineReport.evidence_summary} ({baselineReport.verified_at_utc.split('T')[1].split('.')[0]} UTC)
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
          <span>{verifyingBaseline ? 'Verifying Hashes...' : 'Verify Baseline Integrity'}</span>
        </button>
      </div>

      {/* Phase 4: Foundation Time Series Benchmark Suite (AAAI 2026 Kronos vs Chronos-Bolt) */}
      <div className="bg-[#0f172a] border border-cyan-900/60 rounded-xl p-5 shadow-xl space-y-4">
        <div className="flex flex-wrap items-center justify-between pb-3 border-b border-slate-800 gap-3">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-5 h-5 text-cyan-400" />
            <div>
              <div className="flex items-center space-x-2">
                <h3 className="font-extrabold text-sm text-slate-100">
                  Foundation Model Benchmark Suite (Kronos vs Chronos-Bolt)
                </h3>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-800">
                  Alpha Validated
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Purged Walk-Forward (100d Train → 30d Val → 50d OOS) over 180-day Binance K-lines accounting for mandatory 18.1 bps friction floor.
              </p>
            </div>
          </div>

          <button
            onClick={handleRunBenchmark}
            disabled={runningBenchmark}
            className="px-3.5 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs flex items-center gap-1.5 transition-all shadow-md shadow-cyan-600/30"
          >
            <RotateCcw className={`w-3.5 h-3.5 ${runningBenchmark ? 'animate-spin' : ''}`} />
            <span>{runningBenchmark ? 'Re-Evaluating...' : 'Re-Run Benchmark Suite'}</span>
          </button>
        </div>

        {/* Benchmark Matrix Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 text-[11px] uppercase">
                <th className="pb-2">Model Name</th>
                <th className="pb-2">Horizon</th>
                <th className="pb-2">RankIC</th>
                <th className="pb-2">IC_IR</th>
                <th className="pb-2">Dir Acc</th>
                <th className="pb-2">Gross Edge</th>
                <th className="pb-2">Friction</th>
                <th className="pb-2">Net Edge (OOS)</th>
                <th className="pb-2">Validation Gate (22.0 bps)</th>
                <th className="pb-2">ONNX SHA-256</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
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
                        className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                          passed
                            ? 'bg-emerald-950/80 text-emerald-300 border-emerald-800'
                            : 'bg-rose-950/80 text-rose-300 border-rose-800'
                        }`}
                      >
                        {b.adr0514_verdict}
                      </span>
                    </td>
                    <td className="py-2.5 text-[10px] text-slate-400">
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
            * Baseline Friction Floor: <strong>18.1 bps</strong> (10 bps taker fee + 5.1 bps slippage + 3.0 bps funding delta).
          </div>
          <div>
            Production Gate: <strong>&ge; 22.0 bps Net Edge</strong> | Research Paper: <code>docs/research/timeseries_benchmark_report.md</code>
          </div>
        </div>
      </div>

      {/* Model Catalog Grid */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-extrabold uppercase tracking-wider text-slate-300 flex items-center space-x-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            <span>Registered Predictive Models ({models.length})</span>
          </h3>
          <span className="text-xs text-slate-400 font-mono">Lineage Verified</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {models.map(m => (
            <div
              key={m.model_id}
              className="bg-[#0f172a] border border-slate-800 rounded-xl p-4 flex flex-col justify-between hover:border-slate-700 transition-all shadow-md"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-bold text-slate-100 line-clamp-1">{m.name}</span>
                  <span
                    className={`text-[9px] font-mono px-1.5 py-0.5 rounded font-bold uppercase ${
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
                    <span>Architecture:</span>
                    <span className="text-slate-200 text-[11px]">{m.architecture.split('_')[0]}</span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>Horizon / Symbol:</span>
                    <span className="text-slate-200">{m.prediction_horizon} • {m.target_symbol}</span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>IC / IC_IR:</span>
                    <span className="text-cyan-400 font-bold">
                      {m.metrics.information_coefficient_ic.toFixed(3)} / {m.metrics.ic_information_ratio.toFixed(2)}
                    </span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>Directional Acc:</span>
                    <span className="text-emerald-400 font-bold">
                      {m.metrics.directional_accuracy_pct}%
                    </span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>Net Edge (bps):</span>
                    <span
                      className={`font-bold ${
                        m.metrics.simulated_net_edge_bps >= 22.0 ? 'text-emerald-400' : 'text-amber-400'
                      }`}
                    >
                      {m.metrics.simulated_net_edge_bps.toFixed(1)} / 22.0
                    </span>
                  </div>
                  <div className="flex justify-between text-slate-400">
                    <span>Inference Latency:</span>
                    <span className="text-slate-300">{m.metrics.inference_latency_ms} ms</span>
                  </div>
                </div>
              </div>

              <div className="mt-3 pt-2 text-[10px] text-slate-500 font-mono truncate">
                Features: {m.features_used.join(', ')}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Two Column Layout: Model Comparison & Experiment Tracker */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: Benchmark vs. Challenger Model Comparison */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <BarChart2 className="w-4 h-4 text-cyan-400" />
              <h3 className="font-bold text-sm text-slate-100">Model Comparison Matrix</h3>
            </div>
            <span className="text-[10px] font-mono text-slate-400">Statistical Delta Test</span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-mono text-slate-400 block mb-1">Benchmark Model</label>
              <select
                value={benchmarkId}
                onChange={e => setBenchmarkId(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-xs font-mono text-slate-200"
              >
                {models.map(m => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.name.substring(0, 28)}...
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-[11px] font-mono text-slate-400 block mb-1">Challenger Model</label>
              <select
                value={challengerId}
                onChange={e => setChallengerId(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-xs font-mono text-slate-200"
              >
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
            disabled={comparing || benchmarkId === challengerId}
            className="w-full py-2 bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 disabled:text-slate-500 text-slate-950 font-bold rounded-lg text-xs font-mono transition-all flex items-center justify-center space-x-1.5"
          >
            {comparing ? <RotateCcw className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5" />}
            <span>{comparing ? 'Evaluating...' : 'Run Quantitative Head-to-Head'}</span>
          </button>

          {comparisonResult && (
            <div className="space-y-3 pt-2">
              <div className="flex items-center justify-between text-xs font-mono p-2.5 rounded-lg bg-slate-900 border border-slate-800">
                <span className="text-slate-400">Evaluation Outcome:</span>
                <span
                  className={`font-bold px-2 py-0.5 rounded ${
                    comparisonResult.overall_winner === 'CHALLENGER'
                      ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                      : comparisonResult.overall_winner === 'BENCHMARK'
                      ? 'bg-blue-950 text-blue-400 border border-blue-800'
                      : 'bg-slate-800 text-slate-300'
                  }`}
                >
                  WINNER: {comparisonResult.overall_winner}
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead className="text-[10px] uppercase text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2">Metric</th>
                      <th className="py-2 text-right">Benchmark</th>
                      <th className="py-2 text-right">Challenger</th>
                      <th className="py-2 text-right">Delta</th>
                      <th className="py-2 text-right">Advantage</th>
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
                            className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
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
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <GitBranch className="w-4 h-4 text-cyan-400" />
              <h3 className="font-bold text-sm text-slate-100">Reproducible Experiment Runs</h3>
            </div>
            <span className="text-[10px] font-mono text-slate-400">DatasetManifest Bound</span>
          </div>

          <div className="space-y-3">
            {experiments.map(exp => (
              <div
                key={exp.experiment_id}
                className="bg-slate-900/80 border border-slate-800 rounded-lg p-3.5 space-y-2 font-mono text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-200">{exp.experiment_id}</span>
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                      exp.meets_oos_criteria
                        ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                        : 'bg-rose-950 text-rose-300 border border-rose-800'
                    }`}
                  >
                    OOS GATE: {exp.meets_oos_criteria ? 'PASS' : 'FAIL'}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-400">
                  <div>
                    <span className="text-slate-500">Model:</span> {exp.model_id}
                  </div>
                  <div>
                    <span className="text-slate-500">Hypothesis:</span> {exp.hypothesis_ref}
                  </div>
                  <div className="col-span-2 truncate">
                    <span className="text-slate-500">Dataset:</span> {exp.dataset_manifest_ref}
                  </div>
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-slate-800 text-[11px]">
                  <span className="text-slate-400">
                    OOS Window: {exp.oos_window.start_utc.split('T')[0]} → {exp.oos_window.end_utc.split('T')[0]}
                  </span>
                  <span className="text-amber-400 font-bold">
                    Net Edge: {exp.metrics.simulated_net_edge_bps} bps (Floor 18.1 bps)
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

      {/* Interactive AI Research Assistant Studio (Powered by Gemini API) */}
      <div className="bg-[#0f172a] border border-cyan-900/60 rounded-xl p-5 shadow-2xl space-y-4">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between pb-3 border-b border-slate-800 gap-2">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-5 h-5 text-cyan-400 animate-pulse" />
            <div>
              <h3 className="font-bold text-sm text-slate-100">AI Quantitative Research Assistant</h3>
              <p className="text-xs text-slate-400">
                Powered by Gemini API with empirical friction calibration and validation gate alignment.
              </p>
            </div>
          </div>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-800">
            gemini-3.8-flash
          </span>
        </div>

        {/* Input Controls */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 font-mono text-xs">
          <div>
            <label className="text-[11px] text-slate-400 block mb-1">Diagnostic Objective</label>
            <select
              value={queryType}
              onChange={e => setQueryType(e.target.value as any)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-200"
            >
              <option value="COST_EDGE_OPTIMIZATION">Cost & Friction Gate Optimization (18.1 bps Floor)</option>
              <option value="FALSIFICATION_POSTMORTEM">Falsification Post-Mortem</option>
              <option value="REGIME_DIAGNOSTIC">Market Regime & Microstructure Suitability</option>
              <option value="FACTOR_SYNTHESIS">Orthogonal Factor Synthesis</option>
            </select>
          </div>

          <div>
            <label className="text-[11px] text-slate-400 block mb-1">Target Hypothesis</label>
            <select
              value={selectedHypothesis}
              onChange={e => setSelectedHypothesis(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-200"
            >
              <option value="HR-C1">HR-C1 (Funding Carry Rate-Inversion)</option>
              <option value="HR-C2">HR-C2 (Dual-Momentum Microstructure)</option>
              <option value="HR-C3">HR-C3 (Cross-Venue Basis Mean Reversion)</option>
            </select>
          </div>

          <div>
            <label className="text-[11px] text-slate-400 block mb-1">Universe Symbol</label>
            <div className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-300 font-bold">
              {selectedSymbol}
            </div>
          </div>
        </div>

        <div>
          <label className="text-[11px] font-mono text-slate-400 block mb-1">Additional Quantitative Query / Prompt</label>
          <input
            type="text"
            placeholder="e.g., How can we eliminate high taker fee drag on this factor without increasing adverse selection?"
            value={customPrompt}
            onChange={e => setCustomPrompt(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2.5 text-xs text-slate-200 font-mono placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
          />
        </div>

        <button
          onClick={handleAskAI}
          disabled={aiLoading}
          className="w-full py-2.5 bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-slate-950 font-bold rounded-lg text-xs font-mono transition-all flex items-center justify-center space-x-2 shadow-lg shadow-cyan-900/30"
        >
          {aiLoading ? <RotateCcw className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
          <span>{aiLoading ? 'Synthesizing Quantitative Diagnostics...' : 'Generate AI Quantitative Insights'}</span>
        </button>

        {/* AI Output Display */}
        {aiResponse && (
          <div className="mt-4 p-4 rounded-xl bg-slate-900/90 border border-slate-800 space-y-3 font-mono">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800 text-xs">
              <span className="text-cyan-400 font-bold">{aiResponse.analysis_id}</span>
              <div className="flex items-center space-x-2">
                <span className="px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800 text-[10px]">
                  {aiResponse.safety_classification}
                </span>
                <span className="px-2 py-0.5 rounded bg-rose-950 text-rose-400 border border-rose-800 text-[10px]">
                  EXECUTION_AUTHORITY: UNGRANTED
                </span>
              </div>
            </div>

            <div className="text-xs text-slate-300 leading-relaxed whitespace-pre-line font-sans bg-slate-950/70 p-3.5 rounded-lg border border-slate-800/80">
              {aiResponse.insights}
            </div>

            {aiResponse.recommendations.length > 0 && (
              <div className="space-y-1.5 pt-2">
                <span className="text-[11px] uppercase tracking-wider text-cyan-400 font-bold block">
                  Prescribed Factor Engineering Actions:
                </span>
                <ul className="space-y-1 text-xs text-slate-300">
                  {aiResponse.recommendations.map((rec, i) => (
                    <li key={i} className="flex items-start space-x-2">
                      <span className="text-cyan-400 font-bold">[{i + 1}]</span>
                      <span>{rec}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>

      {/* P3 Continuous Research & Strategy Lifecycle Dashboard */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <div className="flex items-center space-x-2">
              <Activity className="w-5 h-5 text-cyan-400" />
              <h3 className="font-extrabold text-base text-slate-100">
                Strategy Lifecycle Registry
              </h3>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-purple-950 text-purple-300 border border-purple-800">
                CIRCUIT BREAKER ACTIVE
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Monitors Alpha decay, data/feature drift (PSI/KS), records falsification root causes to avoid repeat failures, and queues new experiment recommendations.
            </p>
          </div>
          <div className="flex items-center space-x-2 text-xs font-mono text-slate-400">
            <Lock className="w-3.5 h-3.5 text-amber-400" />
            <span>Human Governance Boundary Enforced</span>
          </div>
        </div>

        {/* 2-Column: Alpha Decay & Data Drift */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 font-mono text-xs">
          {/* Alpha Decay Monitor */}
          <div className="space-y-3 bg-slate-900/70 p-4 rounded-xl border border-slate-800">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <span className="font-bold text-slate-200 flex items-center space-x-1.5">
                <AlertOctagon className="w-4 h-4 text-amber-400" />
                <span>Alpha Decay &amp; Auto-Revocation Monitor</span>
              </span>
              <span className="text-[10px] text-slate-400">Threshold: 22.0 bps</span>
            </div>

            <div className="space-y-2.5">
              {p3Decay.map(d => (
                <div key={d.hypothesis_id ?? d.tracker_id} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-200">{d.strategy_identity ?? d.tracker_id} ({d.symbol})</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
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
                    <div>Baseline: <span className="text-slate-200">{formatBps(d.baseline_net_edge_bps)}</span></div>
                    <div>Realized: <span className={!isNum(d.current_realized_edge_bps) ? 'text-slate-400 font-bold' : d.current_realized_edge_bps >= 22 ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>{formatBps(d.current_realized_edge_bps)}</span></div>
                    <div>Sub-22 breaches: <span className="text-amber-400 font-bold">{d.consecutive_sub_threshold_observations ?? NO_DATA}/{d.max_tolerated_sub_threshold ?? NO_DATA}</span></div>
                  </div>

                  {isNum(d.consecutive_sub_threshold_observations) && isNum(d.max_tolerated_sub_threshold) && d.consecutive_sub_threshold_observations >= d.max_tolerated_sub_threshold && (
                    <div className="text-[10px] text-rose-400 pt-1">
                      ⚠ Kill-switch engaged: Active D7 production execution authorizations revoked automatically.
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
                <span>Feature Drift (KS &amp; Population Stability Index)</span>
              </span>
              <span className="text-[10px] text-slate-400">PSI &gt; 0.25 Alert</span>
            </div>

            <div className="space-y-2.5">
              {p3Drift.map(dr => (
                <div key={dr.feature_name} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-200">{dr.feature_name} ({dr.symbol})</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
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
                    <div>KS Distance: <span className="text-slate-200">{dr.ks_statistic}</span></div>
                    <div>PSI Index: <span className="text-cyan-400 font-bold">{dr.psi_index}</span></div>
                    <div>Baseline Mean: <span className="text-slate-300">{dr.baseline_mean}</span></div>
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
                <span>Falsification Knowledge Base (Anti-Repetition)</span>
              </span>
              <span className="text-[10px] text-slate-400">{p3Knowledge.length} Lessons</span>
            </div>

            <div className="space-y-2.5 max-h-64 overflow-y-auto">
              {p3Knowledge.map(k => (
                <div key={k.failure_id} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-slate-200">{k.factor_name}</span>
                    <span className="text-rose-400 font-bold text-[10px]">{k.failure_category}</span>
                  </div>
                  <p className="text-[11px] text-slate-400 font-sans">{k.rejection_root_cause}</p>
                  <p className="text-[10px] text-amber-300/90 font-sans italic pt-1">
                    Rule: {k.lessons_learned}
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
                <span>Experiment Proposals (Human Gate Required)</span>
              </span>
              <span className="text-[10px] text-slate-400">Governance Controlled</span>
            </div>

            <div className="space-y-2.5 max-h-64 overflow-y-auto">
              {p3Recs.map(rec => (
                <div key={rec.recommendation_id} className="p-3 rounded-lg bg-slate-950/80 border border-slate-800 space-y-2">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-slate-200">{rec.recommendation_id}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                        rec.approval_status === 'APPROVED'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                          : 'bg-amber-950 text-amber-400 border border-amber-800'
                      }`}
                    >
                      {rec.approval_status}
                    </span>
                  </div>

                  <p className="text-[11px] text-slate-300 font-sans">{rec.proposed_variation}</p>
                  <p className="text-[10px] text-emerald-400 font-mono">Impact: {rec.expected_improvement}</p>

                  <div className="flex items-center justify-between pt-1">
                    <span className="text-[10px] text-slate-500">
                      {rec.approved_by ? `Approved by ${rec.approved_by}` : 'Pending Human Approval'}
                    </span>
                    {rec.approval_status !== 'APPROVED' && (
                      <button
                        onClick={() => handleApproveRecommendation(rec.recommendation_id)}
                        className="px-2.5 py-1 rounded bg-cyan-700 hover:bg-cyan-600 text-slate-950 font-bold text-[10px] flex items-center space-x-1"
                      >
                        <Check className="w-3 h-3" />
                        <span>Approve (Human Signoff)</span>
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Stage 4 (P4): AI & Compute Infrastructure Console */}
      <ComputeInfraP4View />
    </div>
  );
};
