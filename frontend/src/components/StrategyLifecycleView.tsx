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
import { CheckCircle2, RefreshCw, UserCheck, XCircle, X } from 'lucide-react';
import { apiFetch } from '../utils/api';
import { useI18n } from '../i18n';
import { SimBadge } from './ui/SimBadge';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

const decayTone = (status: AlphaDecayTracker['decay_status']): TagTone =>
  status === 'KILLED' || status === 'REVOCATION_TRIGGERED'
    ? 'down'
    : status === 'DECAYING'
    ? 'warn'
    : status === 'INSUFFICIENT'
    ? 'neutral'
    : 'up';

const driftTone = (status: DriftMonitorMetrics['drift_status']): TagTone =>
  status === 'SEVERE_DRIFT' ? 'down' : status === 'MODERATE_DRIFT' ? 'warn' : 'up';

/** `embedded`: rendered inside another screen (the scorecard), which owns the h2; refresh moves into the readout. */
export const StrategyLifecycleView: React.FC<{ embedded?: boolean }> = ({ embedded = false }) => {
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

  const refreshButton = (
    <button
      type="button"
      onClick={fetchLifecycleData}
      disabled={loading}
      className="sf-btn sf-btn-secondary"
    >
      <RefreshCw className={`w-4 h-4 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
      <span>{t('lifecycle.refresh')}</span>
    </button>
  );

  // The four lifecycle figures; on the lifecycle screen they sit in its lead panel, inside the scorecard in a panel of their own.
  const hud = (
    <Readout label={t('lifecycle.title')} action={embedded ? refreshButton : undefined}>
      <ReadoutItem
        lead
        label={t('lifecycle.hud.monitored')}
        value={t('lifecycle.hud.active', { n: decayTrackers.length })}
        note={t('lifecycle.hud.healthyKilled', {
          healthy: decayTrackers.filter(trk => trk.decay_status === 'HEALTHY').length,
          killed: decayTrackers.filter(trk => trk.decay_status === 'KILLED' || trk.decay_status === 'REVOCATION_TRIGGERED').length,
        })}
      />
      <ReadoutItem
        label={t('lifecycle.hud.drift')}
        value={t('lifecycle.hud.features', { n: driftMetrics.length })}
        note={t('lifecycle.hud.severe', { n: driftMetrics.filter(m => m.drift_status === 'SEVERE_DRIFT').length })}
      />
      <ReadoutItem
        label={t('lifecycle.hud.memory')}
        value={t('lifecycle.hud.entries', { n: knowledgeBase.length })}
        note={t('lifecycle.hud.shields')}
      />
      <ReadoutItem
        label={t('lifecycle.hud.recs')}
        value={t('lifecycle.hud.inQueue', { n: recommendations.length })}
        note={t('lifecycle.hud.pending', { n: recommendations.filter(r => r.approval_status === 'PENDING_HUMAN_APPROVAL').length })}
        tone="sim"
      />
    </Readout>
  );

  return (
    <div className="space-y-6">
      {!embedded ? (
        <ScreenHead
          title={t('lifecycle.title')}
          lede={t('lifecycle.subtitle')}
          actions={refreshButton}
        >
          {hud}
        </ScreenHead>
      ) : (
        <Panel title={t('lifecycle.title')} meta={t('lifecycle.subtitle')}>
          {hud}
        </Panel>
      )}

      {feedbackMsg && (
        <div
          className="sf-notice justify-between"
          data-tone={feedbackMsg.type === 'error' ? 'down' : feedbackMsg.type === 'success' ? 'up' : undefined}
          role={feedbackMsg.type === 'error' ? 'alert' : 'status'}
        >
          <span className="flex items-start gap-1.5 min-w-0">
            {feedbackMsg.type === 'success' ? <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" /> : null}
            <span className="break-words min-w-0">{feedbackMsg.text}</span>
          </span>
          <button
            onClick={() => setFeedbackMsg(null)}
            title={t('lifecycle.fb.dismiss')}
            aria-label={t('lifecycle.fb.dismiss')}
            className="sf-btn sf-btn-quiet sf-btn-sm shrink-0"
          >
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Alpha decay and circuit-breaker revocation */}
        <Panel title={t('lifecycle.decay.title')} meta={t('lifecycle.decay.desc')} className="space-y-4">
          {!decayTrackers.length ? (
            <div className="sf-empty">{t('lifecycle.empty.decay')}</div>
          ) : (
            <ul className="sf-rows">
              {decayTrackers.map(trk => (
                <li key={trk.hypothesis_id ?? trk.tracker_id} className="py-4 first:pt-0">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
                      <span className="font-medium text-ink">{trk.strategy_identity ?? trk.tracker_id}</span>
                      <span className="font-code text-[12px] text-ink-4 break-all">({trk.hypothesis_id ?? NO_DATA})</span>
                      <Tag>{trk.symbol}</Tag>
                    </div>
                    <Tag tone={decayTone(trk.decay_status)}>{trk.decay_status}</Tag>
                  </div>

                  <dl className="grid grid-cols-1 sm:grid-cols-3 gap-x-4 gap-y-2 mt-3 text-[13px]">
                    <div>
                      <dt className="text-ink-3">{t('lifecycle.decay.baseline')}</dt>
                      <dd className="font-medium text-ink tabular-nums">{formatBps(trk.baseline_net_edge_bps)}</dd>
                    </div>
                    <div>
                      <dt className="text-ink-3">{t('lifecycle.decay.realized')}</dt>
                      <dd className={`font-medium tabular-nums ${!isNum(trk.current_realized_edge_bps) ? 'text-ink-3' : 'text-ink'}`}>
                        {formatBps(trk.current_realized_edge_bps)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-ink-3">{t('lifecycle.decay.breaches')}</dt>
                      <dd className="font-medium text-ink tabular-nums">
                        {trk.consecutive_sub_threshold_observations ?? NO_DATA} / {trk.max_tolerated_sub_threshold ?? NO_DATA}
                      </dd>
                    </div>
                  </dl>

                  {trk.revocation_reference && (
                    <div className="sf-notice mt-3" data-tone="down">
                      <span className="break-all">{t('lifecycle.decay.revocation', { ref: trk.revocation_reference })}</span>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}

          {/* Interactive observation simulator */}
          <form onSubmit={handleRecordObservation} className="sf-well space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="sf-subhead flex items-center gap-2">{t('lifecycle.decay.simTitle')}<SimBadge /></h4>
              <span className="text-[13px] text-ink-3">{t('lifecycle.decay.simBadge')}</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="sf-label">{t('lifecycle.decay.target')}</label>
                <select
                  value={selectedHypothesisForDecay}
                  onChange={e => setSelectedHypothesisForDecay(e.target.value)}
                  className="sf-field"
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
                <label className="sf-label">{t('lifecycle.decay.observed')}</label>
                <input
                  type="number"
                  step="0.1"
                  value={simulatedEdgeBps}
                  placeholder={t('lifecycle.decay.observedPh')}
                  onChange={e => setSimulatedEdgeBps(e.target.value)}
                  className="sf-field"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={recordingDecay || !selectedHypothesisForDecay || simulatedEdgeBps.trim() === '' || !Number.isFinite(Number(simulatedEdgeBps))}
              className="sf-btn sf-btn-action"
            >
              <span>{recordingDecay ? t('lifecycle.decay.evaluating') : t('lifecycle.decay.record')}</span>
            </button>
          </form>
        </Panel>

        {/* Data and feature drift (KS statistic, PSI) */}
        <Panel title={t('lifecycle.drift.title')} meta={t('lifecycle.drift.desc')}>
          {!driftMetrics.length ? (
            <div className="sf-empty">{t('lifecycle.empty.drift')}</div>
          ) : (
            <ul className="sf-rows">
              {driftMetrics.map(m => {
                const isSevere = m.drift_status === 'SEVERE_DRIFT';
                return (
                  <li key={`${m.symbol}-${m.feature_name}`} className="py-4 first:pt-0">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <span className="font-medium text-ink">{m.feature_name}</span>
                        <span className="text-[13px] text-ink-3 ml-2">[{m.symbol}]</span>
                      </div>
                      <Tag tone={driftTone(m.drift_status)}>{m.drift_status}</Tag>
                    </div>

                    <dl className="grid grid-cols-2 sm:grid-cols-4 gap-x-4 gap-y-2 mt-3 text-[13px]">
                      <div>
                        <dt className="text-ink-3">{t('lifecycle.drift.ks')}</dt>
                        <dd className="font-medium text-ink tabular-nums">{m.ks_statistic}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-3">{t('lifecycle.drift.psi')}</dt>
                        <dd className={`font-medium tabular-nums ${m.psi_index > 0.25 ? 'text-down' : 'text-ink'}`}>{m.psi_index}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-3">{t('lifecycle.drift.baselineMean')}</dt>
                        <dd className="font-medium text-ink tabular-nums">{m.baseline_mean}</dd>
                      </div>
                      <div>
                        <dt className="text-ink-3">{t('lifecycle.drift.currentMean')}</dt>
                        <dd className="font-medium text-ink tabular-nums">{m.current_mean}</dd>
                      </div>
                    </dl>

                    {isSevere && (
                      <div className="sf-notice mt-3" data-tone="down">
                        <span>{t('lifecycle.drift.warning')}</span>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Anti-repetition falsification memory */}
        <Panel title={t('lifecycle.kb.title')} meta={t('lifecycle.kb.desc')} className="space-y-4">
          {!knowledgeBase.length ? (
            <div className="sf-empty">{t('lifecycle.empty.kb')}</div>
          ) : (
            <ul className="sf-rows max-h-72 overflow-y-auto pr-1">
              {knowledgeBase.map(k => (
                <li key={k.failure_id} className="py-4 first:pt-0 space-y-2 text-[13px]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="min-w-0">
                      <span className="font-medium text-ink text-[14px]">{k.factor_name}</span>
                      <span className="font-code text-[12px] text-ink-4 ml-2 break-all">({k.failure_id})</span>
                    </div>
                    <Tag tone="down">{k.failure_category}</Tag>
                  </div>

                  <div className="text-ink-2">
                    <span className="text-ink-3 font-medium">{t('lifecycle.kb.rootCause')}</span>
                    {k.rejection_root_cause}
                  </div>

                  <div className="text-ink-2 break-words">
                    <span className="text-ink-3 font-medium">{t('lifecycle.kb.forbidden')}</span>
                    <span className="font-code text-[12px]">{JSON.stringify(k.forbidden_parameter_space)}</span>
                  </div>

                  <div className="text-ink-3 italic">{t('lifecycle.kb.lesson', { lesson: k.lessons_learned })}</div>
                </li>
              ))}
            </ul>
          )}

          {/* Interactive anti-repetition check */}
          <form onSubmit={handleTestAntiRepetition} className="sf-well space-y-4">
            <h4 className="sf-subhead">{t('lifecycle.kb.testTitle')}</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="sf-label">{t('lifecycle.kb.factor')}</label>
                <input
                  type="text"
                  value={testFactorName}
                  placeholder={t('lifecycle.kb.factorPh')}
                  onChange={e => setTestFactorName(e.target.value)}
                  className="sf-field"
                />
              </div>
              <div>
                <label className="sf-label">{t('lifecycle.kb.holding')}</label>
                <input
                  type="number"
                  value={testHoldingHours}
                  placeholder={t('lifecycle.kb.holdingPh')}
                  onChange={e => setTestHoldingHours(e.target.value)}
                  className="sf-field"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={!testFactorName.trim() || testHoldingHours.trim() === ''}
              className="sf-btn sf-btn-action"
            >
              <span>{t('lifecycle.kb.test')}</span>
            </button>

            {repetitionCheckResult && (
              <div className="sf-notice" data-tone={repetitionCheckResult.forbidden ? 'down' : 'up'} role="status">
                {repetitionCheckResult.forbidden ? (
                  <XCircle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                ) : (
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                )}
                <span className="break-words min-w-0">{repetitionCheckResult.reason}</span>
              </div>
            )}
          </form>
        </Panel>

        {/* AI experiment recommendations behind the human approval boundary (model output) */}
        <Panel title={t('lifecycle.recs.title')} meta={t('lifecycle.recs.desc')}>
          {!recommendations.length ? (
            <div className="sf-empty">{t('lifecycle.empty.recs')}</div>
          ) : (
            <ul className="sf-rows">
              {recommendations.map(rec => {
                const isApproved = rec.approval_status === 'APPROVED';

                return (
                  <li key={rec.recommendation_id} className="py-4 first:pt-0 space-y-3 text-[13px]">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <span className="font-code text-[14px] font-medium text-sim break-all">{rec.recommendation_id}</span>
                        <span className="text-ink-3 ml-2">
                          {t('lifecycle.recs.parent', { id: rec.parent_hypothesis_id })}
                        </span>
                      </div>
                      <Tag tone={isApproved ? 'up' : 'warn'}>{rec.approval_status}</Tag>
                    </div>

                    <div className="text-ink">
                      <span className="text-ink-3 font-medium">{t('lifecycle.recs.variation')}</span>
                      {rec.proposed_variation}
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <div>
                        <span className="text-ink-3">{t('lifecycle.recs.regime')}</span>
                        <span className="text-ink font-medium">{rec.target_regime}</span>
                      </div>
                      <div>
                        <span className="text-ink-3">{t('lifecycle.recs.gain')}</span>
                        <span className="text-ink font-medium">{rec.expected_improvement}</span>
                      </div>
                    </div>

                    <div className="sf-well text-ink-3">
                      <span className="text-ink-2 font-medium">{t('lifecycle.recs.rationale')}</span>
                      {rec.rationale}
                    </div>

                    {isApproved ? (
                      <div className="flex flex-wrap items-center justify-between gap-2 text-up">
                        <div className="flex items-center gap-1">
                          <UserCheck className="w-4 h-4" aria-hidden="true" />
                          <span>{t('lifecycle.recs.approvedBy', { by: rec.approved_by })}</span>
                        </div>
                        <span className="text-ink-3 tabular-nums">{rec.approved_at_utc}</span>
                      </div>
                    ) : (
                      <button
                        onClick={() => handleApproveRecommendation(rec.recommendation_id)}
                        disabled={approvingId === rec.recommendation_id}
                        className="sf-btn sf-btn-action"
                      >
                        <UserCheck className="w-4 h-4" aria-hidden="true" />
                        <span>
                          {approvingId === rec.recommendation_id
                            ? t('lifecycle.recs.recording')
                            : t('lifecycle.recs.approve')}
                        </span>
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
};
