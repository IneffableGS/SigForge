import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { RotateCcw, Check, AlertTriangle } from 'lucide-react';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';
import { CopilotPanel } from './CopilotPanel';
import { ComputeInfraView } from './ComputeInfraView';
import { apiFetch } from '../utils/api';
import { formatBps, isNum, NO_DATA } from '../utils/math';
import { useI18n } from '../i18n';

/** A HUD value's colour: neutral when missing (DESIGN.md: The Neutral Absence Rule). */
const tone = (v: unknown) => (v === null || v === undefined ? ('muted' as const) : undefined);

/** Column heads reuse the label strings, which end with a colon. */
const head = (label: string) => label.replace(/[:：]\s*$/, '');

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

  const modelStatusTone = (status: string): TagTone =>
    status === 'ACTIVE_CANDIDATE' ? 'neutral' : status === 'VALIDATING' ? 'warn' : status === 'BENCHMARK' ? 'neutral' : 'down';

  return (
    <div className="space-y-6">
      <ScreenHead title={t('models.title')} lede={t('models.subtitle')}>
        {/* Observability & telemetry */}
        <Readout label={t('models.title')}>
          <ReadoutItem
            lead
            label={t('models.hud.uptime')}
            value={observabilityMetrics?.server_uptime_seconds != null ? `${observabilityMetrics.server_uptime_seconds}s` : '--'}
            tone={tone(observabilityMetrics?.server_uptime_seconds)}
          />
          <ReadoutItem
            label={t('models.hud.api')}
            value={observabilityMetrics?.total_api_requests ?? '--'}
            tone={tone(observabilityMetrics?.total_api_requests)}
          />
          <ReadoutItem
            label={t('models.hud.auths')}
            value={observabilityMetrics?.active_authorizations ?? '--'}
            tone={tone(observabilityMetrics?.active_authorizations)}
          />
          <ReadoutItem
            label={t('models.hud.attempts')}
            value={observabilityMetrics?.consumed_attempts ?? '--'}
            tone={tone(observabilityMetrics?.consumed_attempts)}
          />
          {/* missing -> neutral "--"; desync is a failure, never pass-green */}
          <ReadoutItem
            label={t('models.hud.reconciled')}
            value={
              observabilityMetrics?.reconciliation_balanced == null
                ? '--'
                : observabilityMetrics.reconciliation_balanced
                ? t('models.hud.balanced')
                : t('models.hud.desync')
            }
            tone={
              observabilityMetrics?.reconciliation_balanced == null
                ? 'muted'
                : observabilityMetrics.reconciliation_balanced
                ? 'up'
                : 'down'
            }
          />
          <ReadoutItem
            label={t('models.hud.gate')}
            value={observabilityMetrics?.production_min_edge_bps != null ? `${observabilityMetrics.production_min_edge_bps} bps` : '--'}
            tone={tone(observabilityMetrics?.production_min_edge_bps)}
          />
        </Readout>
        {/* Baseline seal & integrity verification */}
        <div className="sf-notice flex flex-col md:flex-row md:items-center justify-between gap-4" data-tone={baselineReport ? 'up' : baselineError ? 'warn' : undefined}>
          <div className="space-y-1 min-w-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="font-semibold text-ink">{t('models.baseline.title')}</span>
              <Tag tone={baselineReport ? 'up' : baselineError ? 'warn' : 'neutral'}>
                {baselineReport ? t('models.baseline.verified') : baselineError ? t('models.baseline.notWired') : t('models.baseline.notRun')}
              </Tag>
            </div>
            <p className="text-[12px] text-ink-3">
              {t('models.baseline.desc')}
            </p>
            {baselineError && !baselineReport && (
              <div className="pt-1 text-[12px] text-warn font-code [overflow-wrap:anywhere]">{baselineError}</div>
            )}
            {baselineReport && (
              <div className="pt-1 text-[12px] text-up flex items-center gap-1">
                <Check className="w-3.5 h-3.5" aria-hidden="true" /> {baselineReport.evidence_summary} ({baselineReport.verified_at_utc.split('T')[1].split('.')[0]} UTC)
              </div>
            )}
          </div>

          <button
            onClick={handleVerifyBaseline}
            disabled={verifyingBaseline}
            className="sf-btn sf-btn-secondary shrink-0"
          >
            {verifyingBaseline && <RotateCcw className="w-3.5 h-3.5 motion-safe:animate-spin" />}
            <span>{verifyingBaseline ? t('models.baseline.verifying') : t('models.baseline.verify')}</span>
          </button>
        </div>
      </ScreenHead>

      {/* Foundation time-series benchmark suite (AAAI 2026 Kronos vs Chronos-Bolt) */}
      <Panel
        title={t('models.bench.title')}
        meta={t('models.bench.desc')}
        actions={
          <button
            onClick={handleRunBenchmark}
            disabled={runningBenchmark}
            className="sf-btn sf-btn-primary"
          >
            <RotateCcw className={`w-3.5 h-3.5 ${runningBenchmark ? 'motion-safe:animate-spin' : ''}`} />
            <span>{runningBenchmark ? t('models.bench.running') : t('models.bench.run')}</span>
          </button>
        }
      >
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('models.bench.col.model')}</th>
                <th>{t('models.bench.col.horizon')}</th>
                <th className="num">RankIC</th>
                <th className="num">IC_IR</th>
                <th className="num">{t('models.bench.col.dirAcc')}</th>
                <th className="num">{t('models.bench.col.gross')}</th>
                <th className="num">{t('models.bench.col.friction')}</th>
                <th className="num">{t('models.bench.col.net')}</th>
                <th>{t('models.bench.col.gate')}</th>
                <th>ONNX SHA-256</th>
              </tr>
            </thead>
            <tbody>
              {!benchmarks.length && (
                <tr>
                  <td colSpan={10} className="sf-empty">{t('models.empty.bench')}</td>
                </tr>
              )}
              {benchmarks.map(b => {
                const passed = b.gate_passed_22bps;
                return (
                  <tr key={b.model_id}>
                    <td className="font-semibold text-ink">
                      {b.model_name}
                    </td>
                    <td className="text-ink-2">{b.horizon}</td>
                    <td className="num">{b.rank_ic.toFixed(3)}</td>
                    <td className="num">{b.ic_ir.toFixed(2)}</td>
                    <td className="num">{b.directional_accuracy_pct.toFixed(1)}%</td>
                    <td className="num">+{b.gross_edge_bps.toFixed(1)} bps</td>
                    <td className="num text-down">-{b.friction_floor_bps.toFixed(1)} bps</td>
                    <td className={`num font-semibold ${passed ? 'text-up' : 'text-warn'}`}>
                      {b.net_edge_bps > 0 ? '+' : ''}{b.net_edge_bps.toFixed(1)} bps
                    </td>
                    <td>
                      <Tag tone={passed ? 'up' : 'down'}>{b.adr0514_verdict}</Tag>
                    </td>
                    <td className="font-code text-[12px] text-ink-3">
                      <code>{b.onnx_artifact_sha256.substring(0, 10)}…</code>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <p className="mt-4 text-[12px] text-ink-3 [overflow-wrap:anywhere]">
          {t('models.bench.gate1')}<code className="font-code">docs/research/timeseries_benchmark_report.md</code>
        </p>
      </Panel>

      {/* Registered models */}
      <Panel title={t('models.catalog.title', { n: models.length })} meta={t('models.catalog.lineage')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('models.bench.col.model')}</th>
                <th>{head(t('models.catalog.arch'))}</th>
                <th>{head(t('models.catalog.horizon'))}</th>
                <th className="num">IC / IC_IR</th>
                <th className="num">{head(t('models.catalog.directional'))}</th>
                <th className="num">{head(t('models.catalog.netEdge'))}</th>
                <th className="num">{head(t('models.catalog.latency'))}</th>
              </tr>
            </thead>
            <tbody>
              {!models.length && (
                <tr>
                  <td colSpan={7} className="sf-empty">{t('models.empty.catalog')}</td>
                </tr>
              )}
              {models.map(m => (
                <tr key={m.model_id}>
                  <td className="min-w-[16rem]">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="font-semibold text-ink">{m.name}</span>
                      <Tag tone={modelStatusTone(m.status)}>{m.status.replace('_', ' ')}</Tag>
                    </div>
                    <div className="text-[12px] text-ink-3 mt-1 break-all">
                      <span className="font-code">{m.model_id}</span> v{m.version}
                    </div>
                    <p className="text-[12px] text-ink-3 mt-1">{m.description}</p>
                    <p className="text-[12px] text-ink-4 mt-1 [overflow-wrap:anywhere]">
                      {t('models.catalog.features', { list: m.features_used.join(', ') })}
                    </p>
                  </td>
                  <td>{m.architecture.split('_')[0]}</td>
                  <td>{m.prediction_horizon}, {m.target_symbol}</td>
                  <td className="num">
                    {m.metrics.information_coefficient_ic.toFixed(3)} / {m.metrics.ic_information_ratio.toFixed(2)}
                  </td>
                  <td className="num">
                    {m.metrics.directional_accuracy_pct}%
                  </td>
                  <td className="num text-sim">
                    {m.metrics.simulated_net_edge_bps.toFixed(1)}
                  </td>
                  <td className="num">{m.metrics.inference_latency_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {/* Two Column Layout: Model Comparison & Experiment Tracker */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: Benchmark vs. Challenger Model Comparison */}
        <Panel title={t('models.compare.title')}>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="sf-label" htmlFor="models-compare-benchmark">{t('models.compare.benchmark')}</label>
              <select
                id="models-compare-benchmark"
                value={benchmarkId}
                onChange={e => setBenchmarkId(e.target.value)}
                className="sf-field w-full"
              >
                <option value="">{models.length ? t('models.compare.choose') : t('models.empty.catalog')}</option>
                {models.map(m => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.name.substring(0, 28)}…
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="sf-label" htmlFor="models-compare-challenger">{t('models.compare.challenger')}</label>
              <select
                id="models-compare-challenger"
                value={challengerId}
                onChange={e => setChallengerId(e.target.value)}
                className="sf-field w-full"
              >
                <option value="">{models.length ? t('models.compare.choose') : t('models.empty.catalog')}</option>
                {models.map(m => (
                  <option key={m.model_id} value={m.model_id}>
                    {m.name.substring(0, 28)}…
                  </option>
                ))}
              </select>
            </div>
          </div>

          <button
            onClick={handleRunComparison}
            disabled={comparing || models.length < 2 || !benchmarkId || !challengerId || benchmarkId === challengerId}
            className="sf-btn sf-btn-action mt-4"
          >
            {comparing && <RotateCcw className="w-3.5 h-3.5 motion-safe:animate-spin" />}
            <span>{comparing ? t('models.compare.evaluating') : t('models.compare.run')}</span>
          </button>

          {comparisonResult && (
            <div className="space-y-4 mt-6">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                <span className="text-ink-3">{t('models.compare.outcome')}</span>
                <Tag tone={comparisonResult.overall_winner === 'CHALLENGER' ? 'up' : 'neutral'}>
                  {t('models.compare.winner', { w: comparisonResult.overall_winner })}
                </Tag>
              </div>

              <div className="sf-table-scroll">
                <table className="sf-table">
                  <thead>
                    <tr>
                      <th>{t('models.compare.col.metric')}</th>
                      <th className="num">{t('models.compare.col.benchmark')}</th>
                      <th className="num">{t('models.compare.col.challenger')}</th>
                      <th className="num">{t('models.compare.col.delta')}</th>
                      <th className="num">{t('models.compare.col.advantage')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisonResult.comparisons.map((c: any) => (
                      <tr key={c.metric_name}>
                        <td>{c.metric_name}</td>
                        <td className="num text-ink-3">{c.benchmark_value}</td>
                        <td className="num font-semibold text-ink">{c.challenger_value}</td>
                        <td
                          className={`num font-semibold ${
                            c.delta > 0 ? 'text-up' : c.delta < 0 ? 'text-down' : 'text-ink-3'
                          }`}
                        >
                          {c.delta > 0 ? `+${c.delta}` : c.delta}
                        </td>
                        <td className="num">
                          <Tag tone={c.winner === 'CHALLENGER' ? 'up' : 'neutral'}>{c.winner}</Tag>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <ul className="space-y-1 text-[12px] text-ink-3 list-disc pl-4">
                {comparisonResult.notes.map((note: string, idx: number) => (
                  <li key={idx}>{note}</li>
                ))}
              </ul>
            </div>
          )}
        </Panel>

        {/* Right: Experiment Run Tracker & Lineage */}
        <Panel title={t('models.exp.title')} meta={t('models.exp.badge')}>
          <div className="sf-rows">
            {!experiments.length && <div className="sf-empty">{t('models.empty.exp')}</div>}
            {experiments.map(exp => (
              <div key={exp.experiment_id} className="space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink font-code break-all">{exp.experiment_id}</span>
                  <Tag tone={exp.meets_oos_criteria ? 'up' : 'down'}>
                    {t('models.exp.gate', { state: exp.meets_oos_criteria ? t('models.exp.pass') : t('models.exp.fail') })}
                  </Tag>
                </div>

                <dl className="sf-kv">
                  <dt>{head(t('models.exp.model'))}</dt>
                  <dd className="break-all">{exp.model_id}</dd>
                  <dt>{head(t('models.exp.hypothesis'))}</dt>
                  <dd className="break-all">{exp.hypothesis_ref}</dd>
                  <dt>{head(t('models.exp.dataset'))}</dt>
                  <dd className="break-all">{exp.dataset_manifest_ref}</dd>
                </dl>

                <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-[12px]">
                  <span className="text-ink-3">
                    {t('models.exp.oosWindow', { from: exp.oos_window.start_utc.split('T')[0], to: exp.oos_window.end_utc.split('T')[0] })}
                  </span>
                  <span className="text-sim font-semibold">
                    {t('models.exp.netEdge', { bps: exp.metrics.simulated_net_edge_bps })}
                  </span>
                </div>

                <p className="text-[12px] text-ink-3">
                  "{exp.notes}"
                </p>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <CopilotPanel />

      {/* Strategy lifecycle */}
      <Panel title={t('models.lc.title')} meta={t('models.lc.desc')}>
        <div className="sf-notice mb-6" data-tone="warn">{t('models.lc.boundary')}</div>

        <div className="grid grid-cols-1 md:grid-cols-2 border-t border-line text-xs">
          {/* Alpha Decay Monitor */}
          <section className="py-5 border-b border-line md:pr-6">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h4 className="sf-subhead">{t('models.lc.decayTitle')}</h4>
              <span className="text-[12px] text-ink-3">{t('models.lc.threshold', { value: isNum(lifecycleDecay[0]?.halt_threshold) ? String(lifecycleDecay[0].halt_threshold) : NO_DATA })}</span>
            </div>

            <div className="sf-rows mt-3">
              {!lifecycleDecay.length && <div className="sf-empty">{t('lifecycle.empty.decay')}</div>}
              {lifecycleDecay.map(d => (
                <div key={d.hypothesis_id ?? d.tracker_id} className="space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-ink break-all">{d.strategy_identity ?? d.tracker_id} ({d.symbol})</span>
                    <Tag tone={d.decay_status === 'HEALTHY' ? 'up' : d.decay_status === 'DECAYING' ? 'warn' : d.decay_status === 'INSUFFICIENT' ? 'neutral' : 'down'}>
                      {d.decay_status}
                    </Tag>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-x-4 gap-y-1 text-[12px] text-ink-3">
                    <div>{t('models.lc.baseline')}<span className="text-ink tabular-nums">{formatBps(d.baseline_net_edge_bps)}</span></div>
                    <div>{t('models.lc.realized')}<span className={!isNum(d.current_realized_edge_bps) ? 'text-ink-3 font-semibold tabular-nums' : 'text-ink font-semibold tabular-nums'}>{formatBps(d.current_realized_edge_bps)}</span></div>
                    <div>{t('models.lc.breaches')}<span className="text-warn font-semibold tabular-nums">{d.consecutive_sub_threshold_observations ?? NO_DATA}/{d.max_tolerated_sub_threshold ?? NO_DATA}</span></div>
                  </div>

                  {isNum(d.consecutive_sub_threshold_observations) && isNum(d.max_tolerated_sub_threshold) && d.consecutive_sub_threshold_observations >= d.max_tolerated_sub_threshold && (
                    <div className="sf-notice flex items-start gap-1.5" data-tone="down">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />
                      <span>{t('models.lc.killEngaged')}</span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          {/* Feature & Data Drift Monitor */}
          <section className="py-5 border-b border-line md:pl-6 md:border-l">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h4 className="sf-subhead">{t('models.lc.driftTitle')}</h4>
              <span className="text-[12px] text-ink-3">{t('models.lc.psiAlert')}</span>
            </div>

            <div className="sf-rows mt-3">
              {!lifecycleDrift.length && <div className="sf-empty">{t('lifecycle.empty.drift')}</div>}
              {lifecycleDrift.map(dr => (
                <div key={dr.feature_name} className="space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-ink break-all">{dr.feature_name} ({dr.symbol})</span>
                    <Tag tone={dr.drift_status === 'STABLE' ? 'up' : dr.drift_status === 'MODERATE_DRIFT' ? 'warn' : 'down'}>
                      {dr.drift_status}
                    </Tag>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-x-4 gap-y-1 text-[12px] text-ink-3">
                    <div>{t('models.lc.ks')}<span className="text-ink tabular-nums">{dr.ks_statistic}</span></div>
                    <div>{t('models.lc.psi')}<span className="text-ink font-semibold tabular-nums">{dr.psi_index}</span></div>
                    <div>{t('models.lc.baselineMean')}<span className="text-ink-2 tabular-nums">{dr.baseline_mean}</span></div>
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* Falsification Knowledge Base */}
          <section className="py-5 border-b border-line max-md:last:border-b-0 md:pr-6 md:[&:nth-last-child(-n+2)]:border-b-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h4 className="sf-subhead">{t('models.lc.kbTitle')}</h4>
              <span className="text-[12px] text-ink-3">{t('models.lc.lessons', { n: lifecycleKnowledge.length })}</span>
            </div>

            <div className="sf-rows mt-3 max-h-64 overflow-y-auto">
              {!lifecycleKnowledge.length && <div className="sf-empty">{t('lifecycle.empty.kb')}</div>}
              {lifecycleKnowledge.map(k => (
                <div key={k.failure_id} className="space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                    <span className="font-semibold text-ink">{k.factor_name}</span>
                    <span className="text-down font-semibold">{k.failure_category}</span>
                  </div>
                  <p className="text-[12px] text-ink-3">{k.rejection_root_cause}</p>
                  <p className="text-[12px] text-ink-2 pt-1">
                    {t('models.lc.rule', { rule: k.lessons_learned })}
                  </p>
                </div>
              ))}
            </div>
          </section>

          {/* AI Experiment Recommendations & Human Approval Gate */}
          <section className="py-5 md:pl-6 md:border-l md:[&:nth-last-child(-n+2)]:border-b-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
              <h4 className="sf-subhead">{t('models.lc.propTitle')}</h4>
              <span className="text-[12px] text-ink-3">{t('models.lc.governed')}</span>
            </div>

            <div className="sf-rows mt-3 max-h-64 overflow-y-auto">
              {!lifecycleRecs.length && <div className="sf-empty">{t('lifecycle.empty.recs')}</div>}
              {lifecycleRecs.map(rec => (
                <div key={rec.recommendation_id} className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                    <span className="font-semibold text-ink break-all">{rec.recommendation_id}</span>
                    <Tag tone={rec.approval_status === 'APPROVED' ? 'up' : 'warn'}>
                      {rec.approval_status}
                    </Tag>
                  </div>

                  <p className="text-[12px] text-ink-2">{rec.proposed_variation}</p>
                  <p className="text-[12px] text-ink-3">{t('models.lc.impact', { impact: rec.expected_improvement })}</p>

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[12px] text-ink-4">
                      {rec.approved_by ? t('models.lc.approvedBy', { by: rec.approved_by }) : t('models.lc.pending')}
                    </span>
                    {rec.approval_status !== 'APPROVED' && (
                      <button
                        onClick={() => handleApproveRecommendation(rec.recommendation_id)}
                        className="sf-btn sf-btn-action sf-btn-sm"
                      >
                        <Check className="w-3 h-3" />
                        <span>{t('models.lc.approve')}</span>
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      </Panel>

      {/* Compute infrastructure console */}
      <ComputeInfraView />
    </div>
  );
};
