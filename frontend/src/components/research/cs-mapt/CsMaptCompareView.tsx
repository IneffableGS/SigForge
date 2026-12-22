import React, { useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, CopyPlus, GitCompare, Grid3X3 } from 'lucide-react';

import type {
  CompareRunsResponse,
  CsMaptKind,
  CsMaptStrategyId,
  WorkbenchParamDef,
  WorkbenchRunDetail,
  WorkbenchRunItem,
} from '../../../api/csMaptWorkbench';
import { useI18n } from '../../../i18n';
import { Panel } from '../../ui/Panel';
import { Tag } from '../../ui/Tag';
import {
  MultiEquitySvg,
  SensitivityHeatmapSvg,
  type SensitivityGridResultItem,
  type SensitivityMetricKey,
} from './CsMaptCharts';
import {
  checkCompareCompatibility,
  formatModeLabel,
  formatRunStatusTag,
} from './csMaptDomainMeta';

interface CsMaptCompareViewProps {
  strategyId: CsMaptStrategyId;
  params: Record<string, unknown>;
  eligibleParams: WorkbenchParamDef[];
  runsList: WorkbenchRunItem[];
  selectedRun: WorkbenchRunDetail | null;
  gridEnabled: boolean;
  axis1Param: string;
  axis1Vals: string;
  axis2Param: string;
  axis2Vals: string;
  gridPointsCount: number;
  onGridEnabledChange: (enabled: boolean) => void;
  onAxis1ParamChange: (id: string) => void;
  onAxis1ValsChange: (raw: string) => void;
  onAxis2ParamChange: (id: string) => void;
  onAxis2ValsChange: (raw: string) => void;
  onOpenApprovalForGrid: () => void;
  compareBasket: { kind: CsMaptKind; record_id: string }[];
  compareResult: CompareRunsResponse | null;
  busy: boolean;
  onToggleCompareBasket: (run: WorkbenchRunItem) => void;
  onRunCompare: () => void;
  onClonePointAsDraft: (pointOverrides: Record<string, unknown>) => void;
}

function fmtPct(v: unknown): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '--';
  return `${(v * 100).toFixed(2)}%`;
}

function fmtNum(v: unknown, digits = 3): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '--';
  return v.toFixed(digits);
}

export const CsMaptCompareView: React.FC<CsMaptCompareViewProps> = ({
  strategyId,
  params,
  eligibleParams,
  runsList,
  selectedRun,
  gridEnabled,
  axis1Param,
  axis1Vals,
  axis2Param,
  axis2Vals,
  gridPointsCount,
  onGridEnabledChange,
  onAxis1ParamChange,
  onAxis1ValsChange,
  onAxis2ParamChange,
  onAxis2ValsChange,
  onOpenApprovalForGrid,
  compareBasket,
  compareResult,
  busy,
  onToggleCompareBasket,
  onRunCompare,
  onClonePointAsDraft,
}) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';
  const [metric, setMetric] = useState<SensitivityMetricKey>('sharpe');
  const [selectedCellIdx, setSelectedCellIdx] = useState<number | null>(null);
  const [diffOnlyParams, setDiffOnlyParams] = useState<boolean>(true);

  const res = (selectedRun?.result ?? null) as Record<string, unknown> | null;
  const gridResults = Array.isArray(res?.sensitivity_results)
    ? (res.sensitivity_results as SensitivityGridResultItem[])
    : [];

  const actualBaselinePoint = useMemo(() => {
    if (gridResults.length === 0) return null;
    const keys = Object.keys(gridResults[0].point || {});
    const sourceParams = selectedRun?.spec?.params ?? params;
    const base: Record<string, unknown> = {};
    for (const k of keys) {
      if (sourceParams[k] !== undefined) base[k] = sourceParams[k];
    }
    return Object.keys(base).length === keys.length ? base : null;
  }, [gridResults, selectedRun, params]);

  const stabilityStats = useMemo(() => {
    if (gridResults.length === 0) return null;
    const okCells = gridResults.filter(r => !r.status || r.status === 'DONE' || r.status === 'OK');
    const failedCount = gridResults.length - okCells.length;
    const vals = okCells
      .map(r => Number(r.summary?.[metric] ?? r.summary?.sharpe ?? r.summary?.delta_fz0))
      .filter(n => Number.isFinite(n));
    if (vals.length === 0) return { total: gridResults.length, ok: okCells.length, failed: failedCount, median: null, positivePct: null };
    const sorted = [...vals].sort((a, b) => a - b);
    const mid = Math.floor(sorted.length / 2);
    const median = sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid];
    const positivePct =
      metric === 'delta_fz0'
        ? (vals.filter(v => v < 0).length / vals.length) * 100
        : (vals.filter(v => v > 0).length / vals.length) * 100;
    return { total: gridResults.length, ok: okCells.length, failed: failedCount, median, positivePct };
  }, [gridResults, metric]);

  const selectedCell = selectedCellIdx != null ? gridResults[selectedCellIdx] ?? null : null;

  const compat = useMemo(
    () => (compareResult ? checkCompareCompatibility(compareResult.runs) : null),
    [compareResult],
  );

  const fusionComp = (res?.fusion_comparison ??
    compareResult?.runs.find(r => r.fusion_comparison)?.fusion_comparison ??
    null) as Record<string, Record<string, unknown>> | null;

  const axis1Meta = eligibleParams.find(p => p.id === axis1Param);
  const axis2Meta = eligibleParams.find(p => p.id === axis2Param);

  return (
    <div className="space-y-4">
      <Panel
        title={t('csMaptWorkbench.compareView.gridTitle')}
        meta={t('csMaptWorkbench.compareView.gridMeta')}
        badge={
          <Tag tone={gridPointsCount > 9 ? 'down' : gridEnabled ? 'sim' : 'neutral'}>
            {gridEnabled
              ? t('csMaptWorkbench.compareView.gridBadgeOn', { count: gridPointsCount })
              : t('csMaptWorkbench.compareView.gridBadgeOff')}
          </Tag>
        }
        marks
      >
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="inline-flex items-center gap-2 text-[12.5px] font-medium text-ink cursor-pointer">
              <input
                type="checkbox"
                checked={gridEnabled}
                onChange={e => onGridEnabledChange(e.target.checked)}
              />
              <span>{t('csMaptWorkbench.compareView.gridCheckbox')}</span>
            </label>
            {gridEnabled && (
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                disabled={gridPointsCount === 0 || gridPointsCount > 9}
                onClick={onOpenApprovalForGrid}
              >
                <Grid3X3 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t('csMaptWorkbench.compareView.gridSubmitBtn', { count: gridPointsCount })}</span>
              </button>
            )}
          </div>

          {gridEnabled && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 border border-line bg-surface-sunk p-3 text-[12px]">
              <div className="space-y-1.5">
                <div className="font-medium text-ink">{t('csMaptWorkbench.compareView.axis1Title')}</div>
                <select
                  className="sf-input w-full text-[12px]"
                  value={axis1Param}
                  onChange={e => onAxis1ParamChange(e.target.value)}
                >
                  <option value="">{t('csMaptWorkbench.compareView.axis1Select')}</option>
                  {eligibleParams.map(p => (
                    <option key={p.id} value={p.id}>
                      {isEn ? p.label_en : p.label_zh} ({p.math_symbol}) [{p.min ?? '?'}..{p.max ?? '?'}]
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  className="sf-input w-full font-code text-[12px]"
                  placeholder={
                    axis1Meta
                      ? t('csMaptWorkbench.compareView.axis1Placeholder', {
                          min: axis1Meta.min ?? '?',
                          max: axis1Meta.max ?? '?',
                          cur: String(params[axis1Meta.id] ?? axis1Meta.default),
                        })
                      : t('csMaptWorkbench.compareView.axis1DefaultPlaceholder')
                  }
                  value={axis1Vals}
                  onChange={e => onAxis1ValsChange(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <div className="font-medium text-ink">{t('csMaptWorkbench.compareView.axis2Title')}</div>
                <select
                  className="sf-input w-full text-[12px]"
                  value={axis2Param}
                  onChange={e => onAxis2ParamChange(e.target.value)}
                >
                  <option value="">{t('csMaptWorkbench.compareView.axis2Select')}</option>
                  {eligibleParams
                    .filter(p => p.id !== axis1Param)
                    .map(p => (
                      <option key={p.id} value={p.id}>
                        {isEn ? p.label_en : p.label_zh} ({p.math_symbol}) [{p.min ?? '?'}..{p.max ?? '?'}]
                      </option>
                    ))}
                </select>
                <input
                  type="text"
                  className="sf-input w-full font-code text-[12px]"
                  disabled={!axis2Param}
                  placeholder={
                    axis2Meta
                      ? t('csMaptWorkbench.compareView.axis2Placeholder', {
                          min: axis2Meta.min ?? '?',
                          max: axis2Meta.max ?? '?',
                        })
                      : t('csMaptWorkbench.compareView.axis2DisabledPlaceholder')
                  }
                  value={axis2Vals}
                  onChange={e => onAxis2ValsChange(e.target.value)}
                />
              </div>
              {gridPointsCount > 9 && (
                <div className="md:col-span-2 text-down font-medium">
                  {t('csMaptWorkbench.compareView.gridCapError', { count: gridPointsCount })}
                </div>
              )}
            </div>
          )}

          {gridResults.length > 0 ? (
            <div className="space-y-3 pt-2 border-t border-line-soft">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-[12px]">
                  <span className="font-medium text-ink">{t('csMaptWorkbench.compareView.metricLabel')}</span>
                  <div className="sf-wb-seg">
                    {(
                      [
                        ['sharpe', 'Sharpe'],
                        ['total_return', t('csMaptWorkbench.compareView.metricReturn')],
                        ['max_drawdown', t('csMaptWorkbench.compareView.metricDd')],
                        ['delta_fz0', 'ΔFZ0'],
                      ] as [SensitivityMetricKey, string][]
                    ).map(([k, lbl]) => (
                      <button key={k} type="button" data-active={metric === k} onClick={() => setMetric(k)}>
                        {lbl}
                      </button>
                    ))}
                  </div>
                </div>
                {stabilityStats && (
                  <div className="flex flex-wrap gap-2 text-[11.5px] font-code text-ink-2">
                    <span>
                      {t('csMaptWorkbench.compareView.statOk', {
                        ok: stabilityStats.ok,
                        total: stabilityStats.total,
                      })}
                    </span>
                    {stabilityStats.failed > 0 && (
                      <span className="text-down">
                        {t('csMaptWorkbench.compareView.statFail', { count: stabilityStats.failed })}
                      </span>
                    )}
                    {stabilityStats.median != null && (
                      <span>
                        {t('csMaptWorkbench.compareView.statMedian', { val: stabilityStats.median.toFixed(3) })}
                      </span>
                    )}
                    {stabilityStats.positivePct != null && (
                      <span>
                        {t('csMaptWorkbench.compareView.statPos', { pct: stabilityStats.positivePct.toFixed(0) })}
                      </span>
                    )}
                  </div>
                )}
              </div>

              <SensitivityHeatmapSvg
                results={gridResults}
                emptyText={t('csMaptWorkbench.compareView.noGridEmpty')}
                metric={metric}
                baselinePoint={actualBaselinePoint}
                selectedIndex={selectedCellIdx}
                onSelectResult={idx => setSelectedCellIdx(idx)}
              />

              {selectedCell && (
                <div className="border border-sim bg-sim-soft/40 p-3 flex flex-wrap items-center justify-between gap-3 text-[12px]">
                  <div className="space-y-1">
                    <div className="font-medium text-ink">
                      {t('csMaptWorkbench.compareView.selectedCellPrefix')}
                      <span className="font-code ml-1">
                        {Object.entries(selectedCell.point)
                          .map(([k, v]) => `${k}=${String(v)}`)
                          .join(' · ')}
                      </span>
                    </div>
                    <div className="font-code text-ink-2">
                      {t('csMaptWorkbench.compareView.selectedCellStats', {
                        status: selectedCell.status ?? '--',
                        sharpe: fmtNum(selectedCell.summary?.sharpe, 3),
                        ret: fmtPct(selectedCell.summary?.total_return),
                        dd: fmtPct(selectedCell.summary?.max_drawdown),
                      })}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="sf-btn sf-btn-action sf-btn-sm"
                    onClick={() => onClonePointAsDraft(selectedCell.point)}
                  >
                    <CopyPlus className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t('csMaptWorkbench.compareView.cloneCellBtn')}</span>
                  </button>
                </div>
              )}
            </div>
          ) : (
            <p className="text-[12.5px] text-ink-3">{t('csMaptWorkbench.compareView.noGridEmpty')}</p>
          )}
        </div>
      </Panel>

      <Panel
        title={t('csMaptWorkbench.compareView.multiTitle', { count: compareBasket.length })}
        meta={t('csMaptWorkbench.compareView.multiMeta')}
        badge={
          <button
            type="button"
            className="sf-btn sf-btn-action sf-btn-sm"
            disabled={compareBasket.length < 2 || busy}
            onClick={onRunCompare}
          >
            <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t('csMaptWorkbench.compareView.runCompareBtn')}</span>
          </button>
        }
        marks
      >
        {runsList.length === 0 ? (
          <p className="sf-empty">{t('csMaptWorkbench.compareView.noRunsEmpty')}</p>
        ) : (
          <div className="mb-3 flex flex-wrap gap-1.5">
            {runsList.map(r => {
              const selected = compareBasket.some(b => b.record_id === r.record_id);
              const st = formatRunStatusTag(r.state, isEn);
              return (
                <button
                  key={r.record_id}
                  type="button"
                  onClick={() => onToggleCompareBasket(r)}
                  className={`border px-2.5 py-1 text-[11.5px] font-code transition-colors cursor-pointer ${
                    selected
                      ? 'border-sim bg-sim-soft text-sim font-semibold'
                      : 'border-line bg-surface text-ink-2 hover:bg-surface-sunk'
                  }`}
                >
                  {selected ? '✓ ' : '+ '}
                  {r.record_id} · {r.name} ({formatModeLabel(r.mode, isEn)} · {st.label})
                </button>
              );
            })}
          </div>
        )}

        {compareResult && compat && (
          <div className="space-y-4 pt-3 border-t border-line-soft" data-testid="multi-run-compare-result">
            {compat.economicRankingAllowed ? (
              <div className="sf-notice" data-tone="up">
                <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                <div className="text-[12px]">
                  <strong>{t('csMaptWorkbench.compareView.sameContractTitle')}</strong>:{' '}
                  {t('csMaptWorkbench.compareView.sameContractDesc')}
                </div>
              </div>
            ) : (
              <div className="sf-notice" data-tone="warn" data-testid="compare-contract-mismatch-banner">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                <div className="text-[12px]">
                  <strong>{t('csMaptWorkbench.compareView.mismatchTitle')}</strong>:{' '}
                  {t('csMaptWorkbench.compareView.mismatchDesc', {
                    reasons: (isEn ? compat.mismatchesEn : compat.mismatchesZh).join('; '),
                  })}
                </div>
              </div>
            )}

            {compareResult.series.some(s => s.equity_curve.length >= 2) && (
              <MultiEquitySvg
                series={compareResult.series.map((s, idx) => ({
                  id: s.record_id,
                  label: s.label,
                  color: ['#0462d3', '#0d7a50', '#4e41bb', '#9a5c0a'][idx % 4],
                  points: s.equity_curve,
                }))}
                mode="equity"
                emptyText={t('csMaptWorkbench.compareView.noOverlayEquity')}
                showRangeControls
                height={220}
              />
            )}

            <div className="overflow-x-auto">
              <table className="sf-table text-[12px]">
                <thead>
                  <tr>
                    <th>{t('csMaptWorkbench.runs.colId')}</th>
                    <th>{t('csMaptWorkbench.runs.colName')}</th>
                    <th>{t('csMaptWorkbench.compareView.colTier')}</th>
                    <th className="text-right">{t('csMaptWorkbench.charts.colTotalReturn')}</th>
                    <th className="text-right">Sharpe / ΔFZ0</th>
                    <th className="text-right">{t('csMaptWorkbench.charts.colMaxDd')}</th>
                    <th className="text-right">{t('csMaptWorkbench.compareView.colDiffs')}</th>
                  </tr>
                </thead>
                <tbody>
                  {compareResult.runs.map(r => (
                    <tr key={r.record_id}>
                      <td className="font-code text-ink">{r.record_id}</td>
                      <td className="text-ink">{r.name}</td>
                      <td>
                        <Tag tone={r.mode === 'L2' ? 'sim' : 'tide'}>{formatModeLabel(r.mode, isEn)}</Tag>
                      </td>
                      <td className="font-code text-right">
                        {r.mode === 'L1' || r.mode === 'L1_RISK_CALIBRATION'
                          ? t('csMaptWorkbench.compareView.statsOnlyCell')
                          : fmtPct(r.summary?.total_return)}
                      </td>
                      <td className="font-code text-right">
                        {fmtNum(r.summary?.sharpe ?? r.summary?.delta_fz0, 3)}
                      </td>
                      <td className="font-code text-right">
                        {r.mode === 'L1' || r.mode === 'L1_RISK_CALIBRATION'
                          ? '--'
                          : fmtPct(r.summary?.max_drawdown)}
                      </td>
                      <td className="font-code text-right">
                        {t('csMaptWorkbench.compareView.diffCountCell', { count: r.diffs_vs_first.length })}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between text-[12px]">
                <span className="font-medium text-ink">{t('csMaptWorkbench.compareView.diffHeader')}</span>
                <label className="inline-flex items-center gap-1.5 cursor-pointer text-ink-2">
                  <input
                    type="checkbox"
                    checked={diffOnlyParams}
                    onChange={e => setDiffOnlyParams(e.target.checked)}
                  />
                  <span>{t('csMaptWorkbench.compareView.diffOnlyCheckbox')}</span>
                </label>
              </div>
              {compareResult.runs.slice(1).map(r => (
                <div key={r.record_id} className="border border-line p-2.5 text-[11.5px]">
                  <div className="font-code font-semibold text-ink mb-1.5">
                    {r.record_id} ({r.name}) vs {compareResult.runs[0].record_id}
                  </div>
                  {r.diffs_vs_first.length === 0 ? (
                    <span className="text-ink-3">{t('csMaptWorkbench.compareView.diffIdentical')}</span>
                  ) : (
                    <div className="space-y-1">
                      {r.diffs_vs_first.map(d => (
                        <div key={d.param_id} className="flex flex-wrap justify-between gap-2 border-b border-line-soft pb-1 last:border-b-0">
                          <span className="text-ink-2">
                            {isEn ? d.label_en : d.label_zh}{' '}
                            <code className="font-code text-ink-3">({d.param_id})</code>
                          </span>
                          <span className="font-code">
                            <span className="text-ink-3">{JSON.stringify(d.before)}</span> →{' '}
                            <span className="text-sim font-semibold">{JSON.stringify(d.after)}</span>
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </Panel>

      {strategyId === 'CS-MAPT-EVT' && (
        <Panel
          title={t('csMaptWorkbench.compareView.fusionTitle')}
          meta={t('csMaptWorkbench.compareView.fusionMeta')}
        >
          {!fusionComp ? (
            <p className="sf-empty">{t('csMaptWorkbench.compareView.fusionEmpty')}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="sf-table text-[12px]">
                <thead>
                  <tr>
                    <th>{t('csMaptWorkbench.compareView.colSleeve')}</th>
                    <th className="text-right">{t('csMaptWorkbench.charts.colTotalReturn')}</th>
                    <th className="text-right">Sharpe</th>
                    <th className="text-right">{t('csMaptWorkbench.charts.colMaxDd')}</th>
                    <th className="text-right">{t('csMaptWorkbench.compareView.colCostTurnover')}</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(fusionComp).map(([arm, payload]) => {
                    const stats = ((payload as Record<string, unknown>).summary ?? payload) as Record<string, unknown>;
                    return (
                      <tr key={arm}>
                        <td className="font-code font-semibold text-ink">{arm}</td>
                        <td className="font-code text-right">{fmtPct(stats.total_return)}</td>
                        <td className="font-code text-right">{fmtNum(stats.sharpe, 3)}</td>
                        <td className="font-code text-right">{fmtPct(stats.max_drawdown)}</td>
                        <td className="font-code text-right">
                          {fmtNum(stats.total_fees_usdt ?? stats.total_cost_usdt ?? stats.turnover, 2)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      )}
    </div>
  );
};
