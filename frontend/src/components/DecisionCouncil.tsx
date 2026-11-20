import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  Radar,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  XCircle,
} from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { ErrorNotice } from './proposals/shared';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';
import { getRememberedAuthor, jumpGuidedWorkflow, setRememberedAuthor } from '../utils/guidedWorkflow';
import {
  buildGuidedWorkflowFromPrepare,
  coverageTone,
  fetchTargetCouncilOverview,
  fetchTargetSelection,
  formatLagSeconds,
  formatSignedPct,
  formatUsdCompact,
  prepareTargetBacktest,
  riskLevelTone,
  runTargetDiscovery,
  scoreReadoutTone,
  seatScoreTone,
  selectFinalist,
  type DiscoveryMode,
  type TargetCouncilOverview,
  type TargetFinalist,
  type TargetSelectionRun,
} from '../utils/targetCouncil';

const ARCHETYPE_KEYS = new Set([
  'divergence_reversal',
  'trend_breakout',
  'momentum_follow',
  'mean_reversion',
  'generic_strategy',
]);

export const DecisionCouncil: React.FC = () => {
  const { t } = useI18n();

  const [overview, setOverview] = useState<TargetCouncilOverview | null>(null);
  const [activeRun, setActiveRun] = useState<TargetSelectionRun | null>(null);
  const [selectedSymbol, setSelectedSymbol] = useState<string | null>(null);
  const [expandedSeats, setExpandedSeats] = useState<Record<string, boolean>>({});

  // Discovery parameters
  const [mode, setMode] = useState<DiscoveryMode>('deterministic');
  const [scanLimit, setScanLimit] = useState<number>(30);
  const [finalistLimit, setFinalistLimit] = useState<number>(6);
  const [minVolM, setMinVolM] = useState<number>(15);

  // Backtest handoff state
  const [createHypothesis, setCreateHypothesis] = useState<boolean>(true);
  const [author, setAuthor] = useState<string>(() => getRememberedAuthor());

  // Loading / errors / feedback
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isScanning, setIsScanning] = useState<boolean>(false);
  const [isPreparing, setIsPreparing] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [handoffNotice, setHandoffNotice] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const data = await fetchTargetCouncilOverview();
      setOverview(data);
      const defs = data.form_defaults.defaults;
      setMode(defs.mode);
      setScanLimit(defs.scan_limit);
      setFinalistLimit(defs.finalist_limit);
      setMinVolM(Math.max(1, Math.round(defs.min_quote_vol_24h / 1_000_000)));
      setActiveRun(prev => {
        if (prev && data.runs.some(r => r.selection_id === prev.selection_id)) {
          return data.runs.find(r => r.selection_id === prev.selection_id) ?? data.latest;
        }
        return data.latest;
      });
    } catch (err) {
      setErrorMsg(t('council.errorLoad', { msg: err instanceof Error ? err.message : String(err) }));
    } finally {
      setIsLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  const finalist: TargetFinalist | null = useMemo(
    () => selectFinalist(activeRun, selectedSymbol),
    [activeRun, selectedSymbol],
  );

  const llmAvailable = overview?.form_defaults.environment.llm_available ?? false;
  const env = overview?.form_defaults.environment;

  const handleSelectRun = async (selectionId: string) => {
    setErrorMsg(null);
    setHandoffNotice(null);
    setSelectedSymbol(null);
    const cached = overview?.runs.find(r => r.selection_id === selectionId);
    if (cached) {
      setActiveRun(cached);
      return;
    }
    try {
      const detail = await fetchTargetSelection(selectionId);
      setActiveRun(detail);
    } catch (err) {
      setErrorMsg(t('council.errorLoad', { msg: err instanceof Error ? err.message : String(err) }));
    }
  };

  const handleRunDiscovery = async () => {
    setIsScanning(true);
    setErrorMsg(null);
    setHandoffNotice(null);
    try {
      const run = await runTargetDiscovery({
        mode: llmAvailable ? mode : 'deterministic',
        scan_limit: Math.max(5, Math.min(60, scanLimit)),
        finalist_limit: Math.max(1, Math.min(8, finalistLimit)),
        min_quote_vol_24h: Math.max(0, minVolM) * 1_000_000,
        max_spread_bps: overview?.form_defaults.defaults.max_spread_bps ?? 15,
        min_top10_depth_usdt: overview?.form_defaults.defaults.min_top10_depth_usdt ?? 25_000,
      });
      setActiveRun(run);
      setSelectedSymbol(null);
      setExpandedSeats({});
      setOverview(prev =>
        prev
          ? { ...prev, runs: [run, ...prev.runs.filter(r => r.selection_id !== run.selection_id)], latest: run }
          : prev,
      );
    } catch (err) {
      setErrorMsg(t('council.errorRun', { msg: err instanceof Error ? err.message : String(err) }));
    } finally {
      setIsScanning(false);
    }
  };

  const handlePrepareBacktest = async (targetSymbol?: string) => {
    if (!activeRun || !finalist) return;
    const sym = targetSymbol ?? finalist.symbol;
    const cleanAuthor = author.trim();
    if (createHypothesis && !cleanAuthor) {
      setErrorMsg(t('council.errorHandoff', { msg: t('council.authorPlaceholder') }));
      return;
    }
    if (cleanAuthor) {
      setRememberedAuthor(cleanAuthor);
    }

    setIsPreparing(true);
    setErrorMsg(null);
    setHandoffNotice(null);
    try {
      const resp = await prepareTargetBacktest(activeRun.selection_id, {
        symbol: sym,
        hydrate: true,
        create_hypothesis: createHypothesis,
        author: cleanAuthor,
      });
      const guided = buildGuidedWorkflowFromPrepare(resp, activeRun);
      const dl = resp.hydration?.downloaded ?? { monthly_vision: 0, daily_vision: 0, daily_rest: 0 };
      setHandoffNotice(
        t('council.handoffDone', {
          symbol: resp.symbol,
          m: dl.monthly_vision,
          d: dl.daily_vision,
          r: dl.daily_rest,
        }),
      );
      jumpGuidedWorkflow(guided, '#/models/backtests');
    } catch (err) {
      setErrorMsg(t('council.errorHandoff', { msg: err instanceof Error ? err.message : String(err) }));
    } finally {
      setIsPreparing(false);
    }
  };

  const archetypeLabel = (arch: string | null | undefined): string => {
    if (!arch) return '--';
    return ARCHETYPE_KEYS.has(arch) ? t(`council.archetypes.${arch}` as MessageKey) : arch;
  };

  const statusText = activeRun
    ? t(`council.status.${activeRun.winner_status}` as MessageKey)
    : '--';

  const shortSha = (sha: string | undefined) => (sha ? sha.slice(0, 10) : '--');
  const formatTsShort = (iso: string | null | undefined) => (iso ? iso.replace('T', ' ').slice(0, 19) : '--');

  return (
    <div className="space-y-6">
      {/* Header + Readout Rail */}
      <ScreenHead
        title={t('council.title')}
        lede={t('council.subtitle')}
        badge={
          activeRun ? (
            <Tag tone={activeRun.winner ? 'tide' : 'warn'}>{activeRun.selection_id}</Tag>
          ) : null
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label={t('council.runSelector')}
              value={activeRun?.selection_id ?? ''}
              onChange={e => e.target.value && void handleSelectRun(e.target.value)}
              className="sf-field text-xs min-w-[200px]"
              disabled={!overview || overview.runs.length === 0}
            >
              {(!overview || overview.runs.length === 0) && (
                <option value="">{t('council.noRunsYet')}</option>
              )}
              {overview?.runs.map(r => (
                <option key={r.selection_id} value={r.selection_id}>
                  {`${r.selection_id} · ${r.winner_symbol ?? r.winner_status} · ${formatTsShort(r.created_at_utc)}`}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => void loadOverview()}
              disabled={isLoading || isScanning}
              className="sf-btn sf-btn-quiet sf-btn-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('council.refreshBtn')}</span>
            </button>

            <button
              type="button"
              onClick={() => void handleRunDiscovery()}
              disabled={isScanning}
              className="sf-btn sf-btn-primary sf-btn-sm"
            >
              <Radar className={`w-3.5 h-3.5 ${isScanning ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{isScanning ? t('council.scanningBtn') : t('council.scanBtn')}</span>
            </button>
          </div>
        }
      >
        <Readout label={t('council.title')}>
          <ReadoutItem
            lead
            label={t('council.kpi.winner')}
            value={
              activeRun?.winner
                ? `${activeRun.winner.symbol} (${activeRun.winner.composite_score.toFixed(1)})`
                : activeRun
                  ? '--'
                  : '--'
            }
            tone={scoreReadoutTone(activeRun?.winner?.composite_score, activeRun?.winner?.risk_veto)}
            note={t('council.kpi.scoreNote', { status: statusText })}
          />
          <ReadoutItem
            label={t('council.kpi.universe')}
            value={
              activeRun
                ? t('council.kpi.universeVal', {
                    total: activeRun.universe_stats.total_fapi_perps,
                    scanned: activeRun.universe_stats.scanned_hotspots,
                    finalists: activeRun.universe_stats.finalists_count,
                  })
                : '--'
            }
            note={
              activeRun
                ? t('council.kpi.universeNote', { rejected: activeRun.universe_stats.rejected_count })
                : undefined
            }
          />
          <ReadoutItem
            label={t('council.kpi.risk')}
            value={
              finalist ? t(`council.riskLevel.${finalist.risk_level}` as MessageKey) : '--'
            }
            tone={
              finalist?.risk_level === 'CRITICAL' || finalist?.risk_level === 'HIGH'
                ? 'down'
                : finalist?.risk_level === 'LOW'
                  ? 'up'
                  : 'warn'
            }
          />
          <ReadoutItem
            label={t('council.kpi.completeness')}
            value={finalist ? `${Math.round(finalist.evidence_completeness * 100)}%` : '--'}
            tone="tide"
            note={
              finalist
                ? t('council.kpi.completenessNote', {
                    avail: finalist.available_seats_count,
                    total: finalist.total_seats_count,
                  })
                : undefined
            }
          />
          <ReadoutItem
            label={t('council.kpi.evalMode')}
            value={
              activeRun
                ? activeRun.actual_mode === 'dual_llm'
                  ? t('council.kpi.modeDual', { model: activeRun.llm_model ?? 'LLM' })
                  : t('council.kpi.modeDet')
                : mode === 'dual_llm' && llmAvailable
                  ? t('council.kpi.modeDual', { model: 'LLM' })
                  : t('council.kpi.modeDet')
            }
            tone="sim"
          />
        </Readout>
      </ScreenHead>

      {/* Strict Governance Boundary Banner */}
      <div className="sf-notice" data-tone="warn">
        <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
        <span className="min-w-0 break-words">
          {t('council.governanceBanner')}
        </span>
      </div>

      {errorMsg && <ErrorNotice>{errorMsg}</ErrorNotice>}

      {handoffNotice && (
        <div className="sf-notice" data-tone="up">
          <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
          <span className="min-w-0 break-words">{handoffNotice}</span>
        </div>
      )}

      {/* Discovery Controls & Source Health Strip */}
      <Panel title={t('council.controlsTitle')}>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <label className="block">
            <span className="block text-[12px] text-ink-3 mb-1">{t('council.modeLabel')}</span>
            <select
              value={llmAvailable ? mode : 'deterministic'}
              onChange={e => setMode(e.target.value as DiscoveryMode)}
              className="sf-field w-full text-xs"
            >
              <option value="deterministic">{t('council.modeDeterministic')}</option>
              <option value="dual_llm" disabled={!llmAvailable}>
                {llmAvailable ? t('council.modeDualLlm') : t('council.modeLlmUnavailable')}
              </option>
            </select>
          </label>

          <label className="block">
            <span className="block text-[12px] text-ink-3 mb-1">{t('council.scanLimitLabel')}</span>
            <input
              type="number"
              min={5}
              max={60}
              value={scanLimit}
              onChange={e => setScanLimit(Number(e.target.value) || 30)}
              className="sf-field w-full text-xs tabular-nums"
            />
          </label>

          <label className="block">
            <span className="block text-[12px] text-ink-3 mb-1">{t('council.finalistLimitLabel')}</span>
            <input
              type="number"
              min={1}
              max={8}
              value={finalistLimit}
              onChange={e => setFinalistLimit(Number(e.target.value) || 6)}
              className="sf-field w-full text-xs tabular-nums"
            />
          </label>

          <label className="block">
            <span className="block text-[12px] text-ink-3 mb-1">{t('council.minVolLabel')}</span>
            <input
              type="number"
              min={0}
              step={5}
              value={minVolM}
              onChange={e => setMinVolM(Number(e.target.value) || 0)}
              className="sf-field w-full text-xs tabular-nums"
            />
          </label>
        </div>

        {env && (
          <div className="mt-4 pt-3 border-t border-hair flex flex-wrap items-center gap-2 text-xs text-ink-3">
            <span className="font-medium text-ink-2">{t('council.sourcesTitle')}</span>
            <Tag tone={env.llm_available ? 'up' : 'neutral'}>
              {t('council.srcLlm')}: {env.llm_available ? t('council.srcReady') : t('council.srcMissing')}
            </Tag>
            <Tag tone={env.coinalyze_configured ? 'up' : 'neutral'}>
              {t('council.srcCoinalyze')}: {env.coinalyze_configured ? t('council.srcReady') : t('council.srcMissing')}
            </Tag>
            <Tag tone={env.hyperliquid.available && env.hyperliquid.snapshots > 0 ? 'up' : 'neutral'}>
              {t('council.srcHyperliquid', { n: env.hyperliquid.snapshots })}
            </Tag>
            <Tag tone={env.announcements_db ? 'up' : 'neutral'}>
              {t('council.srcAnnouncements')}: {env.announcements_db ? t('council.srcReady') : t('council.srcMissing')}
            </Tag>
            <Tag tone={env.news_archive_db || env.free_sources_db ? 'up' : 'neutral'}>
              {t('council.srcNews')}: {env.news_archive_db || env.free_sources_db ? t('council.srcReady') : t('council.srcMissing')}
            </Tag>
          </div>
        )}
      </Panel>

      {!activeRun && !isLoading && (
        <Panel>
          <p className="sf-empty">{t('council.emptyState')}</p>
        </Panel>
      )}

      {/* Selected Candidate Verdict & Handoff Panel */}
      {activeRun && finalist && (
        <Panel
          title={t('council.verdictTitle', { symbol: finalist.symbol })}
          meta={t('council.verdictMeta', {
            id: activeRun.selection_id,
            asOf: formatTsShort(activeRun.as_of_utc),
            sha: shortSha(finalist.evidence_bundle_sha256),
          })}
          badge={
            <div className="flex flex-wrap items-center gap-1.5">
              <Tag tone="tide">{t('council.rankBadge', { n: finalist.rank })}</Tag>
              {finalist.risk_veto ? (
                <Tag tone="down">{t('council.vetoBadge')}</Tag>
              ) : activeRun.winner_symbol === finalist.symbol ? (
                <Tag tone="up">{t('council.winnerBadge')}</Tag>
              ) : (
                <Tag tone="neutral">{t('council.runnerUpBadge')}</Tag>
              )}
              <Tag tone={riskLevelTone(finalist.risk_level)}>
                {t(`council.riskLevel.${finalist.risk_level}` as MessageKey)}
              </Tag>
              {finalist.hype_cap_applied && (
                <Tag tone="warn">{t('council.hypeCapBadge')}</Tag>
              )}
            </div>
          }
        >
          <div className="space-y-5">
            {/* Archetype + 1m Coverage summary strip */}
            <div className="sf-well flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-3 text-xs">
                <span className="text-ink-3">{t('council.archetypeLabel')}:</span>
                <span className="font-semibold text-ink">
                  {t('council.archetypeVal', {
                    arch: archetypeLabel(finalist.recommended_archetype),
                    exec: finalist.suggested_exec_tf,
                    htf: finalist.suggested_htf,
                  })}
                </span>
              </div>
              <div className="flex items-center gap-2 text-xs">
                <Database className="w-3.5 h-3.5 text-ink-3" aria-hidden="true" />
                <span className={finalist.minute_coverage.needs_hydration ? 'text-warn font-medium' : 'text-up font-medium'}>
                  {finalist.minute_coverage.needs_hydration
                    ? t('council.minuteNeedsHydration', { rows: finalist.minute_coverage.rows.toLocaleString() })
                    : t('council.minuteReady', {
                        rows: finalist.minute_coverage.rows.toLocaleString(),
                        first: finalist.minute_coverage.first ?? '--',
                        last: finalist.minute_coverage.last ?? '--',
                      })}
                </span>
              </div>
            </div>

            {/* Conflict arbitration alerts */}
            {finalist.conflict_notes.length > 0 && (
              <div className="border-l-2 border-warn pl-3 py-1 space-y-1">
                <div className="text-xs font-semibold text-warn flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>{t('council.conflictTitle')}</span>
                </div>
                <ul className="space-y-0.5 text-xs text-ink-2">
                  {finalist.conflict_notes.map((note, idx) => (
                    <li key={idx}>• {note}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Support vs Objection + Risks */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div>
                <h4 className="sf-subhead text-up">{t('council.supportHead')}</h4>
                <ul className="mt-2 space-y-1.5 text-xs text-ink-2">
                  {finalist.support_summary.map((item, idx) => (
                    <li key={idx} className="flex items-start gap-1.5">
                      <CheckCircle2 className="w-3.5 h-3.5 text-up shrink-0 mt-0.5" aria-hidden="true" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <h4 className="sf-subhead text-warn">{t('council.objectionHead')}</h4>
                {finalist.objection_summary.length === 0 ? (
                  <p className="mt-2 text-xs text-ink-4">{t('council.noObjections')}</p>
                ) : (
                  <ul className="mt-2 space-y-1.5 text-xs text-ink-2">
                    {finalist.objection_summary.map((item, idx) => (
                      <li key={idx} className="flex items-start gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5 text-warn shrink-0 mt-0.5" aria-hidden="true" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <h4 className="sf-subhead text-down">{t('council.riskHead')}</h4>
                {finalist.risks.length === 0 ? (
                  <p className="mt-2 text-xs text-ink-4">{t('council.noRisks')}</p>
                ) : (
                  <ul className="mt-2 space-y-1.5 text-xs text-ink-2">
                    {finalist.risks.map((item, idx) => (
                      <li key={idx} className="flex items-start gap-1.5">
                        <XCircle className="w-3.5 h-3.5 text-down shrink-0 mt-0.5" aria-hidden="true" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            {/* Handoff Bar to Multi-Timeframe Intraday Strategy Backtest */}
            <div className="pt-4 border-t border-hair space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-1 max-w-2xl">
                  <div className="text-sm font-semibold text-ink">{t('council.handoffTitle')}</div>
                  <p className="text-xs text-ink-3">{t('council.handoffDesc')}</p>
                  <p className="text-[12px] text-warn">{t('council.biasNotice', { msg: activeRun.selection_bias_warning })}</p>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  <label className="flex items-center gap-1.5 text-xs text-ink-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={createHypothesis}
                      onChange={e => setCreateHypothesis(e.target.checked)}
                    />
                    <span>{t('council.createHypLabel')}</span>
                  </label>

                  {createHypothesis && (
                    <input
                      type="text"
                      value={author}
                      onChange={e => setAuthor(e.target.value)}
                      placeholder={t('council.authorPlaceholder')}
                      aria-label={t('council.authorLabel')}
                      className="sf-field text-xs w-32"
                    />
                  )}

                  <button
                    type="button"
                    disabled={isPreparing}
                    onClick={() => void handlePrepareBacktest(finalist.symbol)}
                    className="sf-btn sf-btn-primary"
                  >
                    <Sparkles className={`w-4 h-4 ${isPreparing ? 'animate-spin' : ''}`} aria-hidden="true" />
                    <span>{isPreparing ? t('council.hydratingBtn') : t('council.handoffBtn')}</span>
                    <ArrowRight className="w-4 h-4" aria-hidden="true" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </Panel>
      )}

      {/* 6-Seat Blind Critique Cards */}
      {finalist && (
        <Panel
          title={t('council.seatsTitle', { symbol: finalist.symbol })}
          meta={t('council.seatsMeta')}
        >
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {finalist.seats.map(seat => {
              const expandedKey = `${finalist.symbol}:${seat.seat_id}`;
              const isOpen = Boolean(expandedSeats[expandedKey]);
              const citedSet = new Set(seat.cited_evidence_ids);
              const citedItems = finalist.evidence_items.filter(ev => citedSet.has(ev.evidence_id));

              return (
                <div key={seat.seat_id} className="sf-well flex flex-col justify-between gap-3">
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="font-semibold text-sm text-ink">{seat.name}</div>
                        <div className="text-[12px] text-ink-4 font-code">{seat.seat_id}</div>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Tag tone={coverageTone(seat.coverage)}>
                          {t(`council.coverage.${seat.coverage}` as MessageKey)}
                        </Tag>
                        <Tag tone={seatScoreTone(seat.score, seat.veto, seat.coverage)}>
                          {seat.score !== null ? seat.score.toFixed(1) : t('council.seatScoreNa')}
                        </Tag>
                      </div>
                    </div>

                    <dl className="grid grid-cols-3 gap-2 text-[12px]">
                      <div>
                        <dt className="text-ink-4">{t('council.seatWeightLabel')}</dt>
                        <dd className="font-semibold text-ink-2 tabular-nums">
                          {(seat.effective_weight * 100).toFixed(0)}% / {(seat.base_weight * 100).toFixed(0)}%
                        </dd>
                      </div>
                      <div>
                        <dt className="text-ink-4">{t('council.seatConfLabel')}</dt>
                        <dd className="font-semibold text-ink-2 tabular-nums">
                          {Math.round(seat.confidence * 100)}%
                        </dd>
                      </div>
                      <div>
                        <dt className="text-ink-4">{t('council.kpi.evalMode')}</dt>
                        <dd className="font-medium text-sim">
                          {seat.method === 'deterministic+llm'
                            ? t('council.seatMethodLlm')
                            : t('council.seatMethodDet')}
                        </dd>
                      </div>
                    </dl>

                    <p className="text-xs text-ink-2 leading-relaxed">{seat.rationale}</p>

                    {seat.fallback_note && (
                      <p className="text-[12px] text-warn break-words">{seat.fallback_note}</p>
                    )}

                    {seat.risks.length > 0 && (
                      <ul className="space-y-1 text-[12px] text-down">
                        {seat.risks.slice(0, 2).map((r, rIdx) => (
                          <li key={rIdx}>• {r}</li>
                        ))}
                      </ul>
                    )}
                  </div>

                  {citedItems.length > 0 && (
                    <div className="pt-2 border-t border-hair">
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedSeats(prev => ({ ...prev, [expandedKey]: !prev[expandedKey] }))
                        }
                        aria-expanded={isOpen}
                        className="sf-btn sf-btn-quiet sf-btn-sm w-full justify-between"
                      >
                        <span>{t('council.seatEvidenceToggle', { n: citedItems.length })}</span>
                        {isOpen ? (
                          <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" />
                        ) : (
                          <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
                        )}
                      </button>

                      {isOpen && (
                        <ul className="mt-2 space-y-1.5 text-[12px]">
                          {citedItems.map(ev => (
                            <li key={ev.evidence_id} className="text-ink-2 break-words">
                              <span className="font-code text-tide mr-1.5">[{ev.evidence_id}]</span>
                              <span className="font-medium text-ink">{ev.label}: </span>
                              <span>{ev.summary}</span>
                              <span className="text-ink-4 ml-1">({ev.source})</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </Panel>
      )}

      {/* Finalist Ranking Table */}
      {activeRun && activeRun.finalists.length > 0 && (
        <Panel
          title={t('council.finalistsTitle', { n: activeRun.finalists.length })}
          meta={t('council.finalistsMeta')}
        >
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>{t('council.colSymbol')}</th>
                  <th className="num">{t('council.colPriceVol')}</th>
                  <th className="num">{t('council.colQuoteVol')}</th>
                  <th className="num">{t('council.colComposite')}</th>
                  <th className="num">{t('council.colComp')}</th>
                  <th>{t('council.colRisk')}</th>
                  <th>{t('council.colArch')}</th>
                  <th>{t('council.colAction')}</th>
                </tr>
              </thead>
              <tbody>
                {activeRun.finalists.map(row => {
                  const isCurrent = finalist?.symbol === row.symbol;
                  const chg = row.price_change_pct_24h;
                  return (
                    <tr
                      key={row.symbol}
                      className={`cursor-pointer ${isCurrent ? 'bg-tide/5' : ''}`}
                      onClick={() => setSelectedSymbol(row.symbol)}
                    >
                      <td className="tabular-nums font-semibold">{row.rank}</td>
                      <td className="font-semibold text-ink">
                        <div className="flex items-center gap-1.5">
                          <span>{row.symbol}</span>
                          {isCurrent && <Tag tone="tide">{t('council.activeRowBadge')}</Tag>}
                        </div>
                      </td>
                      <td className="num tabular-nums">
                        <span className="text-ink">${row.last_price ?? '--'}</span>{' '}
                        <span className={chg != null && chg >= 0 ? 'text-up' : 'text-down'}>
                          ({formatSignedPct(chg)})
                        </span>
                      </td>
                      <td className="num tabular-nums text-ink-2">{formatUsdCompact(row.quote_volume_24h)}</td>
                      <td className="num tabular-nums font-semibold">
                        <Tag tone={seatScoreTone(row.composite_score, row.risk_veto, 'FULL')}>
                          {row.composite_score.toFixed(1)}
                        </Tag>
                      </td>
                      <td className="num tabular-nums text-ink-2">
                        {Math.round(row.evidence_completeness * 100)}%
                      </td>
                      <td>
                        <Tag tone={riskLevelTone(row.risk_level)}>
                          {t(`council.riskLevel.${row.risk_level}` as MessageKey)}
                        </Tag>
                      </td>
                      <td className="text-xs text-ink-2">{archetypeLabel(row.recommended_archetype)}</td>
                      <td>
                        <div className="flex items-center gap-1.5" onClick={e => e.stopPropagation()}>
                          <button
                            type="button"
                            onClick={() => setSelectedSymbol(row.symbol)}
                            className="sf-btn sf-btn-quiet sf-btn-sm"
                          >
                            {t('council.inspectBtn')}
                          </button>
                          <button
                            type="button"
                            disabled={isPreparing}
                            onClick={() => void handlePrepareBacktest(row.symbol)}
                            className="sf-btn sf-btn-primary sf-btn-sm"
                          >
                            <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {/* Stage-2 Hard Gate Rejection Ledger */}
      {activeRun && (
        <Panel
          title={t('council.rejectedTitle', { n: activeRun.rejected.length })}
          meta={t('council.rejectedMeta')}
        >
          {activeRun.rejected.length === 0 ? (
            <p className="sf-empty">{t('council.noRejected')}</p>
          ) : (
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('council.colSymbol')}</th>
                    <th className="num">{t('council.colQuoteVol')}</th>
                    <th>{t('council.colRejCodes')}</th>
                    <th>{t('council.colRejReasons')}</th>
                  </tr>
                </thead>
                <tbody>
                  {activeRun.rejected.map(rej => (
                    <tr key={rej.symbol}>
                      <td className="font-semibold text-ink">{rej.symbol}</td>
                      <td className="num tabular-nums text-ink-3">{formatUsdCompact(rej.quote_volume_24h)}</td>
                      <td>
                        <div className="flex flex-wrap gap-1">
                          {rej.rejection_codes.map(code => (
                            <Tag key={code} tone={code === 'RANK_CUTOFF' ? 'neutral' : 'down'}>
                              {code}
                            </Tag>
                          ))}
                        </div>
                      </td>
                      <td className="text-xs text-ink-2">{rej.rejection_reasons.join('; ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      )}

      {/* Provenance & Evidence Audit Table */}
      {finalist && (
        <Panel
          title={t('council.provenanceTitle', { symbol: finalist.symbol })}
          meta={t('council.provenanceMeta', { sha: finalist.evidence_bundle_sha256 })}
        >
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('council.colSource')}</th>
                  <th>{t('council.colDomain')}</th>
                  <th>{t('council.colCov')}</th>
                  <th>{t('council.colFetchedAt')}</th>
                  <th className="num">{t('council.colLag')}</th>
                  <th>{t('council.colDetail')}</th>
                </tr>
              </thead>
              <tbody>
                {finalist.provenance.map(row => (
                  <tr key={`${row.source}:${row.domain}`}>
                    <td className="font-code text-xs text-ink">{row.source}</td>
                    <td className="text-xs text-ink-3">{row.domain}</td>
                    <td>
                      <Tag tone={coverageTone(row.coverage)}>
                        {t(`council.coverage.${row.coverage}` as MessageKey)}
                      </Tag>
                    </td>
                    <td className="font-code text-xs text-ink-3">{formatTsShort(row.fetched_at_utc)}</td>
                    <td className="num tabular-nums text-xs text-ink-3">{formatLagSeconds(row.lag_sec)}</td>
                    <td className="text-xs text-ink-2">{row.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
};
