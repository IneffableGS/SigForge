import React, { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, GitCompare, Scale, ShieldAlert } from 'lucide-react';

import type { WorkbenchParamDef } from '../../../api/csMaptWorkbench';
import { useI18n } from '../../../i18n';
import { Panel } from '../../ui/Panel';
import { Tag } from '../../ui/Tag';
import { CS_FACTOR_DUAL_META } from './csMaptDomainMeta';

interface CsFactorLabPanelProps {
  params: Record<string, unknown>;
  paramMap: Map<string, WorkbenchParamDef>;
  derivedValues: Record<string, unknown>;
  onUpdateParam: (paramId: string, val: unknown) => void;
  onJumpToHistoricalEvidence: () => void;
}

export const CsFactorLabPanel: React.FC<CsFactorLabPanelProps> = ({
  params,
  paramMap,
  derivedValues,
  onUpdateParam,
  onJumpToHistoricalEvidence,
}) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';
  const [expandedFactor, setExpandedFactor] = useState<string | null>(null);
  const [showVersionCompare, setShowVersionCompare] = useState<boolean>(false);

  const enabled = Array.isArray(params['cs.factors.enabled'])
    ? (params['cs.factors.enabled'] as string[])
    : [];
  const rawWeights = (params['cs.factors.weights'] as Record<string, number>) ?? {};
  const modelFamily = String(params['cs.model_family'] ?? 'CUSTOM_WEIGHTED');
  const normWeights = (derivedValues.normalized_factor_weights as Record<string, number>) ?? {};

  const portfolioShape = String(params['cs.portfolio_variant'] ?? 'LS');
  const pool = String(params['universe.pool'] ?? 'fixed_20');
  const poolN = pool === 'top12_liquid' ? 12 : 20;
  const qEnter = Number(params['cs.selection.entry_quantile'] ?? 0.3);
  const qKeep = Number(params['cs.selection.retain_quantile'] ?? 0.5);
  const nEnter = Math.max(1, Math.ceil(qEnter * poolN));
  const nRetain = Math.max(nEnter, Math.ceil(qKeep * poolN));
  const isTwoSided = portfolioShape === 'LS' || portfolioShape === 'BN';
  const overlapError = isTwoSided && 2 * nRetain > poolN;
  const usableEnabled = enabled.filter(f => f !== 'F4');
  const emptyFactorError = usableEnabled.length === 0;

  const toggleFactor = (fid: string) => {
    if (fid === 'F4') return;
    const next = enabled.includes(fid) ? enabled.filter(x => x !== fid) : [...enabled, fid];
    onUpdateParam('cs.factors.enabled', next);
  };

  const setWeight = (fid: string, rawVal: number) => {
    const safeVal = Number.isFinite(rawVal) ? Math.max(0, rawVal) : 0;
    onUpdateParam('cs.factors.weights', { ...rawWeights, [fid]: safeVal });
  };

  const normalizeWeights = () => {
    const active = enabled.filter(f => f !== 'F4');
    const total = active.reduce((acc, f) => acc + Math.max(0, Number(rawWeights[f] ?? 0)), 0);
    const next: Record<string, number> = { ...rawWeights };
    if (total <= 0) {
      const eq = active.length > 0 ? Number((1 / active.length).toFixed(4)) : 0;
      active.forEach(f => {
        next[f] = eq;
      });
    } else {
      active.forEach(f => {
        next[f] = Number((Math.max(0, Number(rawWeights[f] ?? 0)) / total).toFixed(4));
      });
    }
    onUpdateParam('cs.factors.weights', next);
  };

  const equalWeights = () => {
    const active = enabled.filter(f => f !== 'F4');
    const eq = active.length > 0 ? Number((1 / active.length).toFixed(4)) : 0;
    const next: Record<string, number> = { ...rawWeights };
    active.forEach(f => {
      next[f] = eq;
    });
    onUpdateParam('cs.factors.weights', next);
  };

  const effectivePct = (fid: string): number => {
    if (!enabled.includes(fid) || fid === 'F4') return 0;
    if (normWeights[fid] != null) return normWeights[fid] * 100;
    if (modelFamily === 'FIXED_MULTI_SCALE') {
      return usableEnabled.length > 0 ? 100 / usableEnabled.length : 0;
    }
    const sum = usableEnabled.reduce((a, f) => a + Math.max(0, Number(rawWeights[f] ?? 0)), 0);
    return sum > 0 ? (Math.max(0, Number(rawWeights[fid] ?? 0)) / sum) * 100 : 0;
  };

  const renderWindowParamControl = (paramId: string) => {
    const p = paramMap.get(paramId);
    if (!p) return null;
    const val = params[paramId] ?? p.default;
    if (p.type === 'enum' && p.options) {
      return (
        <select
          className="sf-input text-[12px] py-1"
          value={String(val)}
          onChange={e => onUpdateParam(paramId, e.target.value)}
        >
          {p.options.map(opt => (
            <option key={String(opt.value)} value={String(opt.value)} disabled={opt.blocked}>
              {isEn ? opt.label_en : opt.label_zh}
              {opt.blocked ? t('csMaptWorkbench.factorLab.optionBlockedSuffix') : ''}
            </option>
          ))}
        </select>
      );
    }
    return (
      <div className="flex items-center gap-1.5">
        <input
          type="number"
          className="sf-input font-code text-[12px] py-1 w-24"
          min={p.min ?? undefined}
          max={p.max ?? undefined}
          step={p.step ?? 1}
          value={Number(val)}
          onChange={e => onUpdateParam(paramId, Number(e.target.value))}
        />
        {p.unit && <span className="font-code text-[11px] text-ink-3">{p.unit}</span>}
        {p.min != null && p.max != null && (
          <span className="font-code text-[10.5px] text-ink-3">
            [{p.min}..{p.max}]
          </span>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      <Panel
        title={t('csMaptWorkbench.factorLab.title')}
        meta={t('csMaptWorkbench.factorLab.meta')}
        badge={
          <div className="flex flex-wrap items-center gap-1.5">
            <Tag tone="sim">cs_mapt_cs_runner/v1</Tag>
            <Tag tone="warn">{t('csMaptWorkbench.factorLab.unverifiedTag')}</Tag>
          </div>
        }
        marks
      >
        <div className="sf-notice mb-3" data-tone="warn" data-testid="cs-factor-version-isolation-banner">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="flex-1 text-[12px] leading-relaxed">
            <div className="font-medium text-ink">{t('csMaptWorkbench.factorLab.isolationTitle')}</div>
            <div className="text-ink-2 mt-0.5">{t('csMaptWorkbench.factorLab.isolationDesc')}</div>
            <div className="mt-2 flex flex-wrap gap-2">
              <button
                type="button"
                data-testid="toggle-factor-version-diff"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                onClick={() => setShowVersionCompare(v => !v)}
              >
                <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {showVersionCompare
                    ? t('csMaptWorkbench.factorLab.hideDiff')
                    : t('csMaptWorkbench.factorLab.showDiff')}
                </span>
              </button>
              <button type="button" className="sf-btn sf-btn-ghost sf-btn-sm" onClick={onJumpToHistoricalEvidence}>
                {t('csMaptWorkbench.factorLab.jumpHistorical')}
              </button>
            </div>
          </div>
        </div>

        {showVersionCompare && (
          <div className="mb-4 border border-line bg-surface-sunk p-3" data-testid="cs-factor-version-compare-table">
            <div className="flex items-center justify-between gap-2 mb-2">
              <span className="text-[12.5px] font-medium text-ink">{t('csMaptWorkbench.factorLab.diffHeader')}</span>
              <Tag tone="warn">{t('csMaptWorkbench.factorLab.diffBadge')}</Tag>
            </div>
            <div className="overflow-x-auto">
              <table className="sf-table text-[11.5px]">
                <thead>
                  <tr>
                    <th>{t('csMaptWorkbench.factorLab.colId')}</th>
                    <th>{t('csMaptWorkbench.factorLab.colCurrentVer')}</th>
                    <th>{t('csMaptWorkbench.factorLab.colArchivedVer')}</th>
                    <th>{t('csMaptWorkbench.factorLab.colDrift')}</th>
                  </tr>
                </thead>
                <tbody>
                  {CS_FACTOR_DUAL_META.map(f => (
                    <tr key={f.id}>
                      <td className="font-code font-semibold">{f.id}</td>
                      <td>
                        <div className="font-medium text-ink">{isEn ? f.currentNameEn : f.currentNameZh}</div>
                        <div className="font-code text-[11px] text-ink-2">{f.currentFormula}</div>
                      </td>
                      <td>
                        <div className="font-medium text-ink-2">{isEn ? f.archivedNameEn : f.archivedNameZh}</div>
                        <div className="font-code text-[11px] text-ink-3">{f.archivedFormula}</div>
                      </td>
                      <td className="text-ink-2">{isEn ? f.driftSummaryEn : f.driftSummaryZh}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {emptyFactorError && (
          <div className="sf-notice mb-3" data-tone="down" role="alert" data-testid="cs-empty-factors-error">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="text-[12.5px]">
              <strong>{t('csMaptWorkbench.factorLab.emptyErrorTitle')}</strong>:{' '}
              {t('csMaptWorkbench.factorLab.emptyErrorDesc')}
            </div>
          </div>
        )}

        <div className="mb-3 space-y-2 border border-line bg-surface-sunk p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-[12px]">
              <span className="font-medium text-ink">
                {t('csMaptWorkbench.factorLab.weightTitle', { count: usableEnabled.length })}
              </span>
              <Tag tone="neutral">
                {modelFamily === 'CUSTOM_WEIGHTED'
                  ? t('csMaptWorkbench.factorLab.modelFamilyCustom')
                  : t('csMaptWorkbench.factorLab.modelFamilyFixed')}
              </Tag>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {modelFamily !== 'CUSTOM_WEIGHTED' && (
                <button
                  type="button"
                  className="sf-btn sf-btn-ghost sf-btn-sm"
                  onClick={() => onUpdateParam('cs.model_family', 'CUSTOM_WEIGHTED')}
                >
                  {t('csMaptWorkbench.factorLab.switchToCustom')}
                </button>
              )}
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                onClick={normalizeWeights}
                disabled={modelFamily !== 'CUSTOM_WEIGHTED'}
              >
                <Scale className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t('csMaptWorkbench.factorLab.normalizeBtn')}</span>
              </button>
              <button
                type="button"
                className="sf-btn sf-btn-ghost sf-btn-sm"
                onClick={equalWeights}
                disabled={modelFamily !== 'CUSTOM_WEIGHTED'}
              >
                {t('csMaptWorkbench.factorLab.equalBtn')}
              </button>
            </div>
          </div>

          <div className="flex h-3 w-full overflow-hidden border border-line bg-surface" aria-label="Normalized weight distribution">
            {CS_FACTOR_DUAL_META.map(f => {
              const pct = effectivePct(f.id);
              if (pct <= 0) return null;
              return (
                <div
                  key={f.id}
                  style={{ width: `${pct.toFixed(2)}%`, backgroundColor: f.color }}
                  title={`${f.id} ${isEn ? f.currentNameEn : f.currentNameZh}: ${pct.toFixed(1)}%`}
                />
              );
            })}
          </div>
          <div className="flex flex-wrap gap-3 text-[11px] font-code text-ink-2">
            {CS_FACTOR_DUAL_META.filter(f => effectivePct(f.id) > 0).map(f => (
              <span key={f.id} className="inline-flex items-center gap-1">
                <span className="inline-block h-2 w-2" style={{ backgroundColor: f.color }} />
                {f.id} {effectivePct(f.id).toFixed(1)}%
              </span>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto border border-line">
          <table className="sf-table text-[12px]" data-testid="cs-factor-lab-table">
            <thead>
              <tr>
                <th className="w-12 text-center">{t('csMaptWorkbench.factorLab.colEnable')}</th>
                <th>{t('csMaptWorkbench.factorLab.colFactor')}</th>
                <th>{t('csMaptWorkbench.factorLab.colFormula')}</th>
                <th className="text-right">{t('csMaptWorkbench.factorLab.colRawWeight')}</th>
                <th className="text-right">{t('csMaptWorkbench.factorLab.colEffWeight')}</th>
                <th className="text-right">{t('csMaptWorkbench.factorLab.colL1Status')}</th>
                <th className="text-right">{t('csMaptWorkbench.factorLab.colParam')}</th>
              </tr>
            </thead>
            <tbody>
              {CS_FACTOR_DUAL_META.map(f => {
                const isOn = enabled.includes(f.id) && !f.blocked;
                const isExpanded = expandedFactor === f.id;
                const rawW = Number(rawWeights[f.id] ?? 0);
                const effPct = effectivePct(f.id);
                const winParam = f.currentWindowParamId ? paramMap.get(f.currentWindowParamId) : null;
                return (
                  <React.Fragment key={f.id}>
                    <tr className={f.blocked ? 'bg-down-soft/40 opacity-80' : isOn ? '' : 'opacity-65'}>
                      <td className="text-center">
                        <input
                          type="checkbox"
                          aria-label={`Enable ${f.id}`}
                          checked={isOn}
                          disabled={f.blocked}
                          onChange={() => toggleFactor(f.id)}
                        />
                      </td>
                      <td>
                        <div className="flex items-center gap-1.5">
                          <span className="inline-block h-2.5 w-2.5 shrink-0" style={{ backgroundColor: f.color }} />
                          <span className="font-code font-semibold text-ink">{f.id}</span>
                          <span className="font-medium text-ink">{isEn ? f.currentNameEn : f.currentNameZh}</span>
                          {f.blocked && <Tag tone="down">{t('csMaptWorkbench.factorLab.blockedBadge')}</Tag>}
                        </div>
                        <div className="mt-0.5 text-[11px] text-ink-3">
                          {isEn ? f.currentDataDepEn : f.currentDataDepZh}
                        </div>
                      </td>
                      <td>
                        <div className="font-code text-[11px] text-ink-2">{f.currentFormula}</div>
                        {f.blocked && (f.blockerReasonZh || f.blockerReasonEn) && (
                          <div className="text-[11px] text-down mt-0.5">
                            {isEn ? f.blockerReasonEn : f.blockerReasonZh}
                          </div>
                        )}
                      </td>
                      <td className="text-right">
                        {f.blocked ? (
                          <span className="font-code text-ink-3">--</span>
                        ) : (
                          <input
                            type="number"
                            aria-label={`${f.id} weight`}
                            step={0.05}
                            min={0}
                            max={10}
                            disabled={!isOn || modelFamily !== 'CUSTOM_WEIGHTED'}
                            className="sf-input w-20 text-right font-code text-[12px] py-0.5"
                            value={rawW}
                            onChange={e => setWeight(f.id, Number(e.target.value))}
                          />
                        )}
                      </td>
                      <td className="font-code text-right text-ink">{isOn ? `${effPct.toFixed(1)}%` : '--'}</td>
                      <td className="text-right">
                        {f.blocked ? (
                          <Tag tone="down">{t('csMaptWorkbench.factorLab.missingPitTag')}</Tag>
                        ) : (
                          <Tag tone="neutral">{t('csMaptWorkbench.factorLab.unverifiedCell')}</Tag>
                        )}
                      </td>
                      <td className="text-right">
                        {winParam ? (
                          <button
                            type="button"
                            className="sf-btn sf-btn-ghost sf-btn-sm"
                            onClick={() => setExpandedFactor(isExpanded ? null : f.id)}
                          >
                            {isExpanded ? (
                              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                            ) : (
                              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                            )}
                            <span className="font-code text-[11px]">
                              {String(params[winParam.id] ?? winParam.default)}
                              {winParam.unit ? winParam.unit : ''}
                            </span>
                          </button>
                        ) : (
                          <span className="font-code text-[11px] text-ink-3">--</span>
                        )}
                      </td>
                    </tr>
                    {isExpanded && winParam && (
                      <tr className="bg-surface-sunk">
                        <td colSpan={7} className="px-4 py-2.5">
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div>
                              <div className="text-[12px] font-medium text-ink">
                                {isEn ? winParam.label_en : winParam.label_zh}{' '}
                                <span className="font-code text-[11px] text-ink-3">({winParam.math_symbol})</span>
                              </div>
                              <div className="text-[11.5px] text-ink-2">{winParam.description_zh}</div>
                            </div>
                            {renderWindowParamControl(winParam.id)}
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>

        {paramMap.get('cs.factors.winsor_z') && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line-soft pt-3 text-[12px]">
            <div>
              <span className="font-medium text-ink">{t('csMaptWorkbench.factorLab.winsorTitle')}</span>
              <span className="ml-2 text-ink-3">{t('csMaptWorkbench.factorLab.winsorHint')}</span>
            </div>
            {renderWindowParamControl('cs.factors.winsor_z')}
          </div>
        )}
      </Panel>

      <Panel
        title={t('csMaptWorkbench.factorLab.hystTitle')}
        meta={t('csMaptWorkbench.factorLab.hystMeta', { poolN, shape: portfolioShape, nEnter, nRetain })}
        badge={
          overlapError ? (
            <Tag tone="down">{t('csMaptWorkbench.factorLab.hystOverlapBadge')}</Tag>
          ) : (
            <Tag tone="up">{t('csMaptWorkbench.factorLab.hystValidBadge')}</Tag>
          )
        }
      >
        {overlapError && (
          <div className="sf-notice mb-3" data-tone="down" role="alert" data-testid="cs-hysteresis-overlap-error">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="text-[12.5px]">
              <strong>{t('csMaptWorkbench.factorLab.hystOverlapTitle')}</strong>:{' '}
              {t('csMaptWorkbench.factorLab.hystOverlapDesc', {
                qKeep: (qKeep * 100).toFixed(0),
                poolN,
                nRetain,
                doubleRetain: 2 * nRetain,
              })}
            </div>
          </div>
        )}

        <div className="space-y-2.5">
          <div className="grid gap-1" style={{ gridTemplateColumns: `repeat(${poolN}, minmax(0, 1fr))` }}>
            {Array.from({ length: poolN }, (_, i) => {
              const rank = i + 1;
              const inLongEnter = rank <= nEnter;
              const inLongKeep = !inLongEnter && rank <= nRetain;
              const inShortEnter = isTwoSided && rank > poolN - nEnter;
              const inShortKeep = isTwoSided && !inShortEnter && rank > poolN - nRetain;
              const overlapCell = (inLongEnter || inLongKeep) && (inShortEnter || inShortKeep);

              let bg = 'bg-surface-sunk text-ink-3 border-line';
              if (overlapCell) bg = 'bg-down text-white border-down font-semibold';
              else if (inLongEnter) bg = 'bg-up text-white border-up font-semibold';
              else if (inLongKeep) bg = 'bg-up-soft text-up border-up';
              else if (inShortEnter) bg = 'bg-down text-white border-down font-semibold';
              else if (inShortKeep) bg = 'bg-down-soft text-down border-down';

              return (
                <div
                  key={rank}
                  title={`Rank #${rank}`}
                  className={`h-7 border flex items-center justify-center font-code text-[10.5px] ${bg}`}
                >
                  {rank}
                </div>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-ink-2">
            <div className="flex flex-wrap gap-3">
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 bg-up inline-block" />{' '}
                {t('csMaptWorkbench.factorLab.legendLongEnter', { n: nEnter, pct: (qEnter * 100).toFixed(0) })}
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 bg-up-soft border border-up inline-block" />{' '}
                {t('csMaptWorkbench.factorLab.legendLongKeep', { n: nRetain, pct: (qKeep * 100).toFixed(0) })}
              </span>
              {isTwoSided && (
                <>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2.5 w-2.5 bg-down-soft border border-down inline-block" />{' '}
                    {t('csMaptWorkbench.factorLab.legendShortKeep', { n: nRetain })}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2.5 w-2.5 bg-down inline-block" />{' '}
                    {t('csMaptWorkbench.factorLab.legendShortEnter', { n: nEnter })}
                  </span>
                </>
              )}
            </div>
            <span className="font-code text-ink-3">
              {t('csMaptWorkbench.factorLab.neutralBuffer', {
                count: Math.max(0, poolN - (isTwoSided ? 2 * nRetain : nRetain)),
              })}
            </span>
          </div>
        </div>
      </Panel>
    </div>
  );
};
