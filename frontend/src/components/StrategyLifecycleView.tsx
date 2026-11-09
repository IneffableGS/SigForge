/**
 * SigForge Strategy Lifecycle & Continuous Research Management Component
 * Covers:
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
} from '../server/contracts/strategyLifecycle';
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
  X,
  Lightbulb,
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';
import { SimBadge } from './ui/SimBadge';

export const StrategyLifecycleView: React.FC = () => {
  const { t } = useI18n();
  const [decayTrackers, setDecayTrackers] = useState<AlphaDecayTracker[]>([]);
  const [driftMetrics, setDriftMetrics] = useState<DriftMonitorMetrics[]>([]);
  const [knowledgeBase, setKnowledgeBase] = useState<FalsificationKnowledgeEntry[]>([]);
  const [recommendations, setRecommendations] = useState<ExperimentRecommendation[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [feedbackMsg, setFeedbackMsg] = useState<{ type: 'success' | 'error' | 'info'; text: string } | null>(null);

  // Decay test form state
  const [selectedHypothesisForDecay, setSelectedHypothesisForDecay] = useState<string>('');  // chosen by the owner, never a preset id
  const [simulatedEdgeBps, setSimulatedEdgeBps] = useState<string>('');  // empty until typed: the POST is a real record
  const [recordingDecay, setRecordingDecay] = useState<boolean>(false);

  // Anti-repetition test form state
  const [testFactorName, setTestFactorName] = useState<string>('');
  const [testHoldingHours, setTestHoldingHours] = useState<string>('');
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
        apiFetch('/api/lifecycle/decay'),
        apiFetch('/api/lifecycle/drift'),
        apiFetch('/api/lifecycle/knowledge-base'),
        apiFetch('/api/lifecycle/recommendations'),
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
      console.error('Failed to load lifecycle data:', err);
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
      const res = await apiFetch('/api/lifecycle/decay-record', {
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
            text: t('lifecycle.fb.breaker', { id: selectedHypothesisForDecay }),
          });
        } else {
          setFeedbackMsg({
            type: 'info',
            text: t('lifecycle.fb.recorded', {
              id: selectedHypothesisForDecay,
              edge: data.tracker.current_realized_edge_bps,
              status: data.tracker.decay_status,
              n: data.tracker.consecutive_sub_threshold_observations,
              max: data.tracker.max_tolerated_sub_threshold,
            }),
          });
        }
        await fetchLifecycleData();
      } else {
        setFeedbackMsg({ type: 'error', text: data.error || t('lifecycle.fb.recordFailed') });
      }
    } catch (err: unknown) {
      setFeedbackMsg({ type: 'error', text: err instanceof Error ? err.message : t('lifecycle.fb.network') });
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
        if (entry.failure_category === 'COST_FLOOR_EROSION' && Number(testHoldingHours) <= 4) {
          isForbidden = true;
          forbidReason = t('lifecycle.fb.rejectedBy', { id: entry.failure_id, cause: entry.rejection_root_cause });
          break;
        }
      }
    }

    setRepetitionCheckResult({
      checked: true,
      forbidden: isForbidden,
      reason: isForbidden
        ? forbidReason
        : t('lifecycle.fb.permitted'),
    });
  };

  const handleApproveRecommendation = async (recId: string) => {
    setApprovingId(recId);
    try {
      const res = await apiFetch('/api/lifecycle/recommendations/approve', {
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
          text: t('lifecycle.fb.approved', { id: recId }),
        });
        await fetchLifecycleData();
      } else {
        setFeedbackMsg({ type: 'error', text: data.error || t('lifecycle.fb.approveFailed') });
      }
    } catch (err: unknown) {
      setFeedbackMsg({ type: 'error', text: err instanceof Error ? err.message : t('lifecycle.fb.approveNetwork') });
    } finally {
      setApprovingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top banner: lifecycle overview */}
      <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-400">
              <Layers className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-base font-extrabold text-slate-100">
                  {t('lifecycle.title')}
                </h2>
                <span className="px-2 py-0.5 rounded-md text-[11px] font-bold bg-slate-900 text-slate-400 border border-slate-800">
                  {t('lifecycle.badge')}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                {t('lifecycle.subtitle')}
              </p>
            </div>
          </div>

          <button
            onClick={fetchLifecycleData}
            disabled={loading}
            className="flex items-center space-x-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-300 border border-slate-700 transition-all"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
            <span>{t('lifecycle.refresh')}</span>
          </button>
        </div>

        {/* 4 Key Pillars HUD */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-4 text-xs">
          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400 font-mono">{t('lifecycle.hud.monitored')}</div>
            <div className="text-lg font-black font-mono text-slate-100 mt-0.5">
              {t('lifecycle.hud.active', { n: decayTrackers.length })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('lifecycle.hud.healthyKilled', {
                healthy: decayTrackers.filter(trk => trk.decay_status === 'HEALTHY').length,
                killed: decayTrackers.filter(trk => trk.decay_status === 'KILLED' || trk.decay_status === 'REVOCATION_TRIGGERED').length,
              })}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400 font-mono">{t('lifecycle.hud.drift')}</div>
            <div className="text-lg font-black font-mono text-slate-100 mt-0.5">
              {t('lifecycle.hud.features', { n: driftMetrics.length })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('lifecycle.hud.severe', { n: driftMetrics.filter(m => m.drift_status === 'SEVERE_DRIFT').length })}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400 font-mono">{t('lifecycle.hud.memory')}</div>
            <div className="text-lg font-black font-mono text-slate-100 mt-0.5">
              {t('lifecycle.hud.entries', { n: knowledgeBase.length })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('lifecycle.hud.shields')}
            </div>
          </div>

          <div className="p-3 bg-inset border border-slate-800/80 rounded-lg">
            <div className="text-[11px] text-slate-400 font-mono">{t('lifecycle.hud.recs')}</div>
            <div className="text-lg font-black font-mono text-indigo-400 mt-0.5">
              {t('lifecycle.hud.inQueue', { n: recommendations.length })}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              {t('lifecycle.hud.pending', { n: recommendations.filter(r => r.approval_status === 'PENDING_HUMAN_APPROVAL').length })}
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
            <span className="flex items-start gap-1.5">
              {feedbackMsg.type === 'error' ? (
                <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
              ) : feedbackMsg.type === 'success' ? (
                <CheckCircle2 className="w-4 h-4 shrink-0" aria-hidden="true" />
              ) : null}
              <span>{feedbackMsg.text}</span>
            </span>
            <button
              onClick={() => setFeedbackMsg(null)}
              title={t('lifecycle.fb.dismiss')}
              aria-label={t('lifecycle.fb.dismiss')}
              className="text-slate-400 hover:text-slate-200 ml-3"
            >
              <X className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
        )}
      </div>

      {/* Grid: 2 Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Column 1: Alpha Decay Radar & Automated Circuit-Breaker Revocation */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl flex flex-col justify-between space-y-4">
          <div>
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <AlertOctagon className="w-4 h-4 text-rose-400" />
                <h3 className="font-extrabold text-sm text-slate-100">
                  {t('lifecycle.decay.title')}
                </h3>
              </div>
              <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-rose-950 text-rose-400 border border-rose-800">
                {t('lifecycle.decay.gate')}
              </span>
            </div>

            <p className="text-xs text-slate-400 mt-2">
              {t('lifecycle.decay.desc')}
            </p>

            <div className="space-y-3 mt-4">
              {!decayTrackers.length && <div className="py-6 text-center text-xs text-slate-400">{t('lifecycle.empty.decay')}</div>}
              {decayTrackers.map(trk => {
                const isKilled = trk.decay_status === 'KILLED' || trk.decay_status === 'REVOCATION_TRIGGERED';
                const isDecaying = trk.decay_status === 'DECAYING';

                return (
                  <div
                    key={trk.hypothesis_id ?? trk.tracker_id}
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
                          {trk.strategy_identity ?? trk.tracker_id}
                        </span>
                        <span className="text-[11px] text-slate-400">({trk.hypothesis_id ?? NO_DATA})</span>
                        <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-900 border border-slate-700 text-cyan-400">
                          {trk.symbol}
                        </span>
                      </div>
                      <span
                        className={`text-[11px] font-bold px-2 py-0.5 rounded border ${
                          isKilled
                            ? 'bg-rose-950 text-rose-400 border-rose-700 animate-pulse'
                            : isDecaying
                            ? 'bg-amber-950 text-amber-400 border-amber-700'
                            : trk.decay_status === 'INSUFFICIENT'
                            ? 'bg-slate-900 text-slate-400 border-slate-700'
                            : 'bg-emerald-950 text-emerald-400 border-emerald-700'
                        }`}
                      >
                        {trk.decay_status}
                      </span>
                    </div>

                    <div className="grid grid-cols-3 gap-2 pt-2.5 text-[11px]">
                      <div>
                        <div className="text-slate-400">{t('lifecycle.decay.baseline')}</div>
                        <div className="font-bold text-slate-200">{formatBps(trk.baseline_net_edge_bps)}</div>
                      </div>
                      <div>
                        <div className="text-slate-400">{t('lifecycle.decay.realized')}</div>
                        <div
                          className={`font-bold ${
                            !isNum(trk.current_realized_edge_bps) ? 'text-slate-400' : trk.current_realized_edge_bps >= 22.0 ? 'text-emerald-400' : 'text-rose-400'
                          }`}
                        >
                          {formatBps(trk.current_realized_edge_bps)}
                        </div>
                      </div>
                      <div>
                        <div className="text-slate-400">{t('lifecycle.decay.breaches')}</div>
                        <div className="font-bold text-slate-200">
                          {trk.consecutive_sub_threshold_observations ?? NO_DATA} / {trk.max_tolerated_sub_threshold ?? NO_DATA}
                        </div>
                      </div>
                    </div>

                    {trk.revocation_reference && (
                      <div className="mt-2 text-[11px] text-rose-300 bg-rose-950/60 px-2 py-1 rounded border border-rose-900 flex items-center space-x-1">
                        <ShieldAlert className="w-3 h-3 flex-shrink-0" />
                        <span className="truncate">{t('lifecycle.decay.revocation', { ref: trk.revocation_reference })}</span>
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
              <span className="flex items-center gap-2">{t('lifecycle.decay.simTitle')}<SimBadge /></span>
              <span className="text-[11px] text-slate-400">{t('lifecycle.decay.simBadge')}</span>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">{t('lifecycle.decay.target')}</label>
                <select
                  value={selectedHypothesisForDecay}
                  onChange={e => setSelectedHypothesisForDecay(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 font-mono text-xs"
                >
                  <option value="">{decayTrackers.length ? t('lifecycle.decay.choose') : t('lifecycle.decay.noTrackers')}</option>
                  {decayTrackers.map(trk => (
                    <option key={trk.hypothesis_id ?? trk.tracker_id} value={trk.hypothesis_id ?? trk.tracker_id ?? ''}>
                      {trk.strategy_identity ?? trk.tracker_id} ({trk.hypothesis_id ?? NO_DATA})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-[11px] text-slate-400 block mb-1">{t('lifecycle.decay.observed')}</label>
                <input
                  type="number"
                  step="0.1"
                  value={simulatedEdgeBps}
                  placeholder={t('lifecycle.decay.observedPh')}
                  onChange={e => setSimulatedEdgeBps(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 font-mono text-xs"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={recordingDecay || !selectedHypothesisForDecay || simulatedEdgeBps.trim() === '' || !Number.isFinite(Number(simulatedEdgeBps))}
              className="w-full py-1.5 rounded-md bg-rose-600 hover:bg-rose-500 disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed text-white font-bold text-xs transition-all flex items-center justify-center space-x-1"
            >
              <span>{recordingDecay ? t('lifecycle.decay.evaluating') : t('lifecycle.decay.record')}</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </form>
        </div>

        {/* Column 2: Data Drift & Feature Drift Monitoring (KS-Statistic & PSI) */}
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Activity className="w-4 h-4 text-amber-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                {t('lifecycle.drift.title')}
              </h3>
            </div>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-amber-950 text-amber-400 border border-amber-800">
              {t('lifecycle.drift.badge')}
            </span>
          </div>

          <p className="text-xs text-slate-400">
            {t('lifecycle.drift.desc')}
          </p>

          <div className="space-y-3">
            {!driftMetrics.length && <div className="py-6 text-center text-xs text-slate-400">{t('lifecycle.empty.drift')}</div>}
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
                      <span className="text-[11px] text-slate-400 ml-2">[{m.symbol}]</span>
                    </div>
                    <span
                      className={`text-[11px] font-bold px-2 py-0.5 rounded border ${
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
                      <div className="text-slate-400">{t('lifecycle.drift.ks')}</div>
                      <div className="font-bold text-slate-200">{m.ks_statistic}</div>
                    </div>
                    <div>
                      <div className="text-slate-400">{t('lifecycle.drift.psi')}</div>
                      <div className={`font-bold ${m.psi_index > 0.25 ? 'text-rose-400' : 'text-slate-200'}`}>
                        {m.psi_index}
                      </div>
                    </div>
                    <div>
                      <div className="text-slate-400">{t('lifecycle.drift.baselineMean')}</div>
                      <div className="font-bold text-slate-200">{m.baseline_mean}</div>
                    </div>
                    <div>
                      <div className="text-slate-400">{t('lifecycle.drift.currentMean')}</div>
                      <div className="font-bold text-slate-200">{m.current_mean}</div>
                    </div>
                  </div>

                  {isSevere && (
                    <div className="mt-2 text-[11px] text-rose-300 bg-rose-950/50 p-1.5 rounded border border-rose-900/60 flex items-center space-x-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 text-rose-400 flex-shrink-0" />
                      <span>{t('lifecycle.drift.warning')}</span>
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
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <BookOpen className="w-4 h-4 text-cyan-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                {t('lifecycle.kb.title')}
              </h3>
            </div>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-400 border border-cyan-800">
              {t('lifecycle.kb.badge')}
            </span>
          </div>

          <p className="text-xs text-slate-400">
            {t('lifecycle.kb.desc')}
          </p>

          <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
            {!knowledgeBase.length && <div className="py-6 text-center text-xs text-slate-400">{t('lifecycle.empty.kb')}</div>}
            {knowledgeBase.map(k => (
              <div
                key={k.failure_id}
                className="p-3 bg-slate-950/60 border border-slate-800 rounded-lg text-xs font-mono space-y-2"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <span className="font-bold text-slate-100">{k.factor_name}</span>
                    <span className="text-[11px] text-slate-400">({k.failure_id})</span>
                  </div>
                  <span className="text-[11px] px-2 py-0.5 rounded bg-rose-950/80 text-rose-300 border border-rose-800">
                    {k.failure_category}
                  </span>
                </div>

                <div className="text-[11px] text-slate-300">
                  <span className="text-slate-400 font-semibold">{t('lifecycle.kb.rootCause')}</span>
                  {k.rejection_root_cause}
                </div>

                <div className="p-2 bg-slate-900 border border-slate-800 rounded text-[11px] text-amber-300/90">
                  <span className="font-bold text-slate-400">{t('lifecycle.kb.forbidden')}</span>
                  {JSON.stringify(k.forbidden_parameter_space)}
                </div>

                <div className="text-[11px] text-cyan-300 italic flex items-start gap-1.5">
                  <Lightbulb className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                  <span>{t('lifecycle.kb.lesson', { lesson: k.lessons_learned })}</span>
                </div>
              </div>
            ))}
          </div>

          {/* Interactive Anti-Repetition Check */}
          <form onSubmit={handleTestAntiRepetition} className="p-3 bg-slate-900/80 border border-slate-800 rounded-lg text-xs space-y-3">
            <div className="font-bold text-slate-200">{t('lifecycle.kb.testTitle')}</div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">{t('lifecycle.kb.factor')}</label>
                <input
                  type="text"
                  value={testFactorName}
                  placeholder={t('lifecycle.kb.factorPh')}
                  onChange={e => setTestFactorName(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 font-mono text-xs"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">{t('lifecycle.kb.holding')}</label>
                <input
                  type="number"
                  value={testHoldingHours}
                  placeholder={t('lifecycle.kb.holdingPh')}
                  onChange={e => setTestHoldingHours(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 font-mono text-xs"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={!testFactorName.trim() || testHoldingHours.trim() === ''}
              className="w-full py-1.5 rounded-md bg-cyan-600 hover:bg-cyan-500 disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed text-slate-950 font-bold text-xs transition-all flex items-center justify-center space-x-1"
            >
              <span>{t('lifecycle.kb.test')}</span>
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
        <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Sparkles className="w-4 h-4 text-indigo-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                {t('lifecycle.recs.title')}
              </h3>
            </div>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-indigo-950 text-indigo-400 border border-indigo-800">
              {t('lifecycle.recs.badge')}
            </span>
          </div>

          <p className="text-xs text-slate-400">
            {t('lifecycle.recs.desc')}
          </p>

          <div className="space-y-3">
            {!recommendations.length && <div className="py-6 text-center text-xs text-slate-400">{t('lifecycle.empty.recs')}</div>}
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
                      <span className="text-[11px] text-slate-400">
                        {t('lifecycle.recs.parent', { id: rec.parent_hypothesis_id })}
                      </span>
                    </div>
                    <span
                      className={`text-[11px] font-bold px-2 py-0.5 rounded border ${
                        isApproved
                          ? 'bg-emerald-950 text-emerald-400 border-emerald-700'
                          : 'bg-amber-950 text-amber-400 border-amber-700'
                      }`}
                    >
                      {rec.approval_status}
                    </span>
                  </div>

                  <div className="text-slate-200">
                    <span className="text-slate-400 font-semibold">{t('lifecycle.recs.variation')}</span>
                    {rec.proposed_variation}
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-[11px]">
                    <div>
                      <span className="text-slate-400">{t('lifecycle.recs.regime')}</span>
                      <span className="text-cyan-400 font-bold uppercase">{rec.target_regime}</span>
                    </div>
                    <div>
                      <span className="text-slate-400">{t('lifecycle.recs.gain')}</span>
                      <span className="text-emerald-400 font-bold">{rec.expected_improvement}</span>
                    </div>
                  </div>

                  <div className="p-2 bg-slate-900 border border-slate-800 rounded text-[11px] text-slate-400">
                    <span className="text-slate-300 font-semibold">{t('lifecycle.recs.rationale')}</span>
                    {rec.rationale}
                  </div>

                  {isApproved ? (
                    <div className="flex items-center justify-between pt-1 text-[11px] text-emerald-400">
                      <div className="flex items-center space-x-1">
                        <UserCheck className="w-3.5 h-3.5" />
                        <span>{t('lifecycle.recs.approvedBy', { by: rec.approved_by })}</span>
                      </div>
                      <span className="text-slate-400">{rec.approved_at_utc}</span>
                    </div>
                  ) : (
                    <button
                      onClick={() => handleApproveRecommendation(rec.recommendation_id)}
                      disabled={approvingId === rec.recommendation_id}
                      className="w-full py-1.5 rounded-md bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs transition-all flex items-center justify-center space-x-1.5 shadow-md"
                    >
                      <UserCheck className="w-3.5 h-3.5" />
                      <span>
                        {approvingId === rec.recommendation_id
                          ? t('lifecycle.recs.recording')
                          : t('lifecycle.recs.approve')}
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
