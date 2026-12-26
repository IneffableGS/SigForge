import React, { useEffect, useState } from 'react';
import { Activity, ArrowRight, ChevronDown, Layers, RefreshCw, ShieldAlert } from 'lucide-react';

import {
  WorkbenchApiError,
  fetchWorkbenchCatalog,
  fetchWorkbenchRuns,
  type StrategyCardMeta,
  type WorkbenchCatalogResponse,
  type WorkbenchRunItem,
} from '../../../api/csMaptWorkbench';
import { useI18n } from '../../../i18n';
import { Panel, ScreenHead } from '../../ui/Panel';
import { Readout, ReadoutItem } from '../../ui/Readout';
import { Tag } from '../../ui/Tag';
import {
  HUB_DISPLAY_SPECS,
  computeTrialBudget,
  formatDataOriginBadge,
  formatDataStatusLabel,
  formatModeLabel,
  formatRunStatusTag,
  resolveDataOrigin,
  sortRecentRuns,
} from './csMaptDomainMeta';

function buildInitialCards(t: ReturnType<typeof useI18n>['t']): StrategyCardMeta[] {
  return [
    {
      strategy_id: 'divergence_reversal',
      kind: 'intraday_spec',
      category: 'RETAINED_INTRADAY',
      name_zh: t('csMaptWorkbench.hub.cardDivTitle'),
      name_en: t('csMaptWorkbench.hub.cardDivTitle'),
      subtitle_zh: t('csMaptWorkbench.hub.cardDivSub'),
      subtitle_en: t('csMaptWorkbench.hub.cardDivSub'),
      route: '#/models/backtests/divergence_reversal',
      supported_modes: ['INTRADAY_EXPLORATORY'],
      default_mode: 'INTRADAY_EXPLORATORY',
      data_status: 'STATUS_UNVERIFIED_OFFLINE',
      counts: { drafts: 0, records: 0, done: 0 },
      authorizes_orders: false,
      live_eligible: false,
    },
    {
      strategy_id: 'CS-MAPT-CS',
      kind: 'cs_mapt_cs',
      category: 'CS_MAPT_WORKBENCH',
      name_zh: t('csMaptWorkbench.hub.cardCsTitle'),
      name_en: t('csMaptWorkbench.hub.cardCsTitle'),
      subtitle_zh: t('csMaptWorkbench.hub.cardCsSub'),
      subtitle_en: t('csMaptWorkbench.hub.cardCsSub'),
      route: '#/models/backtests/CS-MAPT-CS',
      supported_modes: ['L1', 'L2', 'L3'],
      default_mode: 'L2',
      data_status: 'STATUS_UNVERIFIED_OFFLINE',
      parameter_stats: { total: 34, editable: 32, data_blocked: 0, governance_locked: 2, consumed_editable: 32 },
      counts: { drafts: 0, records: 0, done: 0 },
      authorizes_orders: false,
      live_eligible: false,
    },
    {
      strategy_id: 'CS-MAPT-INTRA',
      kind: 'cs_mapt_intra',
      category: 'CS_MAPT_WORKBENCH',
      name_zh: t('csMaptWorkbench.hub.cardIntraTitle'),
      name_en: t('csMaptWorkbench.hub.cardIntraTitle'),
      subtitle_zh: t('csMaptWorkbench.hub.cardIntraSub'),
      subtitle_en: t('csMaptWorkbench.hub.cardIntraSub'),
      route: '#/models/backtests/CS-MAPT-INTRA',
      supported_modes: ['L2', 'L3'],
      default_mode: 'L2',
      data_status: 'STATUS_UNVERIFIED_OFFLINE',
      parameter_stats: { total: 35, editable: 33, data_blocked: 0, governance_locked: 2, consumed_editable: 33 },
      counts: { drafts: 0, records: 0, done: 0 },
      authorizes_orders: false,
      live_eligible: false,
    },
    {
      strategy_id: 'CS-MAPT-EVT',
      kind: 'cs_mapt_evt',
      category: 'CS_MAPT_WORKBENCH',
      name_zh: t('csMaptWorkbench.hub.cardEvtTitle'),
      name_en: t('csMaptWorkbench.hub.cardEvtTitle'),
      subtitle_zh: t('csMaptWorkbench.hub.cardEvtSub'),
      subtitle_en: t('csMaptWorkbench.hub.cardEvtSub'),
      route: '#/models/backtests/CS-MAPT-EVT',
      supported_modes: ['L1_RISK_CALIBRATION', 'L2', 'L3'],
      default_mode: 'L1_RISK_CALIBRATION',
      data_status: 'STATUS_UNVERIFIED_OFFLINE',
      parameter_stats: { total: 40, editable: 36, data_blocked: 1, governance_locked: 3, consumed_editable: 36 },
      counts: { drafts: 0, records: 0, done: 0 },
      authorizes_orders: false,
      live_eligible: false,
    },
  ];
}

export const CsMaptStrategyHub: React.FC<{
  onSelectStrategy: (strategyId: string) => void;
  onOpenClassicToolbox: () => void;
  initialCatalog?: WorkbenchCatalogResponse | null;
}> = ({ onSelectStrategy, onOpenClassicToolbox, initialCatalog = null }) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';
  const [catalog, setCatalog] = useState<WorkbenchCatalogResponse | null>(initialCatalog);
  const [recentRuns, setRecentRuns] = useState<WorkbenchRunItem[]>([]);
  const [hoveredNode, setHoveredNode] = useState<string | null>(null);
  const [hideSynthetic, setHideSynthetic] = useState<boolean>(false);
  const [errorInfo, setErrorInfo] = useState<{ status: number; code: string; message: string } | null>(null);
  const [loading, setLoading] = useState<boolean>(false);

  const loadAll = async (signal?: AbortSignal) => {
    setLoading(true);
    setErrorInfo(null);
    try {
      const cat = await fetchWorkbenchCatalog(signal);
      if (signal?.aborted) return;
      setCatalog(cat);
      try {
        const runs = await fetchWorkbenchRuns();
        if (!signal?.aborted) {
          setRecentRuns(sortRecentRuns(runs.items).slice(0, 12));
        }
      } catch {
        // optional degradation
      }
    } catch (err) {
      if (signal?.aborted) return;
      if (err instanceof WorkbenchApiError) {
        setErrorInfo({ status: err.status, code: err.code, message: err.message });
      } else {
        setErrorInfo({
          status: 0,
          code: 'NETWORK_UNAVAILABLE',
          message: err instanceof Error ? err.message : String(err),
        });
      }
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    const ctrl = new AbortController();
    void loadAll(ctrl.signal);
    return () => ctrl.abort();
  }, []);

  const auth = catalog?.authorization;
  const budget = computeTrialBudget(auth);
  const cards = catalog?.strategies ?? buildInitialCards(t);
  const cardById = new Map(cards.map(c => [c.strategy_id, c]));
  const signedBindings = catalog?.global_readiness?.formal_bindings_signed;
  const totalBindings = catalog?.global_readiness?.formal_bindings_total;
  const missingBindings =
    typeof signedBindings === 'number' && typeof totalBindings === 'number'
      ? Math.max(0, totalBindings - signedBindings)
      : null;
  const activeRun = catalog?.active_run as Record<string, unknown> | null | undefined;
  const fmtInt = (v: number | null) => (v === null ? '--' : String(v));

  const syntheticRunsCount = recentRuns.filter(r => resolveDataOrigin(r) === 'SYNTHETIC_ENGINEERING').length;
  const visibleRuns = hideSynthetic
    ? recentRuns.filter(r => resolveDataOrigin(r) !== 'SYNTHETIC_ENGINEERING')
    : recentRuns;

  const hoveredCard = hoveredNode ? cardById.get(hoveredNode) : null;
  const hoveredSpec = hoveredNode ? HUB_DISPLAY_SPECS[hoveredNode] : null;

  return (
    <div className="space-y-4">
      <ScreenHead
        title={t('csMaptWorkbench.hub.title')}
        lede={t('csMaptWorkbench.hub.lede')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Tag tone="sim">{t('csMaptWorkbench.hub.researchOnlyBadge')}</Tag>
            <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={onOpenClassicToolbox}>
              <Layers className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('csMaptWorkbench.hub.classicToolbox')}</span>
            </button>
            <button
              type="button"
              className="sf-btn sf-btn-ghost sf-btn-sm"
              onClick={() => void loadAll()}
              disabled={loading}
              aria-label="Refresh hub"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            </button>
          </div>
        }
      >
        {errorInfo && (
          <div className="sf-notice" data-tone="down" role="alert" data-testid="hub-api-error">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="space-y-1 text-[12.5px]">
              <div className="font-medium text-ink">
                {errorInfo.status === 404
                  ? t('csMaptWorkbench.hub.err404')
                  : errorInfo.status === 503
                    ? t('csMaptWorkbench.hub.err503')
                    : t('csMaptWorkbench.hub.errNet', { code: errorInfo.code })}
              </div>
              <p className="text-ink-2">{t('csMaptWorkbench.hub.errDegradeHint')}</p>
              <details className="text-[11.5px] text-ink-3">
                <summary className="cursor-pointer hover:text-ink">{t('csMaptWorkbench.hub.techDiagToggle')}</summary>
                <div className="mt-1 font-code">
                  HTTP {errorInfo.status || 'NETWORK'} · {errorInfo.code} · {errorInfo.message}
                </div>
              </details>
            </div>
          </div>
        )}

        {budget.budgetFrozen && (
          <div className="sf-notice" data-tone="down" role="status" data-testid="hub-budget-frozen-banner">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="space-y-1 text-[12.5px]">
              <div className="font-semibold text-down">
                {t('csMaptWorkbench.hub.frozenBannerTitle')}
              </div>
              <p className="text-ink-2">
                {t('csMaptWorkbench.hub.frozenBannerBody', {
                  contract: budget.contractStatus,
                  used: fmtInt(budget.cumulativeUsedTrials),
                  planned: fmtInt(budget.plannedCap),
                  book: fmtInt(budget.bookRemainingTrials),
                })}
              </p>
              {budget.budgetFreeze && (
                <div className="font-code text-[11px] text-ink-3">
                  {t('csMaptWorkbench.hub.frozenReasonMeta', {
                    reason: budget.budgetFreeze.reason_code,
                    path: budget.budgetFreeze.path ?? '--',
                  })}
                </div>
              )}
            </div>
          </div>
        )}

        <Readout label={t('csMaptWorkbench.hub.title')}>
          <ReadoutItem
            lead
            label={t('csMaptWorkbench.hub.railStrategies')}
            value={String(cards.length)}
            note={t('csMaptWorkbench.hub.railStrategiesNote')}
          />
          <ReadoutItem
            label={t('csMaptWorkbench.hub.railAuth')}
            value={budget.authAvailable ? (isEn ? budget.statusLabelEn : budget.statusLabelZh) : '--'}
            tone={budget.authAvailable ? (budget.statusTone !== 'neutral' ? budget.statusTone : undefined) : 'warn'}
            note={
              budget.authAvailable
                ? auth?.owner
                  ? t('csMaptWorkbench.hub.railContractNote', {
                      contract: budget.contractStatus,
                      owner: auth.owner,
                    })
                  : t('csMaptWorkbench.hub.railAuthUnsignedNote')
                : t('csMaptWorkbench.hub.railBudgetUnavailable')
            }
          />
          <ReadoutItem
            label={t('csMaptWorkbench.hub.railBudget')}
            value={fmtInt(budget.effectiveAvailableTrials)}
            tone={
              !budget.authAvailable
                ? 'warn'
                : budget.budgetFrozen
                  ? 'down'
                  : (budget.effectiveAvailableTrials ?? 0) > 0
                    ? undefined
                    : 'warn'
            }
            note={
              budget.authAvailable
                ? t('csMaptWorkbench.hub.railBudgetNote', {
                    used: fmtInt(budget.cumulativeUsedTrials),
                    planned: fmtInt(budget.plannedCap),
                    book: fmtInt(budget.bookRemainingTrials),
                    frozen: fmtInt(budget.frozenTrials),
                  })
                : t('csMaptWorkbench.hub.railBudgetUnavailable')
            }
          />
          <ReadoutItem
            label={t('csMaptWorkbench.hub.railBindings')}
            value={
              typeof signedBindings === 'number' && typeof totalBindings === 'number'
                ? `${signedBindings} / ${totalBindings}`
                : '--'
            }
            tone={
              typeof signedBindings === 'number' &&
              typeof totalBindings === 'number' &&
              signedBindings === totalBindings
                ? undefined
                : 'warn'
            }
            note={
              missingBindings !== null
                ? t('csMaptWorkbench.hub.railBindingsNote', { missing: missingBindings })
                : t('csMaptWorkbench.hub.railBudgetUnavailable')
            }
          />
          <ReadoutItem
            label={t('csMaptWorkbench.hub.railHoldout')}
            value={catalog?.holdout_cutoff_utc ?? '2026-12-01'}
            note={t('csMaptWorkbench.hub.railHoldoutNote')}
          />
        </Readout>
      </ScreenHead>

      <div className="sf-hub-grid">
        {/* Left: Compact Strategy Asset Matrix */}
        <Panel
          title={t('csMaptWorkbench.hub.matrixTitle')}
          meta={t('csMaptWorkbench.hub.matrixSub')}
          badge={<Tag tone="neutral">{t('csMaptWorkbench.hub.matrixBadge')}</Tag>}
          marks
        >
          <div className="overflow-x-auto">
            <table className="sf-table text-[12.5px]" data-testid="hub-strategy-matrix">
              <thead>
                <tr>
                  <th>{t('csMaptWorkbench.hub.colStrategy')}</th>
                  <th>{t('csMaptWorkbench.hub.colCadence')}</th>
                  <th>{t('csMaptWorkbench.hub.colStatus')}</th>
                  <th className="text-right">{t('csMaptWorkbench.hub.colParams')}</th>
                  <th className="text-right">{t('csMaptWorkbench.hub.colActions')}</th>
                </tr>
              </thead>
              <tbody>
                {cards.map((card: StrategyCardMeta) => {
                  const isRetained = card.category === 'RETAINED_INTRADAY';
                  const spec = HUB_DISPLAY_SPECS[card.strategy_id];
                  const dataBadge = formatDataStatusLabel(card.data_status, isEn);
                  const title = isEn ? card.name_en : card.name_zh;
                  return (
                    <tr
                      key={card.strategy_id}
                      className={`align-top ${hoveredNode === card.strategy_id ? 'bg-sim-soft/40' : ''}`}
                      onMouseEnter={() => setHoveredNode(card.strategy_id)}
                      onMouseLeave={() => setHoveredNode(null)}
                    >
                      <td>
                        <div className="font-medium text-ink">{title}</div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                          <span className="font-code text-[11px] text-ink-3">{card.strategy_id}</span>
                          <span className="text-[11.5px] text-ink-2">
                            {spec ? (isEn ? spec.mechanismEn : spec.mechanismZh) : isEn ? card.subtitle_en : card.subtitle_zh}
                          </span>
                        </div>
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="font-code text-[11.5px] text-ink">
                          {spec ? (isEn ? spec.cadenceEn : spec.cadenceZh) : '--'}
                        </div>
                        <div className="mt-0.5 text-[11.5px] text-ink-3">
                          {spec ? (isEn ? spec.typeEn : spec.typeZh) : card.category}
                        </div>
                      </td>
                      <td>
                        <div className="flex flex-wrap gap-1">
                          <Tag tone={dataBadge.tone}>{dataBadge.text}</Tag>
                          {budget.budgetFrozen && !isRetained && (
                            <Tag tone="down">
                              {formatDataStatusLabel('BUDGET_FROZEN_READONLY', isEn).text}
                            </Tag>
                          )}
                          {spec && (
                            <Tag tone={spec.evidenceTone}>
                              {isEn ? spec.evidenceBadgeEn : spec.evidenceBadgeZh}
                            </Tag>
                          )}
                        </div>
                        {card.empirical_verdict && (
                          <details className="mt-1 text-[11.5px] text-ink-3">
                            <summary className="inline-flex cursor-pointer items-center gap-1 hover:text-ink">
                              <ChevronDown className="h-3 w-3" aria-hidden="true" />
                              <span>{t('csMaptWorkbench.hub.archivedDetailsToggle')}</span>
                            </summary>
                            <div className="mt-1.5 border-l-2 border-line pl-2.5 space-y-1 text-ink-2">
                              <div>{card.empirical_verdict.summary_zh}</div>
                              <div className="font-code text-[10.5px] text-ink-3">
                                {card.empirical_verdict.experiment_id} · {card.empirical_verdict.status} ·{' '}
                                {t('csMaptWorkbench.hub.evidenceRefPrefix')} {card.empirical_verdict.evidence_ref}
                              </div>
                            </div>
                          </details>
                        )}
                      </td>
                      <td className="text-right whitespace-nowrap">
                        {card.parameter_stats ? (
                          <div className="font-code text-[11.5px] text-ink">
                            {t('csMaptWorkbench.hub.editableCount', {
                              editable: card.parameter_stats.editable,
                              total: card.parameter_stats.total,
                            })}
                          </div>
                        ) : (
                          <div className="font-code text-[11.5px] text-ink-3">
                            {t('csMaptWorkbench.hub.independentSpec')}
                          </div>
                        )}
                        <div className="mt-0.5 font-code text-[11px] text-ink-3">
                          {t('csMaptWorkbench.hub.draftsAndRuns', {
                            drafts: card.counts.drafts,
                            records: card.counts.records,
                          })}
                        </div>
                      </td>
                      <td className="text-right whitespace-nowrap">
                        <div className="inline-flex flex-wrap justify-end gap-1.5">
                          <button
                            type="button"
                            data-testid={`open-strategy-${card.strategy_id}`}
                            className={`sf-btn sf-btn-sm ${isRetained ? 'sf-btn-secondary' : 'sf-btn-action'}`}
                            onClick={() => onSelectStrategy(card.strategy_id)}
                          >
                            <span>
                              {card.counts.drafts > 0
                                ? t('csMaptWorkbench.hub.continueDraft')
                                : t('csMaptWorkbench.hub.openWorkbench')}
                            </span>
                            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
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

        {/* Right: Interactive 4-Strategy Relationship SVG Navigator */}
        <Panel
          title={t('csMaptWorkbench.hub.relationTitle')}
          meta={t('csMaptWorkbench.hub.relationSub')}
          badge={<Tag tone="sim">{t('csMaptWorkbench.hub.relationBadge')}</Tag>}
          marks
        >
          <svg
            viewBox="0 0 420 286"
            className="w-full h-auto block"
            role="img"
            aria-label="CS-MAPT interactive strategy relationship map"
            data-testid="hub-relationship-svg"
          >
            <rect x="12" y="10" width="396" height="32" fill="var(--color-surface-sunk)" stroke="var(--color-line-strong)" />
            <text x="210" y="30" textAnchor="middle" fontSize="9.3" fill="var(--color-ink)" fontFamily="var(--font-code)">
              {t('csMaptWorkbench.hub.svgDataBus')}
            </text>

            <line x1="106" y1="42" x2="106" y2="66" stroke="var(--color-line-strong)" strokeWidth="1.2" />
            <line x1="314" y1="42" x2="314" y2="66" stroke="var(--color-line-strong)" strokeWidth="1.2" />

            <g
              className="cursor-pointer"
              role="button"
              tabIndex={0}
              onMouseEnter={() => setHoveredNode('CS-MAPT-CS')}
              onMouseLeave={() => setHoveredNode(null)}
              onClick={() => onSelectStrategy('CS-MAPT-CS')}
              onKeyDown={e => e.key === 'Enter' && onSelectStrategy('CS-MAPT-CS')}
            >
              <rect
                x="12"
                y="66"
                width="188"
                height="62"
                fill={hoveredNode === 'CS-MAPT-CS' ? 'var(--color-sim-soft)' : 'var(--color-surface)'}
                stroke="var(--color-sim)"
                strokeWidth={hoveredNode === 'CS-MAPT-CS' ? '2' : '1.2'}
              />
              <text x="22" y="85" fontSize="11.5" fontWeight="600" fill="var(--color-sim)" fontFamily="var(--font-code)">
                Alpha 1 · CS-MAPT-CS
              </text>
              <text x="22" y="102" fontSize="10.5" fill="var(--color-ink-2)">
                {t('csMaptWorkbench.hub.svgCsSub')}
              </text>
              <text x="22" y="118" fontSize="9.8" fill="var(--color-ink-3)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.hub.svgCsMeta')}
              </text>
            </g>

            <g
              className="cursor-pointer"
              role="button"
              tabIndex={0}
              onMouseEnter={() => setHoveredNode('CS-MAPT-INTRA')}
              onMouseLeave={() => setHoveredNode(null)}
              onClick={() => onSelectStrategy('CS-MAPT-INTRA')}
              onKeyDown={e => e.key === 'Enter' && onSelectStrategy('CS-MAPT-INTRA')}
            >
              <rect
                x="220"
                y="66"
                width="188"
                height="62"
                fill={hoveredNode === 'CS-MAPT-INTRA' ? 'var(--color-sim-soft)' : 'var(--color-surface)'}
                stroke="var(--color-sim)"
                strokeWidth={hoveredNode === 'CS-MAPT-INTRA' ? '2' : '1.2'}
              />
              <text x="230" y="85" fontSize="11.5" fontWeight="600" fill="var(--color-sim)" fontFamily="var(--font-code)">
                Alpha 2 · CS-MAPT-INTRA
              </text>
              <text x="230" y="102" fontSize="10.5" fill="var(--color-ink-2)">
                {t('csMaptWorkbench.hub.svgIntraSub')}
              </text>
              <text x="230" y="118" fontSize="9.8" fill="var(--color-ink-3)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.hub.svgIntraMeta')}
              </text>
            </g>

            <path d="M 106 128 L 106 142 L 210 142 L 210 154" fill="none" stroke="var(--color-sim)" strokeWidth="1.2" />
            <path d="M 314 128 L 314 142 L 210 142" fill="none" stroke="var(--color-sim)" strokeWidth="1.2" />

            <g
              className="cursor-pointer"
              role="button"
              tabIndex={0}
              onMouseEnter={() => setHoveredNode('CS-MAPT-EVT')}
              onMouseLeave={() => setHoveredNode(null)}
              onClick={() => onSelectStrategy('CS-MAPT-EVT')}
              onKeyDown={e => e.key === 'Enter' && onSelectStrategy('CS-MAPT-EVT')}
            >
              <rect
                x="12"
                y="154"
                width="396"
                height="58"
                fill="var(--color-sim-soft)"
                stroke="var(--color-sim)"
                strokeWidth={hoveredNode === 'CS-MAPT-EVT' ? '2' : '1.3'}
              />
              <text x="22" y="173" fontSize="11.5" fontWeight="600" fill="var(--color-sim)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.hub.svgEvtTitle')}
              </text>
              <text x="22" y="190" fontSize="10.5" fill="var(--color-ink-2)">
                {t('csMaptWorkbench.hub.svgEvtSub')}
              </text>
              <text x="22" y="204" fontSize="9.8" fill="var(--color-ink-3)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.hub.svgEvtMeta')}
              </text>
            </g>

            <line x1="12" y1="224" x2="408" y2="224" stroke="var(--color-line)" strokeDasharray="4 3" />

            <g
              className="cursor-pointer"
              role="button"
              tabIndex={0}
              onMouseEnter={() => setHoveredNode('divergence_reversal')}
              onMouseLeave={() => setHoveredNode(null)}
              onClick={() => onSelectStrategy('divergence_reversal')}
              onKeyDown={e => e.key === 'Enter' && onSelectStrategy('divergence_reversal')}
            >
              <rect
                x="12"
                y="234"
                width="396"
                height="44"
                fill={hoveredNode === 'divergence_reversal' ? 'var(--color-tide-soft)' : 'var(--color-surface)'}
                stroke="var(--color-tide)"
                strokeWidth={hoveredNode === 'divergence_reversal' ? '2' : '1.2'}
              />
              <text x="22" y="252" fontSize="11" fontWeight="600" fill="var(--color-tide)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.hub.svgDivTitle')}
              </text>
              <text x="22" y="269" fontSize="10" fill="var(--color-ink-3)">
                {t('csMaptWorkbench.hub.svgDivSub')}
              </text>
            </g>
          </svg>

          {/* Interactive hover status readout bar */}
          <div className="mt-2 border-t border-line-soft pt-2 text-[11.5px] text-ink-2 font-code" data-testid="hub-svg-hover-bar">
            {hoveredCard && hoveredSpec ? (
              <span>
                {t('csMaptWorkbench.hub.hoverNodeMeta', {
                  id: hoveredCard.strategy_id,
                  status: isEn ? hoveredSpec.evidenceBadgeEn : hoveredSpec.evidenceBadgeZh,
                  drafts: hoveredCard.counts.drafts,
                  records: hoveredCard.counts.records,
                })}
              </span>
            ) : (
              <span className="text-ink-3">{t('csMaptWorkbench.hub.hoverNodeHint')}</span>
            )}
          </div>
        </Panel>
      </div>

      {/* Bottom: Real Research Activity + Authoritative Data Provenance Isolation */}
      <Panel
        title={t('csMaptWorkbench.hub.activityTitle')}
        meta={
          activeRun
            ? t('csMaptWorkbench.hub.activityRunningMeta', {
                id: String(activeRun.record_id ?? activeRun.strategy_id ?? ''),
              })
            : t('csMaptWorkbench.hub.activityIdleMeta')
        }
        badge={
          <div className="flex flex-wrap items-center gap-2">
            {syntheticRunsCount > 0 && (
              <label className="inline-flex items-center gap-1.5 text-[11.5px] text-ink-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={hideSynthetic}
                  onChange={e => setHideSynthetic(e.target.checked)}
                />
                <span>{t('csMaptWorkbench.hub.filterHideSynth', { count: syntheticRunsCount })}</span>
              </label>
            )}
            <Tag tone={activeRun ? 'tide' : 'neutral'}>
              <Activity className="h-3 w-3 inline mr-1" aria-hidden="true" />
              {activeRun
                ? t('csMaptWorkbench.hub.activityRunningTag')
                : t('csMaptWorkbench.hub.activityCountTag', { count: visibleRuns.length })}
            </Tag>
          </div>
        }
      >
        {syntheticRunsCount > 0 && !hideSynthetic && (
          <div className="sf-notice mb-3" data-tone="warn" data-testid="hub-synthetic-notice">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="text-[12px]">{t('csMaptWorkbench.hub.synthActivityNotice')}</div>
          </div>
        )}

        {visibleRuns.length === 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-3 text-[12.5px] text-ink-2">
            <span>{t('csMaptWorkbench.hub.activityEmpty')}</span>
            <details className="text-[11.5px] text-ink-3">
              <summary className="cursor-pointer hover:text-ink">
                {t('csMaptWorkbench.hub.authBoundaryToggle')}
              </summary>
              <div className="mt-1 font-code text-[11px]">
                {t('csMaptWorkbench.hub.authBoundaryDetail', {
                  path: auth?.grant_path ?? 'docs/governance/cs_mapt_workbench_l2_owner.json',
                  planned: fmtInt(budget.plannedCap),
                  effective: fmtInt(budget.effectiveAuthorized),
                  used: fmtInt(budget.cumulativeUsedTrials),
                  available: fmtInt(budget.effectiveAvailableTrials),
                })}
              </div>
            </details>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="sf-table text-[12px]" data-testid="hub-recent-activity">
              <thead>
                <tr>
                  <th>{t('csMaptWorkbench.runs.colId')}</th>
                  <th>{t('csMaptWorkbench.hub.colStrategy')}</th>
                  <th>{t('csMaptWorkbench.runs.colName')}</th>
                  <th>{t('csMaptWorkbench.hub.colOrigin')}</th>
                  <th>{t('csMaptWorkbench.runs.colMode')}</th>
                  <th>{t('csMaptWorkbench.runs.colState')}</th>
                  <th className="text-right">{t('csMaptWorkbench.runs.colTrials')}</th>
                  <th className="text-right">{t('csMaptWorkbench.runs.colActions')}</th>
                </tr>
              </thead>
              <tbody>
                {visibleRuns.map(run => {
                  const st = formatRunStatusTag(run.state, isEn);
                  const origin = resolveDataOrigin(run);
                  const originBadge = formatDataOriginBadge(origin, isEn);
                  return (
                    <tr key={`${run.kind}-${run.record_id}`}>
                      <td className="font-code text-ink">{run.record_id}</td>
                      <td className="font-code text-ink-2">{run.strategy_id}</td>
                      <td className="text-ink">{run.name}</td>
                      <td>
                        <Tag tone={originBadge.tone === 'up' ? 'tide' : originBadge.tone}>
                          {originBadge.label}
                        </Tag>
                      </td>
                      <td className="text-ink-2">{formatModeLabel(run.mode, isEn)}</td>
                      <td>
                        <Tag tone={st.tone === 'up' ? 'tide' : st.tone}>{st.label}</Tag>
                      </td>
                      <td className="font-code text-right">{run.trials}</td>
                      <td className="text-right">
                        <button
                          type="button"
                          className="sf-btn sf-btn-ghost sf-btn-sm"
                          onClick={() => onSelectStrategy(run.strategy_id)}
                        >
                          {t('csMaptWorkbench.hub.viewResults')}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
};
