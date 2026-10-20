/**
 * SigForge Strategy Lifecycle & Continuous Research Management Component (P3)
 * Implements Stage 3:
 * - Alpha decay monitoring & automated circuit breaker revocation
 * - Data & Feature drift tracking (KS-Statistic, PSI)
 * - Falsification anti-repetition memory
 * - AI experiment recommendation queue with mandatory Human-In-The-Loop approval boundary
 */

import React, { useState, useEffect } from 'react';
import {
  AlphaDecayTracker,
  DriftMonitorMetrics,
  FalsificationKnowledgeEntry,
  ExperimentRecommendation,
} from '../server/contracts/lifecycleP3';
import { formatBps, isNum, NO_DATA } from '../utils/math';
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Cpu,
  Layers,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  UserCheck,
  XCircle,
} from 'lucide-react';
import { apiFetch } from '../utils/api';

export const StrategyLifecycleView: React.FC = () => {
  const [decayTrackers, setDecayTrackers] = useState<AlphaDecayTracker[]>([]);
  const [driftMetrics, setDriftMetrics] = useState<DriftMonitorMetrics[]>([]);
  const [knowledgeBase, setKnowledgeBase] = useState<FalsificationKnowledgeEntry[]>([]);
  const [recommendations, setRecommendations] = useState<ExperimentRecommendation[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [feedbackMsg, setFeedbackMsg] = useState<{ type: 'success' | 'error' | 'info'; text: string } | null>(null);

  // Decay test form state
  const [selectedHypothesisForDecay, setSelectedHypothesisForDecay] = useState<string>('HR-C1');
  const [simulatedEdgeBps, setSimulatedEdgeBps] = useState<number>(10.5);
  const [recordingDecay, setRecordingDecay] = useState<boolean>(false);

  // Anti-repetition test form state
  const [testFactorName, setTestFactorName] = useState<string>('4h_Momentum_Breakout');
  const [testHoldingHours, setTestHoldingHours] = useState<number>(3);
  const [repetitionCheckResult, setRepetitionCheckResult] = useState<{
    checked: boolean;
    forbidden: boolean;
    reason?: string;
  } | null>(null);

  // Approving recommendation state
  const [approvingId, setApprovingId] = useState<string | null>(null);

  const fetchLifecycleData = async () => {
    setLoading(true);
    try {
      const [decayRes, driftRes, kbRes, recRes] = await Promise.all([
        apiFetch('/api/lifecycle/p3/decay'),
        apiFetch('/api/lifecycle/p3/drift'),
        apiFetch('/api/lifecycle/p3/knowledge-base'),
        apiFetch('/api/lifecycle/p3/recommendations'),
      ]);

      if (decayRes.ok) {
        const d = await decayRes.json();
        setDecayTrackers(d.decay_trackers || []);
      }
      if (driftRes.ok) {
        const dr = await driftRes.json();
        setDriftMetrics(dr.drift_metrics || []);
      }
      if (kbRes.ok) {
        const kb = await kbRes.json();
        setKnowledgeBase(kb.knowledge || []);
      }
      if (recRes.ok) {
        const r = await recRes.json();
        setRecommendations(r.recommendations || []);
      }
    } catch (err) {
      console.error('Failed to load P3 lifecycle data:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLifecycleData();
  }, []);

  const handleRecordObservation = async (e: React.FormEvent) => {
    e.preventDefault();
    setRecordingDecay(true);
    setFeedbackMsg(null);
    try {
      const res = await apiFetch('/api/lifecycle/p3/decay-record', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          hypothesis_id: selectedHypothesisForDecay,
          realized_net_edge_bps: Number(simulatedEdgeBps),
        }),
      });
      const data = await res.json();
      if (res.ok) {
        if (data.circuit_breaker_triggered) {
          setFeedbackMsg({
            type: 'error',
            text: `⚠️ CIRCUIT BREAKER ACTIVATED: Strategy ${selectedHypothesisForDecay} consecutively breached 22.0 bps gate! All live authorizations automatically REVOKED.`,
          });
        } else {
          setFeedbackMsg({
            type: 'info',
            text: `Observation recorded for ${selectedHypothesisForDecay}: Realized Net Edge = ${data.tracker.current_realized_edge_bps} bps (Status: ${data.tracker.decay_status}, Consecutive Sub-Threshold = ${data.tracker.consecutive_sub_threshold_observations}/${data.tracker.max_tolerated_sub_threshold})`,
          });
        }
        await fetchLifecycleData();
      } else {
        setFeedbackMsg({ type: 'error', text: data.error || 'Failed to record decay observation' });
      }
    } catch (err: unknown) {
      setFeedbackMsg({ type: 'error', text: err instanceof Error ? err.message : 'Network error' });
    } finally {
      setRecordingDecay(false);
    }
  };

  const handleTestAntiRepetition = (e: React.FormEvent) => {
    e.preventDefault();
    // Match against knowledgeBase
    let isForbidden = false;
    let forbidReason = '';

    for (const entry of knowledgeBase) {
      if (entry.factor_name.toLowerCase() === testFactorName.toLowerCase()) {
        if (entry.failure_category === 'COST_FLOOR_EROSION' && testHoldingHours <= 4) {
          isForbidden = true;
          forbidReason = `Rejected by Knowledge Entry [${entry.failure_id}]: ${entry.rejection_root_cause} (Forbidden parameters: holding_period <= 4h)`;
          break;
        }
      }
    }

    setRepetitionCheckResult({
      checked: true,
      forbidden: isForbidden,
      reason: isForbidden
        ? forbidReason
        : 'Permitted: Parameter space does not violate registered falsification boundaries.',
    });
  };

  const handleApproveRecommendation = async (recId: string) => {
    setApprovingId(recId);
    try {
      const res = await apiFetch('/api/lifecycle/p3/recommendations/approve', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          recommendation_id: recId,
          approver: 'HUMAN_GOVERNOR_OPERATOR',
        }),
      });
      const data = await res.json();
      if (res.ok) {
        setFeedbackMsg({
          type: 'success',
          text: `✅ Recommendation [${recId}] signed off by Human Governor. Formal research branch authorized.`,
        });
        await fetchLifecycleData();
      } else {
        setFeedbackMsg({ type: 'error', text: data.error || 'Approval failed' });
      }
    } catch (err: unknown) {
      setFeedbackMsg({ type: 'error', text: err instanceof Error ? err.message : 'Approval network error' });
    } finally {
      setApprovingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner: Stage 3 Overview */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 rounded-lg bg-indigo-950/80 border border-indigo-800 text-indigo-400">
              <Layers className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-base font-extrabold text-slate-100 uppercase tracking-wide">
                  Strategy Lifecycle Registry
                </h2>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-indigo-950 text-indigo-400 border border-indigo-800">
                  STRATEGY GOVERNANCE
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Alpha Decay Circuit-Breaker • KS & PSI Drift Detection • Falsification Memory • HITL Recommendation Boundary
              </p>
            </div>
          </div>

          <button
            onClick={fetchLifecycleData}
            disabled={loading}
            className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-300 border border-slate-700 transition-all"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
            <span>Refresh State</span>
          </button>
        </div>

        {/* 4 Key Pillars HUD */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-4 text-xs">
          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase font-mono">Monitored Strategies</div>
            <div className="text-lg font-black font-mono text-cyan-400 mt-0.5">
              {decayTrackers.length} Active
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {decayTrackers.filter(t => t.decay_status === 'HEALTHY').length} Healthy •{' '}
              {decayTrackers.filter(t => t.decay_status === 'KILLED' || t.decay_status === 'REVOCATION_TRIGGERED').length} Killed
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase font-mono">Drift Monitors</div>
            <div className="text-lg font-black font-mono text-amber-400 mt-0.5">
              {driftMetrics.length} Features
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {driftMetrics.filter(m => m.drift_status === 'SEVERE_DRIFT').length} Severe Drift Alerts
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase font-mono">Falsification Memory</div>
            <div className="text-lg font-black font-mono text-rose-400 mt-0.5">
              {knowledgeBase.length} Entries
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Anti-repetition parameter shields active
            </div>
          </div>

          <div className="p-3 bg-[#0a0f1d] border border-slate-800/80 rounded-lg">
            <div className="text-[10px] text-slate-400 uppercase font-mono">AI Recommendations</div>
            <div className="text-lg font-black font-mono text-indigo-400 mt-0.5">
              {recommendations.length} In Queue
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {recommendations.filter(r => r.approval_status === 'PENDING_HUMAN_APPROVAL').length} Pending Human Signoff
            </div>
          </div>
        </div>

        {feedbackMsg && (
          <div
            className={`mt-4 p-3 rounded-lg text-xs font-mono border flex items-center justify-between ${
              feedbackMsg.type === 'error'
                ? 'bg-rose-950/40 border-rose-800 text-rose-300'
                : feedbackMsg.type === 'success'
                ? 'bg-emerald-950/40 border-emerald-800 text-emerald-300'
                : 'bg-cyan-950/40 border-cyan-800 text-cyan-300'
            }`}
          >
            <span>{feedbackMsg.text}</span>
            <button
              onClick={() => setFeedbackMsg(null)}
              className="text-slate-400 hover:text-slate-200 ml-3"
            >
              ✕
            </button>
          </div>
        )}
      </div>

      {/* Grid: 2 Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Column 1: Alpha Decay Radar & Automated Circuit-Breaker Revocation */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col justify-between space-y-4">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <AlertOctagon className="w-4 h-4 text-rose-400" />
                <h3 className="font-extrabold text-sm text-slate-100">
                  Alpha Decay & Circuit-Breaker Revocation
                </h3>
              </div>
              <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-rose-950 text-rose-400 border border-rose-800">
                Gate: &ge; 22.0 bps
              </span>
            </div>

            <p className="text-xs text-slate-400 mt-2">
              Continuous monitoring of out-of-sample and production net margin. If net edge remains consecutively below the 22.0 bps hurdle for &ge; 3 evaluations, an automated kill-switch immediately revokes all active execution authorizations.
            </p>

            <div className="space-y-3 mt-4">
              {decayTrackers.map(t => {
                const isKilled = t.decay_status === 'KILLED' || t.decay_status === 'REVOCATION_TRIGGERED';
                const isDecaying = t.decay_status === 'DECAYING';

                return (
                  <div
                    key={t.hypothesis_id ?? t.tracker_id}
                    className={`p-3.5 rounded-lg border text-xs font-mono transition-all ${
                      isKilled
                        ? 'bg-rose-950/20 border-rose-800/80 text-rose-200'
                        : isDecaying
                        ? 'bg-amber-950/20 border-amber-800/80 text-amber-200'
                        : 'bg-slate-950/60 border-slate-800 text-slate-300'
                    }`}
                  >
                    <div className="flex items-center justify-between pb-2 border-b border-slate-800/60">
                      <div className="flex items-center space-x-2">
                        <span className="font-bold text-slate-100 text-sm">
                          {t.strategy_identity ?? t.tracker_id}
                        </span>
                        <span className="text-[11px] text-slate-400">({t.hypothesis_id ?? NO_DATA})</span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-900 border border-slate-700 text-cyan-400">
                          {t.symbol}
                        </span>
                      </div>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase border ${
                          isKilled
                            ? 'bg-rose-950 text-rose-400 border-rose-700 animate-pulse'
                            : isDecaying
                            ? 'bg-amber-950 text-amber-400 border-amber-700'
                            : t.decay_status === 'INSUFFICIENT'
                            ? 'bg-slate-900 text-slate-400 border-slate-700'
                            : 'bg-emerald-950 text-emerald-400 border-emerald-700'
                        }`}
                      >
                        {t.decay_status}
                      </span>
                    </div>

                    <div className="grid grid-cols-3 gap-2 pt-2.5 text-[11px]">
                      <div>
                        <div className="text-slate-400">Baseline Edge:</div>
                        <div className="font-bold text-slate-200">{formatBps(t.baseline_net_edge_bps)}</div>
                      </div>
                      <div>
                        <div className="text-slate-400">Realized Edge:</div>
                        <div
                          className={`font-bold ${
                            !isNum(t.current_realized_edge_bps) ? 'text-slate-400' : t.current_realized_edge_bps >= 22.0 ? 'text-emerald-400' : 'text-rose-400'
                          }`}
                        >
                          {formatBps(t.current_realized_edge_bps)}
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-400">Sub-Threshold Breaches:</div>
                        <div className="font-bold text-slate-200">
                          {t.consecutive_sub_threshold_observations ?? NO_DATA} / {t.max_tolerated_sub_threshold ?? NO_DATA}
                        </div>
                      </div>
                    </div>

                    {t.revocation_reference && (
                      <div className="mt-2 text-[10px] text-rose-300 bg-rose-950/60 px-2 py-1 rounded border border-rose-900 flex items-center space-x-1">
                        <ShieldAlert className="w-3 h-3 flex-shrink-0" />
                        <span className="truncate">Revocation Ref: {t.revocation_reference}</span>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Interactive Observation Simulator */}
          <form onSubmit={handleRecordObservation} className="p-3 bg-slate-900/80 border border-slate-800 rounded-lg text-xs space-y-3">
            <div className="font-bold text-slate-200 flex items-center justify-between">
              <span>Simulate Live Net Edge Observation (bps)</span>
              <span className="text-[10px] text-cyan-400 font-mono">Test Auto-Revocation</span>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[10px] text-slate-400 block mb-1">Target Strategy</label>
                <select
                  value={selectedHypothesisForDecay}
                  onChange={e => setSelectedHypothesisForDecay(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 font-mono text-xs"
                >
                  {decayTrackers.map(t => (
                    <option key={t.hypothesis_id ?? t.tracker_id} value={t.hypothesis_id ?? t.tracker_id ?? ''}>
                      {t.strategy_identity ?? t.tracker_id} ({t.hypothesis_id ?? NO_DATA})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-[10px] text-slate-400 block mb-1">Observed Edge (bps)</label>
                <input
                  type="number"
                  step="0.1"
                  value={simulatedEdgeBps}
                  onChange={e => setSimulatedEdgeBps(Number(e.target.value))}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 font-mono text-xs"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={recordingDecay}
              className="w-full py-1.5 rounded bg-rose-600/80 hover:bg-rose-500 text-white font-bold text-xs transition-all flex items-center justify-center space-x-1"
            >
              <span>{recordingDecay ? 'Evaluating Circuit Breaker...' : 'Record Observation & Evaluate Circuit-Breaker'}</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </form>
        </div>

        {/* Column 2: Data Drift & Feature Drift Monitoring (KS-Statistic & PSI) */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Activity className="w-4 h-4 text-amber-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                Feature Drift & Data Drift Monitoring
              </h3>
            </div>
            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-amber-950 text-amber-400 border border-amber-800">
              KS & PSI Invariant
            </span>
          </div>

          <p className="text-xs text-slate-400">
            Tracks distribution shifts between baseline training and current market dynamics using Kolmogorov-Smirnov distance and Population Stability Index (PSI). High drift triggers retuning holds.
          </p>

          <div className="space-y-3">
            {driftMetrics.map(m => {
              const isSevere = m.drift_status === 'SEVERE_DRIFT';
              const isModerate = m.drift_status === 'MODERATE_DRIFT';

              return (
                <div
                  key={`${m.symbol}-${m.feature_name}`}
                  className={`p-3.5 rounded-lg border text-xs font-mono ${
                    isSevere
                      ? 'bg-rose-950/20 border-rose-800/80'
                      : isModerate
                      ? 'bg-amber-950/20 border-amber-800/80'
                      : 'bg-slate-950/60 border-slate-800'
                  }`}
                >
                  <div className="flex items-center justify-between pb-2 border-b border-slate-800/60">
                    <div>
                      <span className="font-bold text-slate-100 text-sm">{m.feature_name}</span>
                      <span className="text-[10px] text-slate-400 ml-2">[{m.symbol}]</span>
                    </div>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase border ${
                        isSevere
                          ? 'bg-rose-950 text-rose-400 border-rose-700'
                          : isModerate
                          ? 'bg-amber-950 text-amber-400 border-amber-700'
                          : 'bg-emerald-950 text-emerald-400 border-emerald-700'
                      }`}
                    >
                      {m.drift_status}
                    </span>
                  </div>

                  <div className="grid grid-cols-4 gap-2 pt-2.5 text-[11px]">
                    <div>
                      <div className="text-slate-400">KS-Distance:</div>
                      <div className="font-bold text-slate-200">{m.ks_statistic}</div>
                    </div>
                    <div>
                      <div className="text-slate-400">PSI Index:</div>
                      <div className={`font-bold ${m.psi_index > 0.25 ? 'text-rose-400' : 'text-slate-200'}`}>
                        {m.psi_index}
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-400">Baseline Mean:</div>
                      <div className="font-bold text-slate-200">{m.baseline_mean}</div>
                    </div>
                    <div>
                      <div className="text-slate-400">Current Mean:</div>
                      <div className="font-bold text-slate-200">{m.current_mean}</div>
                    </div>
                  </div>

                  {isSevere && (
                    <div className="mt-2 text-[10px] text-rose-300 bg-rose-950/50 p-1.5 rounded border border-rose-900/60 flex items-center space-x-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-rose-400 flex-shrink-0" />
                      <span>Warning: Feature distribution has severely diverged from training baseline. Model outputs may suffer degraded generalization.</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Grid Row 2: Anti-Repetition Falsification Knowledge Base & AI Recommendation HITL Queue */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Anti-Repetition Falsification Knowledge Base */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <BookOpen className="w-4 h-4 text-cyan-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                Anti-Repetition Falsification Memory
              </h3>
            </div>
            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
              Knowledge Accumulation
            </span>
          </div>

          <p className="text-xs text-slate-400">
            Explicit memory of previously falsified factors and hypotheses. Prevents recurring research waste by enforcing forbidden parameter spaces across new experimental attempts.
          </p>

          <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
            {knowledgeBase.map(k => (
              <div
                key={k.failure_id}
                className="p-3 bg-slate-950/60 border border-slate-800 rounded-lg text-xs font-mono space-y-2"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <span className="font-bold text-slate-100">{k.factor_name}</span>
                    <span className="text-[10px] text-slate-400">({k.failure_id})</span>
                  </div>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-rose-950/80 text-rose-300 border border-rose-800">
                    {k.failure_category}
                  </span>
                </div>

                <div className="text-[11px] text-slate-300">
                  <span className="text-slate-400 font-semibold">Root Cause: </span>
                  {k.rejection_root_cause}
                </div>

                <div className="p-2 bg-slate-900 border border-slate-800 rounded text-[10px] text-amber-300/90">
                  <span className="font-bold text-slate-400">Forbidden Parameters: </span>
                  {JSON.stringify(k.forbidden_parameter_space)}
                </div>

                <div className="text-[11px] text-cyan-300/80 italic">
                  💡 Lesson: {k.lessons_learned}
                </div>
              </div>
            ))}
          </div>

          {/* Interactive Anti-Repetition Check */}
          <form onSubmit={handleTestAntiRepetition} className="p-3 bg-slate-900/80 border border-slate-800 rounded-lg text-xs space-y-3">
            <div className="font-bold text-slate-200">Test Candidate Factor Against Falsification Memory</div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[10px] text-slate-400 block mb-1">Factor Name</label>
                <input
                  type="text"
                  value={testFactorName}
                  onChange={e => setTestFactorName(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 font-mono text-xs"
                />
              </div>
              <div>
                <label className="text-[10px] text-slate-400 block mb-1">Holding Period (hours)</label>
                <input
                  type="number"
                  value={testHoldingHours}
                  onChange={e => setTestHoldingHours(Number(e.target.value))}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 font-mono text-xs"
                />
              </div>
            </div>

            <button
              type="submit"
              className="w-full py-1.5 rounded bg-cyan-600/80 hover:bg-cyan-500 text-slate-950 font-bold text-xs transition-all flex items-center justify-center space-x-1"
            >
              <span>Test Anti-Repetition Shield</span>
            </button>

            {repetitionCheckResult && (
              <div
                className={`p-2 rounded text-[11px] font-mono border ${
                  repetitionCheckResult.forbidden
                    ? 'bg-rose-950/40 border-rose-800 text-rose-300'
                    : 'bg-emerald-950/40 border-emerald-800 text-emerald-300'
                }`}
              >
                {repetitionCheckResult.forbidden ? (
                  <div className="flex items-start space-x-1.5">
                    <XCircle className="w-4 h-4 text-rose-400 flex-shrink-0 mt-0.5" />
                    <span>{repetitionCheckResult.reason}</span>
                  </div>
                ) : (
                  <div className="flex items-start space-x-1.5">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 flex-shrink-0 mt-0.5" />
                    <span>{repetitionCheckResult.reason}</span>
                  </div>
                )}
              </div>
            )}
          </form>
        </div>

        {/* AI Experiment Recommendations & Strict Human-in-the-Loop Governance Boundary */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Sparkles className="w-4 h-4 text-indigo-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                AI Recommendations & HITL Boundary
              </h3>
            </div>
            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-indigo-950 text-indigo-400 border border-indigo-800">
              Safety Gate
            </span>
          </div>

          <p className="text-xs text-slate-400">
            Autonomous experiment suggestions generated by AI models. AI models can propose variations, but cannot execute or promote strategies without explicit, recorded human governance sign-off.
          </p>

          <div className="space-y-3">
            {recommendations.map(rec => {
              const isApproved = rec.approval_status === 'APPROVED';

              return (
                <div
                  key={rec.recommendation_id}
                  className={`p-3.5 rounded-lg border text-xs font-mono space-y-2.5 ${
                    isApproved
                      ? 'bg-emerald-950/20 border-emerald-800/80'
                      : 'bg-slate-950/60 border-slate-800'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center space-x-2">
                      <span className="font-bold text-slate-100 text-sm">
                        {rec.recommendation_id}
                      </span>
                      <span className="text-[10px] text-slate-400">
                        (Parent: {rec.parent_hypothesis_id})
                      </span>
                    </div>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase border ${
                        isApproved
                          ? 'bg-emerald-950 text-emerald-400 border-emerald-700'
                          : 'bg-amber-950 text-amber-400 border-amber-700'
                      }`}
                    >
                      {rec.approval_status}
                    </span>
                  </div>

                  <div className="text-slate-200">
                    <span className="text-slate-400 font-semibold">Proposed Variation: </span>
                    {rec.proposed_variation}
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-[11px]">
                    <div>
                      <span className="text-slate-400">Target Regime: </span>
                      <span className="text-cyan-400 font-bold uppercase">{rec.target_regime}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">Expected Gain: </span>
                      <span className="text-emerald-400 font-bold">{rec.expected_improvement}</span>
                    </div>
                  </div>

                  <div className="p-2 bg-slate-900 border border-slate-800 rounded text-[11px] text-slate-400">
                    <span className="text-slate-300 font-semibold">Rationale: </span>
                    {rec.rationale}
                  </div>

                  {isApproved ? (
                    <div className="flex items-center justify-between pt-1 text-[10px] text-emerald-400">
                      <div className="flex items-center space-x-1">
                        <UserCheck className="w-3.5 h-3.5" />
                        <span>Approved by: {rec.approved_by}</span>
                      </div>
                      <span className="text-slate-400">{rec.approved_at_utc}</span>
                    </div>
                  ) : (
                    <button
                      onClick={() => handleApproveRecommendation(rec.recommendation_id)}
                      disabled={approvingId === rec.recommendation_id}
                      className="w-full py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs transition-all flex items-center justify-center space-x-1.5 shadow-md shadow-indigo-600/20"
                    >
                      <UserCheck className="w-3.5 h-3.5" />
                      <span>
                        {approvingId === rec.recommendation_id
                          ? 'Recording Human Signoff...'
                          : 'Human Operator: Signoff & Approve Experiment'}
                      </span>
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
