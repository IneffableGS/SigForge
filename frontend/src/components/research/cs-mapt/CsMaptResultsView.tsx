import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  CopyPlus,
  Download,
  Info,
  ShieldAlert,
} from 'lucide-react';

import type {
  CsMaptStrategyId,
  RunTradesResponse,
  WorkbenchRunDetail,
  WorkbenchRunItem,
} from '../../../api/csMaptWorkbench';
import { useI18n } from '../../../i18n';
import { Panel } from '../../ui/Panel';
import { Readout, ReadoutItem } from '../../ui/Readout';
import { Tag } from '../../ui/Tag';
import {
  FactorAttributionBarsSvg,
  MultiEquitySvg,
  type EquityRangePreset,
} from './CsMaptCharts';
import {
  ARCHIVED_EVT_20261221_01,
  ARCHIVED_L1_20261221_01,
  formatDisclosureLabel,
  formatModeLabel,
  formatRunStatusTag,
} from './csMaptDomainMeta';

interface CsMaptResultsViewProps {
  strategyId: CsMaptStrategyId;
  runsList: WorkbenchRunItem[];
  selectedRun: WorkbenchRunDetail | null;
  tradesPage: RunTradesResponse | null;
  tradeSymbolFilter: string;
  onSelectRun: (run: WorkbenchRunItem) => void;
  onTradeSymbolFilterChange: (sym: string) => void;
  onReloadTrades: (symbol?: string) => void;
  onCloneRunAsDraft: (run: WorkbenchRunDetail) => void;
  onOpenQueueDrawer: () => void;
}

function fmtPct(v: unknown): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '--';
  return `${(v * 100).toFixed(2)}%`;
}

function fmtNum(v: unknown, digits = 3): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '--';
  return v.toFixed(digits);
}

export const CsMaptResultsView: React.FC<CsMaptResultsViewProps> = ({
  strategyId,
  runsList,
  selectedRun,
  tradesPage,
  tradeSymbolFilter,
  onSelectRun,
  onTradeSymbolFilterChange,
  onReloadTrades,
  onCloneRunAsDraft,
  onOpenQueueDrawer,
}) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';
  const [rangePreset, setRangePreset] = useState<EquityRangePreset>('ALL');
  const [hoverRatio, setHoverRatio] = useState<number | null>(null);
  const [showArchivedBaseline, setShowArchivedBaseline] = useState<boolean>(false);

  const doneRuns = useMemo(
    () => runsList.filter(r => r.state === 'DONE' || r.status === 'DONE' || r.status === 'BLOCKED'),
    [runsList],
  );

  const res = (selectedRun?.result ?? null) as Record<string, unknown> | null;
  const runMode = selectedRun?.mode ?? '';
  const summary = (res?.summary ?? selectedRun?.summary ?? {}) as Record<string, unknown>;
  const eqCurve = Array.isArray(res?.equity_curve)
    ? (res.equity_curve as { timestamp_ms: number; equity: number; drawdown?: number }[])
    : [];
  const diagnostics = (res?.diagnostics ?? {}) as Record<string, unknown>;
  const fundingAudit = (res?.funding_audit ?? {}) as Record<string, unknown>;
  const dualLedger = (res?.dual_ledger ?? null) as Record<string, unknown> | null;
  const factorStats = (res?.factor_stats ?? null) as Record<string, unknown> | null;
  const calibCells = Array.isArray(res?.evt_matrix)
    ? (res.evt_matrix as Record<string, unknown>[])
    : Array.isArray(res?.calibration_cells)
      ? (res.calibration_cells as Record<string, unknown>[])
      : [];
  const stressTests = Array.isArray(res?.stress_scenarios)
    ? (res.stress_scenarios as Record<string, unknown>[])
    : Array.isArray(res?.stress_tests)
      ? (res.stress_tests as Record<string, unknown>[])
      : [];

  const exportTradesCsv = () => {
    const rows = tradesPage?.rows ?? [];
    if (rows.length === 0) return;
    const cols = Object.keys(rows[0]);
    const csv = [
      cols.join(','),
      ...rows.map(r => cols.map(c => JSON.stringify(r[c] ?? '')).join(',')),
    ].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${selectedRun?.record_id ?? strategyId}-trades-research-only.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const renderArchivedL1Cs = () => (
    <Panel
      title={t('csMaptWorkbench.resultsView.archCsTitle')}
      meta={t('csMaptWorkbench.resultsView.archCsMeta', {
        ver: ARCHIVED_L1_20261221_01.algorithmVersion,
        win: isEn ? ARCHIVED_L1_20261221_01.windowUtcEn : ARCHIVED_L1_20261221_01.windowUtcZh,
        pass: ARCHIVED_L1_20261221_01.passedByFdr,
        total: ARCHIVED_L1_20261221_01.totalTested,
      })}
      badge={<Tag tone="warn">{t('csMaptWorkbench.resultsView.archCsBadge')}</Tag>}
      marks
    >
      <div className="sf-notice mb-3" data-tone="warn">
        <Info className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
        <div className="text-[12px]">{t('csMaptWorkbench.resultsView.archCsNote')}</div>
      </div>
      <div className="overflow-x-auto">
        <table className="sf-table text-[12px]" data-testid="archived-l1-cs-table">
          <thead>
            <tr>
              <th>{t('csMaptWorkbench.resultsView.colOldFactor')}</th>
              <th className="text-right">{t('csMaptWorkbench.resultsView.colValidDays')}</th>
              <th className="text-right">24h IC</th>
              <th className="text-right">72h IC</th>
              <th className="text-right">168h IC</th>
              <th className="text-right">168h Rank IC (95% CI)</th>
              <th className="text-right">BY-FDR p</th>
              <th className="text-right">{t('csMaptWorkbench.resultsView.colMono')}</th>
              <th className="text-right">VIF</th>
              <th className="text-right">{t('csMaptWorkbench.resultsView.colCorrF1')}</th>
            </tr>
          </thead>
          <tbody>
            {ARCHIVED_L1_20261221_01.rows.map(row => (
              <tr key={row.factorId}>
                <td>
                  <span className="font-code font-semibold text-ink">{row.factorId}</span>{' '}
                  <span className="text-ink-2">{isEn ? row.archivedNameEn : row.archivedNameZh}</span>
                </td>
                <td className="font-code text-right">{row.validDays168h}</td>
                <td className="font-code text-right">{row.ic24h.toFixed(4)}</td>
                <td className="font-code text-right">{row.ic72h.toFixed(4)}</td>
                <td className="font-code text-right">{row.ic168h.toFixed(4)}</td>
                <td className="font-code text-right">
                  {row.rankIc168h.toFixed(4)}{' '}
                  <span className="text-ink-3 text-[11px]">
                    [{row.rankIcCi95[0].toFixed(3)}, {row.rankIcCi95[1].toFixed(3)}]
                  </span>
                </td>
                <td className="font-code text-right text-warn">{row.byFdrP168h.toFixed(3)}</td>
                <td className="font-code text-right">{row.monotonicity.toFixed(1)}</td>
                <td className={`font-code text-right ${(row.vif ?? 0) > 10 ? 'text-down font-semibold' : ''}`}>
                  {row.vif != null ? row.vif.toFixed(2) : '--'}
                </td>
                <td className="font-code text-right">
                  {row.corrWithF1 != null ? row.corrWithF1.toFixed(3) : '--'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );

  const renderArchivedEvt = () => (
    <div className="space-y-4">
      <Panel
        title={t('csMaptWorkbench.resultsView.archEvtTitle')}
        meta={t('csMaptWorkbench.resultsView.archEvtMeta')}
        badge={<Tag tone="up">{t('csMaptWorkbench.resultsView.archEvtBadge')}</Tag>}
        marks
      >
        <div className="overflow-x-auto">
          <table className="sf-table text-[12px]" data-testid="archived-evt-1h-table">
            <thead>
              <tr>
                <th>{t('csMaptWorkbench.evtCanvas.colCell')}</th>
                <th className="text-right">R00</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colR02')}</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colR03')}</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colDelta')}</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colBeats')}</th>
                <th className="text-right">Kupiec</th>
                <th className="text-right">Christoffersen</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colMeanXi')}</th>
              </tr>
            </thead>
            <tbody>
              {ARCHIVED_EVT_20261221_01.cells1h.map(c => (
                <tr key={c.labelEn}>
                  <td className="font-medium text-ink">{isEn ? c.labelEn : c.labelZh}</td>
                  <td className="font-code text-right text-ink-3">{c.r00Fz0.toFixed(3)}</td>
                  <td className="font-code text-right text-ink-2">{c.r02Fz0.toFixed(3)}</td>
                  <td className="font-code text-right text-ink font-medium">{c.r03Fz0.toFixed(3)}</td>
                  <td className="font-code text-right text-up font-medium">{c.deltaFz0.toFixed(4)}</td>
                  <td className="font-code text-right text-up">{c.beatsR02}</td>
                  <td className="font-code text-right">{c.kupiec}</td>
                  <td className={`font-code text-right ${c.christoffersenWarn ? 'text-warn' : ''}`}>
                    {isEn ? c.christoffersenEn : c.christoffersenZh}
                  </td>
                  <td className="font-code text-right">{c.meanXi.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel
        title={t('csMaptWorkbench.resultsView.archJointTitle')}
        meta={t('csMaptWorkbench.resultsView.archJointMeta')}
        badge={<Tag tone="warn">{t('csMaptWorkbench.resultsView.archJointBadge')}</Tag>}
      >
        <div className="overflow-x-auto">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th>{t('csMaptWorkbench.resultsView.colHorizon')}</th>
                <th className="text-right">{t('csMaptWorkbench.resultsView.colWindows')}</th>
                <th className="text-right">99% Long ΔFZ0</th>
                <th className="text-right">99% Short ΔFZ0</th>
                <th>{t('csMaptWorkbench.resultsView.colVerdict')}</th>
              </tr>
            </thead>
            <tbody>
              {ARCHIVED_EVT_20261221_01.jointHorizons.map(h => (
                <tr key={h.horizon}>
                  <td className="font-code font-semibold text-ink">{h.horizon}</td>
                  <td className="font-code text-right">{h.windows}</td>
                  <td className="font-code text-right">{h.long99Delta}</td>
                  <td className="font-code text-right">{h.short99Delta}</td>
                  <td>
                    <Tag tone={h.tone}>{isEn ? h.verdictEn : h.verdictZh}</Tag>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );

  const runBar = (
    <div className="flex flex-wrap items-center justify-between gap-2 border border-line bg-surface p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[12px] font-medium text-ink">{t('csMaptWorkbench.resultsView.currentRunLabel')}</span>
        <select
          aria-label="Select completed experiment run"
          className="sf-input text-[12px] py-1 min-w-[260px]"
          value={selectedRun?.record_id ?? ''}
          onChange={e => {
            const hit = runsList.find(r => r.record_id === e.target.value);
            if (hit) {
              setShowArchivedBaseline(false);
              onSelectRun(hit);
            }
          }}
        >
          <option value="">{t('csMaptWorkbench.resultsView.selectRunPlaceholder', { count: doneRuns.length })}</option>
          {runsList.map(r => (
            <option key={r.record_id} value={r.record_id}>
              {r.record_id} · {r.name} [{formatModeLabel(r.mode, isEn)} · {formatRunStatusTag(r.state, isEn).label}]
            </option>
          ))}
        </select>
        {(strategyId === 'CS-MAPT-CS' || strategyId === 'CS-MAPT-EVT') && (
          <button
            type="button"
            className={`sf-btn sf-btn-sm ${showArchivedBaseline ? 'sf-btn-action' : 'sf-btn-secondary'}`}
            onClick={() => setShowArchivedBaseline(v => !v)}
          >
            {strategyId === 'CS-MAPT-CS'
              ? t('csMaptWorkbench.resultsView.viewArchivedCs')
              : t('csMaptWorkbench.resultsView.viewArchivedEvt')}
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {selectedRun && (
          <button
            type="button"
            data-testid="results-clone-draft-btn"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            onClick={() => onCloneRunAsDraft(selectedRun)}
          >
            <CopyPlus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t('csMaptWorkbench.resultsView.cloneDraftBtn')}</span>
          </button>
        )}
        <button type="button" className="sf-btn sf-btn-ghost sf-btn-sm" onClick={onOpenQueueDrawer}>
          {t('csMaptWorkbench.resultsView.openQueueBtn', { count: runsList.length })}
        </button>
      </div>
    </div>
  );

  if (showArchivedBaseline && strategyId === 'CS-MAPT-CS') {
    return (
      <div className="space-y-4">
        {runBar}
        {renderArchivedL1Cs()}
      </div>
    );
  }
  if (showArchivedBaseline && strategyId === 'CS-MAPT-EVT') {
    return (
      <div className="space-y-4">
        {runBar}
        {renderArchivedEvt()}
      </div>
    );
  }

  if (!selectedRun) {
    return (
      <div className="space-y-4">
        {runBar}
        <Panel
          title={t('csMaptWorkbench.resultsView.emptyTitle')}
          meta={t('csMaptWorkbench.resultsView.emptyMeta')}
          badge={<Tag tone="neutral">{t('csMaptWorkbench.resultsView.emptyTag')}</Tag>}
        >
          <div className="py-4 space-y-3 text-[13px] text-ink-2">
            <p>{t('csMaptWorkbench.resultsView.emptyIntro')}</p>
            <ul className="list-disc pl-5 space-y-1">
              <li>{t('csMaptWorkbench.resultsView.emptyStep1')}</li>
              <li>{t('csMaptWorkbench.resultsView.emptyStep2')}</li>
              {strategyId === 'CS-MAPT-CS' && <li>{t('csMaptWorkbench.resultsView.emptyStepCs')}</li>}
              {strategyId === 'CS-MAPT-EVT' && <li>{t('csMaptWorkbench.resultsView.emptyStepEvt')}</li>}
            </ul>
          </div>
        </Panel>
      </div>
    );
  }

  const runBlocked =
    selectedRun.status === 'BLOCKED' ||
    selectedRun.state === 'FAILED' ||
    String(res?.status ?? '').startsWith('BLOCKED');

  if (runBlocked) {
    return (
      <div className="space-y-4">
        {runBar}
        <div className="sf-notice" data-tone="down" role="alert">
          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="text-[12.5px]">
            <strong>
              {t('csMaptWorkbench.resultsView.blockedTitle', {
                state: selectedRun.state,
                status: selectedRun.status,
              })}
            </strong>
            : {t('csMaptWorkbench.resultsView.blockedDesc')}
          </div>
        </div>
      </div>
    );
  }

  const provenanceStrip = (
    <div className="flex flex-wrap items-center justify-between gap-2 border border-line bg-surface-sunk px-3 py-2 text-[11.5px]">
      <div className="flex flex-wrap items-center gap-2">
        <Tag tone={runMode === 'L2' ? 'sim' : 'tide'}>{formatModeLabel(runMode, isEn)}</Tag>
        <span className="font-code text-ink font-medium">{selectedRun.record_id}</span>
        <span className="text-ink-2">{selectedRun.name}</span>
        <span className="font-code text-ink-3">
          {t('csMaptWorkbench.resultsView.windowPrefix')}{' '}
          {String(selectedRun.spec?.params?.['window.start_utc'] ?? '--')} →{' '}
          {String(selectedRun.spec?.params?.['window.end_utc'] ?? '--')}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2 font-code text-ink-3">
        <span>SHA {selectedRun.spec_sha256_short}</span>
        <span>·</span>
        <span>{t('csMaptWorkbench.resultsView.trialsUsed', { count: selectedRun.trials })}</span>
      </div>
    </div>
  );

  if (runMode === 'L1') {
    const l1Overall = ((res?.l1_report as Record<string, unknown> | undefined)?.overall ?? null) as
      | Record<string, unknown>
      | null;
    const meanVifMap = ((l1Overall?.collinearity as Record<string, unknown> | undefined)?.mean_vif ?? {}) as Record<
      string,
      number
    >;
    const rawFactors = (l1Overall?.factors ?? factorStats?.factors ?? factorStats ?? {}) as Record<
      string,
      Record<string, unknown>
    >;
    const factorEntries = Object.entries(rawFactors).filter(([, v]) => v && typeof v === 'object');
    const getHorizonMetric = (
      stats: Record<string, unknown>,
      hKey: string,
      field: 'ic' | 'rank_ic',
      flatFallback: unknown,
    ): unknown => {
      const horizons = stats.horizons as Record<string, Record<string, Record<string, unknown>>> | undefined;
      if (horizons?.[hKey]?.[field]?.mean !== undefined) {
        return horizons[hKey][field].mean;
      }
      return flatFallback;
    };
    const getMono = (stats: Record<string, unknown>): unknown => {
      const horizons = stats.horizons as Record<string, Record<string, Record<string, unknown>>> | undefined;
      const primary = horizons?.['168h'] ?? horizons?.['72h'] ?? horizons?.['24h'];
      return primary?.quantiles?.monotonicity ?? stats.monotonicity;
    };
    return (
      <div className="space-y-4" data-testid="results-mode-l1-factors">
        {runBar}
        {provenanceStrip}
        <div className="sf-notice" data-tone="warn">
          <Info className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="text-[12px]">
            <strong>{t('csMaptWorkbench.resultsView.l1BannerTitle')}</strong>:{' '}
            {t('csMaptWorkbench.resultsView.l1BannerDesc')}
          </div>
        </div>
        <Panel
          title={t('csMaptWorkbench.resultsView.l1PanelTitle')}
          meta={t('csMaptWorkbench.resultsView.l1PanelMeta', { id: selectedRun.record_id })}
          badge={<Tag tone="tide">{t('csMaptWorkbench.resultsView.l1PanelTag')}</Tag>}
          marks
        >
          {factorEntries.length === 0 ? (
            <p className="sf-empty">{t('csMaptWorkbench.resultsView.l1Empty')}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="sf-table text-[12px]">
                <thead>
                  <tr>
                    <th>{t('csMaptWorkbench.factorLab.colId')}</th>
                    <th className="text-right">24h IC</th>
                    <th className="text-right">72h IC</th>
                    <th className="text-right">168h IC</th>
                    <th className="text-right">Rank IC</th>
                    <th className="text-right">{t('csMaptWorkbench.resultsView.colMono')}</th>
                    <th className="text-right">VIF</th>
                  </tr>
                </thead>
                <tbody>
                  {factorEntries.map(([fid, stats]) => (
                    <tr key={fid}>
                      <td className="font-code font-semibold text-ink">{fid}</td>
                      <td className="font-code text-right">
                        {fmtNum(getHorizonMetric(stats, '24h', 'ic', stats.ic_24h ?? stats.mean_ic_24h), 4)}
                      </td>
                      <td className="font-code text-right">
                        {fmtNum(getHorizonMetric(stats, '72h', 'ic', stats.ic_72h ?? stats.mean_ic_72h), 4)}
                      </td>
                      <td className="font-code text-right">
                        {fmtNum(
                          getHorizonMetric(stats, '168h', 'ic', stats.ic_168h ?? stats.mean_ic_168h ?? stats.mean_ic),
                          4,
                        )}
                      </td>
                      <td className="font-code text-right">
                        {fmtNum(
                          getHorizonMetric(
                            stats,
                            '168h',
                            'rank_ic',
                            getHorizonMetric(stats, '72h', 'rank_ic', stats.rank_ic_168h ?? stats.mean_rank_ic),
                          ),
                          4,
                        )}
                      </td>
                      <td className="font-code text-right">{fmtNum(getMono(stats), 2)}</td>
                      <td className="font-code text-right">{fmtNum(meanVifMap[fid] ?? stats.vif, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>
    );
  }

  if (runMode === 'L1_RISK_CALIBRATION') {
    return (
      <div className="space-y-4" data-testid="results-mode-l1-evt">
        {runBar}
        {provenanceStrip}
        <div className="sf-notice" data-tone="warn">
          <Info className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="text-[12px]">
            <strong>{t('csMaptWorkbench.resultsView.evtBannerTitle')}</strong>:{' '}
            {t('csMaptWorkbench.resultsView.evtBannerDesc')}
          </div>
        </div>

        <Readout label="EVT Calibration Summary">
          <ReadoutItem
            lead
            label={t('csMaptWorkbench.resultsView.evtKpiDelta')}
            value={fmtNum(summary.delta_fz0 ?? summary.mean_delta_fz0, 4)}
            tone="up"
          />
          <ReadoutItem
            label={t('csMaptWorkbench.resultsView.evtKpiFit')}
            value={fmtPct(summary.gpd_fit_success_rate ?? summary.fit_success_rate)}
          />
          <ReadoutItem
            label={t('csMaptWorkbench.resultsView.evtKpiSym')}
            value={String(summary.n_symbols ?? calibCells.length ?? '--')}
          />
          <ReadoutItem
            label={t('csMaptWorkbench.resultsView.evtKpiStress')}
            value={String(stressTests.length || '--')}
          />
        </Readout>

        <Panel
          title={t('csMaptWorkbench.resultsView.evtMatrixTitle')}
          badge={<Tag tone="tide">{t('csMaptWorkbench.resultsView.evtMatrixTag')}</Tag>}
          marks
        >
          {calibCells.length === 0 ? (
            <p className="sf-empty">{t('csMaptWorkbench.resultsView.evtMatrixEmpty')}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="sf-table text-[12px]">
                <thead>
                  <tr>
                    <th>{t('csMaptWorkbench.evtCanvas.colCell')}</th>
                    <th className="text-right">{t('csMaptWorkbench.evtCanvas.colR02')}</th>
                    <th className="text-right">{t('csMaptWorkbench.evtCanvas.colR03')}</th>
                    <th className="text-right">{t('csMaptWorkbench.evtCanvas.colDelta')}</th>
                    <th className="text-right">{t('csMaptWorkbench.resultsView.colExceedance')}</th>
                    <th className="text-right">Kupiec p</th>
                    <th className="text-right">{t('csMaptWorkbench.evtCanvas.colMeanXi')}</th>
                  </tr>
                </thead>
                <tbody>
                  {calibCells.map((c, idx) => (
                    <tr key={idx}>
                      <td className="font-code">
                        {String(c.alpha ?? c.confidence ?? c.symbol ?? '--')} · {String(c.side ?? c.direction ?? '--')}
                      </td>
                      <td className="font-code text-right">{fmtNum(c.r02_fz0 ?? c.fz0_r02, 3)}</td>
                      <td className="font-code text-right">{fmtNum(c.r03_fz0 ?? c.fz0_r03, 3)}</td>
                      <td className="font-code text-right text-up font-medium">{fmtNum(c.delta_fz0, 4)}</td>
                      <td className="font-code text-right">{fmtPct(c.exceedance_rate)}</td>
                      <td className="font-code text-right">{fmtNum(c.kupiec_p, 3)}</td>
                      <td className="font-code text-right">{fmtNum(c.mean_xi ?? c.xi, 3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>

        {stressTests.length > 0 && (
          <Panel title={t('csMaptWorkbench.resultsView.evtStressTitle')}>
            <div className="overflow-x-auto">
              <table className="sf-table text-[12px]">
                <thead>
                  <tr>
                    <th>{t('csMaptWorkbench.resultsView.colScenario')}</th>
                    <th className="text-right">{t('csMaptWorkbench.resultsView.colShock')}</th>
                    <th className="text-right">{t('csMaptWorkbench.resultsView.colImpact')}</th>
                    <th className="text-right">{t('csMaptWorkbench.resultsView.colEsCov')}</th>
                  </tr>
                </thead>
                <tbody>
                  {stressTests.map((st, idx) => (
                    <tr key={idx}>
                      <td className="font-medium text-ink">{String(st.name ?? st.scenario ?? `#${idx + 1}`)}</td>
                      <td className="font-code text-right">{fmtPct(st.shock_return ?? st.shock)}</td>
                      <td className="font-code text-right text-down">{fmtPct(st.portfolio_impact ?? st.pnl_pct)}</td>
                      <td className="font-code text-right">{fmtNum(st.es_coverage, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        )}
      </div>
    );
  }

  const costBreakdown = (diagnostics.cost_breakdown ?? {}) as Record<string, unknown>;
  const bySymbolPnl = (diagnostics.by_symbol_pnl ?? diagnostics.symbol_pnl ?? {}) as Record<string, number>;
  const factorContrib = (diagnostics.factor_contribution ?? {}) as Record<string, number>;
  const intraFunnel = (diagnostics.funnel ?? null) as Record<string, unknown> | null;
  const intraExitCounts = (diagnostics.exit_counts ?? null) as Record<string, number> | null;

  const symbolEntries: [string, number][] = Object.entries(bySymbolPnl)
    .filter(([, v]) => typeof v === 'number' && Number.isFinite(v))
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  const factorEntries: [string, number][] = Object.entries(factorContrib)
    .filter(([, v]) => typeof v === 'number' && Number.isFinite(v))
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));

  return (
    <div className="space-y-4" data-testid="results-mode-l2-economic">
      {runBar}
      {provenanceStrip}

      {runMode === 'L2' && (
        <div className="sf-notice" data-tone="warn">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="text-[12px]">
            <strong>{t('csMaptWorkbench.resultsView.l2WarnTitle')}</strong>:{' '}
            {t('csMaptWorkbench.resultsView.l2WarnDesc')}
          </div>
        </div>
      )}

      <Readout label="Economic Backtest Core Metrics">
        <ReadoutItem
          lead
          label={t('csMaptWorkbench.resultsView.kpiNetRet')}
          value={fmtPct(summary.total_return)}
          tone={Number(summary.total_return ?? 0) >= 0 ? 'up' : 'down'}
          note={t('csMaptWorkbench.resultsView.kpiCagr', { val: fmtPct(summary.cagr ?? summary.annualized_return) })}
        />
        <ReadoutItem
          label={t('csMaptWorkbench.resultsView.kpiSharpe')}
          value={fmtNum(summary.sharpe, 3)}
          note={`Sortino ${fmtNum(summary.sortino, 2)}`}
        />
        <ReadoutItem
          label={t('csMaptWorkbench.resultsView.kpiMaxDd')}
          value={fmtPct(summary.max_drawdown)}
          tone="down"
          note={`Calmar ${fmtNum(summary.calmar, 2)}`}
        />
        <ReadoutItem
          label={t('csMaptWorkbench.resultsView.kpiTrades')}
          value={String(summary.n_trades ?? summary.trades_count ?? tradesPage?.total ?? '--')}
          note={t('csMaptWorkbench.resultsView.kpiWinRate', { val: fmtPct(summary.win_rate) })}
        />
        <ReadoutItem
          label={t('csMaptWorkbench.resultsView.kpiTotalCost')}
          value={
            summary.total_cost_usdt != null
              ? `$${Number(summary.total_cost_usdt).toFixed(2)}`
              : summary.total_fees_usdt != null
                ? `$${Number(summary.total_fees_usdt).toFixed(2)}`
                : fmtPct(summary.total_cost_pct)
          }
          note={t('csMaptWorkbench.resultsView.kpiFundingObs', { val: fmtPct(fundingAudit.observed_ratio) })}
        />
      </Readout>

      <Panel
        title={t('csMaptWorkbench.resultsView.equityPanelTitle')}
        meta={t('csMaptWorkbench.resultsView.equityPanelMeta')}
        badge={<Tag tone="sim">{formatModeLabel(runMode, isEn)}</Tag>}
        marks
      >
        <MultiEquitySvg
          series={[
            {
              id: selectedRun.record_id,
              label: selectedRun.name || selectedRun.record_id,
              color: '#0462d3',
              points: eqCurve,
            },
          ]}
          mode="equity"
          emptyText={t('csMaptWorkbench.resultsView.equityEmpty')}
          showRangeControls
          rangePreset={rangePreset}
          onRangeChange={setRangePreset}
          hoverRatio={hoverRatio}
          onHoverRatioChange={setHoverRatio}
          height={250}
        />
      </Panel>

      <Panel
        title={t('csMaptWorkbench.resultsView.ddPanelTitle')}
        meta={t('csMaptWorkbench.resultsView.ddPanelMeta')}
      >
        <MultiEquitySvg
          series={[
            {
              id: `${selectedRun.record_id}-dd`,
              label: t('csMaptWorkbench.resultsView.ddLabel'),
              color: '#c22c44',
              points: eqCurve,
            },
          ]}
          mode="drawdown"
          emptyText={t('csMaptWorkbench.resultsView.ddEmpty')}
          rangePreset={rangePreset}
          hoverRatio={hoverRatio}
          onHoverRatioChange={setHoverRatio}
          height={150}
        />
      </Panel>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel
          title={t('csMaptWorkbench.resultsView.costPanelTitle')}
          meta={t('csMaptWorkbench.resultsView.costPanelMeta')}
        >
          <div className="space-y-2 text-[12px]">
            <div className="sf-wb-console-row">
              <span className="text-ink-2">{t('csMaptWorkbench.resultsView.costFee')}</span>
              <span className="font-code text-ink">
                {costBreakdown.fee_usdt != null
                  ? `$${Number(costBreakdown.fee_usdt).toFixed(2)}`
                  : fmtNum(summary.total_fees_usdt ?? summary.total_fee_usdt, 2)}
              </span>
            </div>
            <div className="sf-wb-console-row">
              <span className="text-ink-2">{t('csMaptWorkbench.resultsView.costSlip')}</span>
              <span className="font-code text-ink">
                {costBreakdown.slippage_usdt != null
                  ? `$${Number(costBreakdown.slippage_usdt).toFixed(2)}`
                  : fmtNum(summary.total_slippage_usdt, 2)}
              </span>
            </div>
            <div className="sf-wb-console-row">
              <span className="text-ink-2">{t('csMaptWorkbench.resultsView.costFunding')}</span>
              <span className="font-code text-ink">
                {costBreakdown.funding_usdt != null
                  ? `$${Number(costBreakdown.funding_usdt).toFixed(2)}`
                  : fmtNum(summary.total_funding_usdt, 2)}
              </span>
            </div>
            <div className="sf-wb-console-row">
              <span className="text-ink-2">{t('csMaptWorkbench.resultsView.costObsRatio')}</span>
              <span className="font-code text-ink">{fmtPct(fundingAudit.observed_ratio)}</span>
            </div>
            <div className="sf-wb-console-row">
              <span className="text-ink-2">{t('csMaptWorkbench.resultsView.costProxyRatio')}</span>
              <span className="font-code text-warn">{fmtPct(fundingAudit.proxy_ratio)}</span>
            </div>
          </div>
          {Array.isArray(selectedRun.disclosures) && selectedRun.disclosures.length > 0 && (
            <div className="mt-3 pt-2.5 border-t border-line-soft flex flex-wrap gap-1.5">
              {selectedRun.disclosures.map(d => (
                <Tag key={d} tone="neutral">
                  {formatDisclosureLabel(d, isEn)}
                </Tag>
              ))}
            </div>
          )}
        </Panel>

        <Panel
          title={
            strategyId === 'CS-MAPT-INTRA'
              ? t('csMaptWorkbench.resultsView.attrTitleIntra')
              : strategyId === 'CS-MAPT-EVT'
                ? t('csMaptWorkbench.resultsView.attrTitleEvt')
                : t('csMaptWorkbench.resultsView.attrTitleCs')
          }
        >
          {strategyId === 'CS-MAPT-INTRA' ? (
            <div className="space-y-3">
              <div className="sf-notice" data-tone="warn" data-testid="intra-kline-overlay-unavailable">
                <Info className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                <div className="text-[12px]">
                  <strong>{t('csMaptWorkbench.resultsView.intraKlineTitle')}</strong>:{' '}
                  {t('csMaptWorkbench.resultsView.intraKlineDesc')}
                </div>
              </div>
              {intraFunnel && (
                <div className="grid grid-cols-2 gap-2 text-[12px]">
                  {Object.entries(intraFunnel).map(([k, v]) => (
                    <div key={k} className="border border-line px-2.5 py-1.5 flex justify-between">
                      <span className="text-ink-2">{k}</span>
                      <span className="font-code font-medium text-ink">{String(v)}</span>
                    </div>
                  ))}
                </div>
              )}
              {intraExitCounts && (
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(intraExitCounts).map(([k, v]) => (
                    <Tag key={k} tone="neutral">
                      {k}: {v}
                    </Tag>
                  ))}
                </div>
              )}
              {symbolEntries.length > 0 && (
                <FactorAttributionBarsSvg
                  entries={symbolEntries}
                  emptyText={t('csMaptWorkbench.resultsView.symbolAttrEmpty')}
                />
              )}
            </div>
          ) : strategyId === 'CS-MAPT-EVT' && dualLedger ? (
            <div className="space-y-2.5 text-[12px]">
              <div className="flex items-center gap-2">
                {dualLedger.reconciled || (dualLedger.reconciliation as Record<string, unknown> | undefined)?.reconciled ? (
                  <Tag tone="up">
                    <CheckCircle2 className="h-3 w-3 inline mr-1" aria-hidden="true" />
                    {t('csMaptWorkbench.resultsView.dualReconciledPass')}
                  </Tag>
                ) : (
                  <Tag tone="down">{t('csMaptWorkbench.resultsView.dualReconciledFail')}</Tag>
                )}
              </div>
              <div className="grid grid-cols-2 gap-2">
                {Object.entries(dualLedger)
                  .filter(([k, v]) => k !== 'reconciled' && typeof v !== 'object')
                  .slice(0, 8)
                  .map(([k, v]) => (
                    <div key={k} className="border border-line px-2.5 py-1.5 flex justify-between">
                      <span className="text-ink-2 truncate">{k}</span>
                      <span className="font-code text-ink">
                        {typeof v === 'number' ? v.toFixed(4) : String(v)}
                      </span>
                    </div>
                  ))}
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              {factorEntries.length > 0 && (
                <div>
                  <div className="text-[11.5px] text-ink-3 mb-1.5">
                    {t('csMaptWorkbench.resultsView.factorContribLabel')}
                  </div>
                  <FactorAttributionBarsSvg
                    entries={factorEntries}
                    emptyText={t('csMaptWorkbench.resultsView.symbolAttrEmpty')}
                  />
                </div>
              )}
              <FactorAttributionBarsSvg
                entries={symbolEntries}
                emptyText={t('csMaptWorkbench.resultsView.symbolAttrEmpty')}
              />
            </div>
          )}
        </Panel>
      </div>

      <Panel
        title={t('csMaptWorkbench.resultsView.tradesPanelTitle')}
        meta={t('csMaptWorkbench.resultsView.tradesPanelMeta', { count: tradesPage?.total ?? 0 })}
        badge={
          <div className="flex items-center gap-2">
            <input
              type="text"
              className="sf-input text-[12px] py-0.5 w-32"
              placeholder={t('csMaptWorkbench.resultsView.tradeFilterPlaceholder')}
              value={tradeSymbolFilter}
              onChange={e => onTradeSymbolFilterChange(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter') onReloadTrades(tradeSymbolFilter);
              }}
            />
            <button
              type="button"
              className="sf-btn sf-btn-ghost sf-btn-sm"
              onClick={() => onReloadTrades(tradeSymbolFilter)}
            >
              {t('csMaptWorkbench.resultsView.filterBtn')}
            </button>
            <button
              type="button"
              className="sf-btn sf-btn-secondary sf-btn-sm"
              onClick={exportTradesCsv}
              disabled={!tradesPage || tradesPage.rows.length === 0}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('csMaptWorkbench.resultsView.exportCsvBtn')}</span>
            </button>
          </div>
        }
      >
        {!tradesPage || tradesPage.rows.length === 0 ? (
          <p className="sf-empty p-4">{t('csMaptWorkbench.resultsView.noTrades')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="sf-table text-[11.5px]">
              <thead>
                <tr>
                  {Object.keys(tradesPage.rows[0])
                    .slice(0, 10)
                    .map(col => (
                      <th key={col} className="font-code">
                        {col}
                      </th>
                    ))}
                </tr>
              </thead>
              <tbody>
                {tradesPage.rows.slice(0, 50).map((row, idx) => (
                  <tr key={idx}>
                    {Object.keys(tradesPage.rows[0])
                      .slice(0, 10)
                      .map(col => {
                        const val = row[col];
                        return (
                          <td key={col} className="font-code">
                            {typeof val === 'number' ? val.toFixed(4) : String(val ?? '--')}
                          </td>
                        );
                      })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
};
