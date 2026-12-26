import React, { useEffect, useState } from 'react';
import {
  Activity,
  ChevronDown,
  ChevronRight,
  Database,
  GitBranch,
  LineChart,
  Maximize2,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';

import {
  fetchHomeObservatorySummary,
  type HomeObservatorySummaryResponse,
} from '../api/pitObservatory';
import { useSigForge } from '../context/SigForgeContext';
import { useI18n } from '../i18n';
import { getObservatoryCopy } from '../i18n/observatoryCopy';
import { ResearchOverviewView } from './ResearchOverviewView';
import { WorkflowOverview } from './WorkflowOverview';
import { SystemDataFlowTopologyPanel } from './visualizations/SystemDataFlowTopologyPanel';
import { CrosshairCorners } from './ui/CrosshairCorners';
import { Go } from './ui/Go';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag } from './ui/Tag';

/**
 * Unified system home (#/workflow): Global operations & research observatory summary.
 * Fetches only lightweight authoritative summary endpoints (never loads heavy historical series).
 */
export const SystemHomeView: React.FC<{
  initialSummary?: HomeObservatorySummaryResponse | null;
  onOpenAmbient?: () => void;
}> = ({ initialSummary = null, onOpenAmbient }) => {
  const { t, locale } = useI18n();
  const allObs = getObservatoryCopy(locale);
  const c = allObs.home;
  const v = allObs.visuals;
  const { backendConnected, safetyState, environment } = useSigForge();
  const [diagramOpen, setDiagramOpen] = useState(false);
  const [summary, setSummary] = useState<HomeObservatorySummaryResponse | null>(initialSummary);
  const [loading, setLoading] = useState(false);

  const loadSummary = async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const resp = await fetchHomeObservatorySummary(signal);
      if (!signal?.aborted) setSummary(resp);
    } catch {
      // fail-closed: keep summary null so readouts display '--' rather than fabricating 0/ACTIVE
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    if (initialSummary) return;
    const ctrl = new AbortController();
    void loadSummary(ctrl.signal);
    return () => ctrl.abort();
  }, []);

  const auth = summary?.research_authorization ?? null;
  const pit = summary?.pit_summary ?? null;
  const fmtInt = (v: number | null | undefined) => (typeof v === 'number' && Number.isFinite(v) ? String(v) : '--');

  const observatoryEntries = [
    {
      id: 'market',
      icon: Activity,
      badge: c.obsMarketBadge,
      title: c.obsMarketTitle,
      desc: c.obsMarketDesc,
      to: '#/trading/observe',
      cta: c.obsMarketCta,
    },
    {
      id: 'pit',
      icon: Database,
      badge: c.obsPitBadge,
      title: c.obsPitTitle,
      desc: c.obsPitDesc,
      to: '#/research/pit',
      cta: c.obsPitCta,
    },
    {
      id: 'evidence',
      icon: GitBranch,
      badge: c.obsEvidenceBadge,
      title: c.obsEvidenceTitle,
      desc: c.obsEvidenceDesc,
      to: '#/governance/evidence',
      cta: c.obsEvidenceCta,
    },
    {
      id: 'risk',
      icon: LineChart,
      badge: c.obsRiskBadge,
      title: c.obsRiskTitle,
      desc: c.obsRiskDesc,
      to: '#/models/risk',
      cta: c.obsRiskCta,
    },
  ];

  const cards = [
    {
      step: '01',
      title: t('app.home.step1Title'),
      badge: t('app.home.step1Badge'),
      desc: t('app.home.step1Desc'),
      to: '#/research/validation',
      cta: t('app.home.step1Cta'),
    },
    {
      step: '02',
      title: t('app.home.step2Title'),
      badge: t('app.home.step2Badge'),
      desc: t('app.home.step2Desc'),
      to: '#/models/backtests',
      cta: t('app.home.step2Cta'),
    },
    {
      step: '03',
      title: t('app.home.step3Title'),
      badge: t('app.home.step3Badge'),
      desc: t('app.home.step3Desc'),
      to: '#/trading/cockpit',
      cta: t('app.home.step3Cta'),
    },
  ];

  return (
    <div className="space-y-6" data-testid="system-home-view">
      {/* Global Operations & Research Command Posture */}
      <ScreenHead
        title={c.title}
        lede={c.lede}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {onOpenAmbient && (
              <button
                type="button"
                data-testid="home-ambient-btn"
                className="sf-btn sf-btn-action sf-btn-sm"
                onClick={onOpenAmbient}
              >
                <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{v.homeLaunchAmbient}</span>
              </button>
            )}
            <Tag tone={backendConnected ? 'up' : 'warn'}>
              {backendConnected ? c.backendLive : c.backendOffline}
            </Tag>
            <Tag tone={auth?.budget_frozen ? 'down' : 'sim'}>
              {auth?.budget_frozen ? 'BUDGET_FROZEN' : auth?.status ?? c.authUnknown}
            </Tag>
            <Tag tone="warn">{summary?.p5_continuity_state ?? 'P5_FAIL_CLOSED'}</Tag>
            <button
              type="button"
              className="sf-btn sf-btn-ghost sf-btn-sm"
              onClick={() => void loadSummary()}
              disabled={loading}
              aria-label="Refresh home summary"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            </button>
          </div>
        }
      >
        {auth?.budget_frozen && (
          <div className="sf-notice" data-tone="down" role="status" data-testid="home-budget-frozen-banner">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="text-[12.5px]">
              {`${c.frozenBannerPrefix}${auth.budget_freeze?.reason_code ?? 'WORKBENCH_BUDGET_FROZEN'}${c.frozenBannerCum}${fmtInt(auth.cumulative_used_trials)}/${fmtInt(auth.total_campaign_cap)}${c.frozenBannerBook}${fmtInt(auth.remaining_trials)}${c.frozenBannerTail}`}
            </div>
          </div>
        )}

        <Readout label="Global Terminal Posture">
          <ReadoutItem
            lead
            label={c.runtimeSafety}
            value={environment.toUpperCase()}
            tone={safetyState === 'NORMAL' ? 'up' : safetyState === 'HALTED' ? 'down' : 'warn'}
            note={`Safety: ${safetyState} · ${c.runtimeSafetyNote}`}
          />
          <ReadoutItem
            label={c.trialsLabel}
            value={auth ? `${fmtInt(auth.cumulative_used_trials)} / ${fmtInt(auth.total_campaign_cap)}` : '--'}
            tone={auth?.budget_frozen ? 'down' : undefined}
            note={
              auth
                ? `${c.contractPrefix} ${auth.contract_status ?? '--'} · ${c.executablePrefix} ${fmtInt(auth.effective_remaining_trials)}`
                : c.awaitingAuth
            }
          />
          <ReadoutItem
            label={c.pitReadiness}
            value={pit ? `${pit.sealed_snapshot_symbols} / ${pit.sealed_snapshot_weeks}w` : '--'}
            note={pit ? `${pit.active_mode} · ${pit.workbench_pit_wiring_status}` : c.pitPathNote}
          />
          <ReadoutItem
            label={c.holdoutLabel}
            value={summary?.holdout_cutoff_utc ?? '2026-12-01'}
            note={c.holdoutNote}
          />
        </Readout>
      </ScreenHead>

      {/* Four Observatory Direct Entry Matrix */}
      <Panel
        title={c.obsTitle}
        meta={c.obsMeta}
        badge={<Tag tone="tide">4 OBSERVATORIES</Tag>}
        className="min-w-0"
        marks
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4" data-testid="home-observatory-grid">
          {observatoryEntries.map(item => {
            const Icon = item.icon;
            return (
              <div
                key={item.id}
                className="group relative flex flex-col justify-between border border-line bg-surface p-4 space-y-3"
              >
                <CrosshairCorners interactive />
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <Icon className="h-4 w-4 text-tide" aria-hidden="true" />
                    <Tag tone="sim">{item.badge}</Tag>
                  </div>
                  <h3 className="m-0 text-[14px] font-semibold text-ink">{item.title}</h3>
                  <p className="m-0 text-[12px] leading-relaxed text-ink-3">{item.desc}</p>
                </div>
                <div>
                  <Go to={item.to}>{item.cta}</Go>
                </div>
              </div>
            );
          })}
        </div>
      </Panel>

      {/* Precision Live System Data Flow Topology directly beneath Observatory Entry */}
      <SystemDataFlowTopologyPanel />

      {/* Recent Real Research Events (if any in active workspace) */}
      {summary && summary.recent_research_events.length > 0 && (
        <Panel
          title={c.recentTitle}
          meta={c.recentMeta}
          badge={<Tag tone="neutral">{summary.recent_research_events.length}</Tag>}
        >
          <div className="overflow-x-auto">
            <table className="sf-table text-xs">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>{c.colStrategy}</th>
                  <th>{c.colName}</th>
                  <th>{c.colMode}</th>
                  <th>{c.colState}</th>
                  <th>{c.colOrigin}</th>
                </tr>
              </thead>
              <tbody>
                {summary.recent_research_events.map(ev => (
                  <tr key={ev.record_id}>
                    <td className="font-code text-ink">{ev.record_id}</td>
                    <td className="font-code text-ink-2">{ev.strategy_id}</td>
                    <td className="text-ink">{ev.name}</td>
                    <td className="font-code text-ink-3">{ev.mode}</td>
                    <td><Tag tone={ev.state === 'DONE' ? 'up' : 'warn'}>{ev.state}</Tag></td>
                    <td><Tag tone="sim">{ev.data_origin}</Tag></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      {/* Workflow Orientation Guide */}
      <Panel
        title={t('app.home.guideTitle')}
        meta={t('app.home.guideMeta')}
        badge={<Tag tone="tide">{t('app.home.guideBadge')}</Tag>}
        className="min-w-0"
        marks
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {cards.map(c => (
            <div key={c.step} className="group relative flex flex-col justify-between border border-line bg-surface p-4 space-y-3">
              <CrosshairCorners interactive />
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-code text-[12px] text-ink-4">STEP {c.step}</span>
                  <Tag>{c.badge}</Tag>
                </div>
                <h3 className="m-0 text-[14px] font-semibold text-ink">{c.title}</h3>
                <p className="m-0 text-[12px] leading-relaxed text-ink-3">{c.desc}</p>
              </div>
              <div>
                <Go to={c.to}>{c.cta}</Go>
              </div>
            </div>
          ))}
        </div>
      </Panel>

      <ResearchOverviewView />

      <Panel
        title={t('app.home.diagramTitle')}
        meta={t('app.home.diagramMeta')}
        actions={
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            aria-expanded={diagramOpen}
            onClick={() => setDiagramOpen(v => !v)}
          >
            {diagramOpen ? <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />}
            <span>{diagramOpen ? t('app.home.diagramClose') : t('app.home.diagramOpen')}</span>
          </button>
        }
        className="min-w-0"
        marks
      >
        {diagramOpen && <WorkflowOverview />}
      </Panel>
    </div>
  );
};
