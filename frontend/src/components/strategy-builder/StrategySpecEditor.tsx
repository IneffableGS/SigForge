import React, { useState } from 'react';
import { Plus, RotateCcw, Save, Trash2 } from 'lucide-react';
import { useI18n } from '../../i18n';
import type {
  BuiltinField,
  ComparatorOp,
  ConditionClause,
  ConditionGroup,
  ConditionNode,
  IndicatorCatalogItem,
  IndicatorKind,
  OperandRef,
  SpecDiffEntry,
  StrategySpecV1,
  SupportedTimeframe,
} from '../../utils/strategyBuilderApi';

interface Props {
  draft: StrategySpecV1;
  dirty: boolean;
  saving: boolean;
  catalogIndicators: IndicatorCatalogItem[];
  supportedSymbols: string[];
  supportedTimeframes: SupportedTimeframe[];
  diffsFromPrev: SpecDiffEntry[];
  onChange: (next: StrategySpecV1) => void;
  onSaveVersion: () => void;
  onResetDraft: () => void;
}

const BUILTIN_FIELDS: BuiltinField[] = ['close', 'open', 'high', 'low', 'volume', 'funding_rate'];
const COMPARATORS: ComparatorOp[] = ['>', '>=', '<', '<=', 'cross_above', 'cross_below'];

function cloneSpec(spec: StrategySpecV1): StrategySpecV1 {
  return JSON.parse(JSON.stringify(spec)) as StrategySpecV1;
}

function defaultClause(indId?: string): ConditionClause {
  return {
    kind: 'clause',
    id: `cl_${Date.now().toString(36)}_${Math.floor(Math.random() * 99)}`,
    left: { type: 'field', field: 'close' },
    op: '>',
    right: indId ? { type: 'indicator', id: indId } : { type: 'constant', value: 0 },
  };
}

interface OperandEditorProps {
  value: OperandRef;
  indicatorIds: string[];
  onChange: (next: OperandRef) => void;
  labels: { indicator: string; field: string; constant: string };
}

const OperandEditor: React.FC<OperandEditorProps> = ({ value, indicatorIds, onChange, labels }) => {
  return (
    <div className="flex items-center gap-1 min-w-0">
      <select
        className="sf-input text-[11px] py-1 px-1.5 w-[76px]"
        value={value.type}
        onChange={e => {
          const t = e.target.value as OperandRef['type'];
          if (t === 'indicator') onChange({ type: 'indicator', id: indicatorIds[0] || 'ema_fast' });
          else if (t === 'field') onChange({ type: 'field', field: 'close' });
          else onChange({ type: 'constant', value: 0 });
        }}
      >
        <option value="indicator">{labels.indicator}</option>
        <option value="field">{labels.field}</option>
        <option value="constant">{labels.constant}</option>
      </select>

      {value.type === 'indicator' && (
        <select
          className="sf-input text-[11px] font-code py-1 px-1.5 min-w-[96px]"
          value={value.id}
          onChange={e => onChange({ type: 'indicator', id: e.target.value })}
        >
          {indicatorIds.map(id => (
            <option key={id} value={id}>
              {id}
            </option>
          ))}
          {!indicatorIds.includes(value.id) && <option value={value.id}>{value.id}</option>}
        </select>
      )}

      {value.type === 'field' && (
        <select
          className="sf-input text-[11px] font-code py-1 px-1.5 min-w-[84px]"
          value={value.field}
          onChange={e => onChange({ type: 'field', field: e.target.value as BuiltinField })}
        >
          {BUILTIN_FIELDS.map(f => (
            <option key={f} value={f}>
              {f}
            </option>
          ))}
        </select>
      )}

      {value.type === 'constant' && (
        <input
          type="number"
          step="any"
          className="sf-input text-[11px] font-code tabular-nums py-1 px-1.5 w-[76px]"
          value={Number.isFinite(value.value) ? value.value : 0}
          onChange={e => onChange({ type: 'constant', value: Number(e.target.value) })}
        />
      )}
    </div>
  );
};

interface ConditionBranchProps {
  title: string;
  node: ConditionNode | null;
  indicatorIds: string[];
  onChange: (next: ConditionNode | null) => void;
}

const ConditionBranchEditor: React.FC<ConditionBranchProps> = ({ title, node, indicatorIds, onChange }) => {
  const { t } = useI18n();
  const operandLabels = {
    indicator: t('strategyBuilder.editor.operandIndicator'),
    field: t('strategyBuilder.editor.operandField'),
    constant: t('strategyBuilder.editor.operandConstant'),
  };

  const renderNode = (
    cur: ConditionNode,
    replace: (updated: ConditionNode | null) => void,
    depth = 0,
  ): React.ReactNode => {
    if (cur.kind === 'clause') {
      return (
        <div
          key={cur.id}
          className="flex flex-wrap items-center justify-between gap-2 border border-line bg-paper px-2.5 py-1.5"
        >
          <div className="flex flex-wrap items-center gap-1.5">
            <OperandEditor
              value={cur.left}
              indicatorIds={indicatorIds}
              labels={operandLabels}
              onChange={left => replace({ ...cur, left })}
            />
            <select
              className="sf-input text-[11px] font-code py-1 px-1.5"
              value={cur.op}
              onChange={e => replace({ ...cur, op: e.target.value as ComparatorOp })}
            >
              {COMPARATORS.map(op => (
                <option key={op} value={op}>
                  {op}
                </option>
              ))}
            </select>
            <OperandEditor
              value={cur.right}
              indicatorIds={indicatorIds}
              labels={operandLabels}
              onChange={right => replace({ ...cur, right })}
            />
          </div>
          <div className="flex items-center gap-2">
            {cur.sourceQuote && (
              <span
                className="text-[11px] text-ink-3 max-w-[220px] truncate font-code"
                title={cur.sourceQuote}
              >
                "{cur.sourceQuote}"
              </span>
            )}
            <button
              type="button"
              onClick={() => replace(null)}
              className="sf-btn sf-btn-sm sf-btn-secondary"
              aria-label={t('strategyBuilder.editor.remove')}
            >
              <Trash2 className="w-3 h-3" aria-hidden="true" />
            </button>
          </div>
        </div>
      );
    }

    const group = cur as ConditionGroup;
    return (
      <div
        key={group.id}
        className={`space-y-1.5 ${depth > 0 ? 'pl-3 border-l border-line-strong' : ''}`}
      >
        <div className="flex items-center justify-between gap-2">
          <select
            className="sf-input text-[11px] py-0.5 px-2 w-auto"
            value={group.op}
            onChange={e => replace({ ...group, op: e.target.value as 'AND' | 'OR' })}
          >
            <option value="AND">{t('strategyBuilder.editor.groupOpAnd')}</option>
            <option value="OR">{t('strategyBuilder.editor.groupOpOr')}</option>
          </select>
          <button
            type="button"
            className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
            onClick={() => replace({ ...group, children: [...group.children, defaultClause(indicatorIds[0])] })}
          >
            <Plus className="w-3 h-3" aria-hidden="true" />
            <span>{t('strategyBuilder.editor.addClause')}</span>
          </button>
        </div>
        <div className="space-y-1.5">
          {group.children.map((child, idx) =>
            renderNode(
              child,
              updated => {
                const nextChildren = [...group.children];
                if (updated === null) nextChildren.splice(idx, 1);
                else nextChildren[idx] = updated;
                if (nextChildren.length === 0) replace(null);
                else replace({ ...group, children: nextChildren });
              },
              depth + 1,
            ),
          )}
        </div>
      </div>
    );
  };

  const addClauseToBranch = () => {
    const newCl = defaultClause(indicatorIds[0]);
    if (!node) {
      onChange({ kind: 'group', id: `grp_${Date.now().toString(36)}`, op: 'AND', children: [newCl] });
      return;
    }
    if (node.kind === 'group') {
      onChange({ ...node, children: [...node.children, newCl] });
    } else {
      onChange({ kind: 'group', id: `grp_${Date.now().toString(36)}`, op: 'AND', children: [node, newCl] });
    }
  };

  return (
    <div className="border border-line bg-surface p-3 space-y-2">
      <div className="flex items-center justify-between gap-2 border-b border-line pb-1.5">
        <div className="text-[12px] font-medium text-ink">{title}</div>
        {!node && (
          <button
            type="button"
            className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
            onClick={addClauseToBranch}
          >
            <Plus className="w-3 h-3" aria-hidden="true" />
            <span>{t('strategyBuilder.editor.addClause')}</span>
          </button>
        )}
      </div>
      {node ? (
        renderNode(node, onChange, 0)
      ) : (
        <p className="text-[12px] text-ink-3">{t('strategyBuilder.editor.noRuleSet')}</p>
      )}
    </div>
  );
};

export const StrategySpecEditor: React.FC<Props> = ({
  draft,
  dirty,
  saving,
  catalogIndicators,
  supportedSymbols,
  supportedTimeframes,
  diffsFromPrev,
  onChange,
  onSaveVersion,
  onResetDraft,
}) => {
  const { t, locale } = useI18n();
  const [tab, setTab] = useState<'rules' | 'risk' | 'json'>('rules');

  const indicatorIds = draft.indicators.map(i => i.id);

  const patch = (mutator: (next: StrategySpecV1) => void) => {
    const next = cloneSpec(draft);
    mutator(next);
    onChange(next);
  };

  const addIndicator = () => {
    const baseKind: IndicatorKind = 'ema';
    const meta = catalogIndicators.find(i => i.kind === baseKind);
    const id = `ind_${draft.indicators.length + 1}`;
    patch(next => {
      next.indicators.push({
        id,
        kind: baseKind,
        params: meta ? { ...meta.defaultParams } : { period: 20 },
      });
    });
  };

  const toggleSymbol = (sym: string) => {
    patch(next => {
      const exists = next.symbols.includes(sym);
      if (exists && next.symbols.length > 1) {
        next.symbols = next.symbols.filter(s => s !== sym);
      } else if (!exists && next.symbols.length < 12) {
        next.symbols = [...next.symbols, sym];
      }
    });
  };

  return (
    <div className="border border-line bg-surface-2 p-3 space-y-3">
      {/* Tabs + Dirty Save Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2">
        <div className="flex flex-wrap items-center gap-1.5" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'rules'}
            onClick={() => setTab('rules')}
            className={`sf-btn sf-btn-sm whitespace-nowrap ${tab === 'rules' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
          >
            {t('strategyBuilder.editor.tabRules')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'risk'}
            onClick={() => setTab('risk')}
            className={`sf-btn sf-btn-sm whitespace-nowrap ${tab === 'risk' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
          >
            {t('strategyBuilder.editor.tabRisk')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'json'}
            onClick={() => setTab('json')}
            className={`sf-btn sf-btn-sm whitespace-nowrap ${tab === 'json' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
          >
            {t('strategyBuilder.editor.tabJson')}
          </button>
        </div>

        {dirty && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] text-warn font-medium">{t('strategyBuilder.editor.unsavedHint')}</span>
            <button
              type="button"
              onClick={onResetDraft}
              disabled={saving}
              className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
            >
              <RotateCcw className="w-3 h-3" aria-hidden="true" />
              <span>{t('strategyBuilder.editor.resetBtn')}</span>
            </button>
            <button
              type="button"
              onClick={onSaveVersion}
              disabled={saving}
              className="sf-btn sf-btn-sm sf-btn-action whitespace-nowrap"
            >
              <Save className="w-3 h-3" aria-hidden="true" />
              <span>{saving ? t('strategyBuilder.editor.savingVersion') : t('strategyBuilder.editor.saveVersionBtn')}</span>
            </button>
          </div>
        )}
      </div>

      {/* TAB 1: Rules & Indicators */}
      {tab === 'rules' && (
        <div className="space-y-3">
          {/* Core Metadata Row */}
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 bg-surface border border-line p-2.5">
            <label className="space-y-1 sm:col-span-2">
              <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.strategyName')}</span>
              <input
                type="text"
                className="sf-input w-full text-[12px]"
                value={draft.name}
                onChange={e => patch(n => { n.name = e.target.value; })}
              />
            </label>
            <label className="space-y-1">
              <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.timeframe')}</span>
              <select
                className="sf-input w-full text-[12px] font-code"
                value={draft.timeframe}
                onChange={e => patch(n => { n.timeframe = e.target.value as SupportedTimeframe; })}
              >
                {supportedTimeframes.map(tf => (
                  <option key={tf} value={tf}>{tf}</option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.direction')}</span>
              <select
                className="sf-input w-full text-[12px]"
                value={draft.direction}
                onChange={e => patch(n => { n.direction = e.target.value as StrategySpecV1['direction']; })}
              >
                <option value="LONG_ONLY">{t('strategyBuilder.editor.dirLongOnly')}</option>
                <option value="SHORT_ONLY">{t('strategyBuilder.editor.dirShortOnly')}</option>
                <option value="LONG_SHORT">{t('strategyBuilder.editor.dirLongShort')}</option>
              </select>
            </label>
          </div>

          {draft.archetype === 'CROSS_SECTIONAL_PORTFOLIO' && draft.crossSectional ? (
            <div className="border border-line bg-surface p-3 space-y-3">
              <div className="text-[12px] font-medium text-ink border-b border-line pb-1.5">
                {t('strategyBuilder.editor.csConfigTitle')}
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                <label className="space-y-1">
                  <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.csMode')}</span>
                  <select
                    className="sf-input w-full text-[12px]"
                    value={draft.crossSectional.mode}
                    onChange={e =>
                      patch(n => {
                        if (n.crossSectional) {
                          n.crossSectional.mode = e.target.value as 'ZSCORE_MEAN_REVERSION' | 'MULTI_FACTOR_RANK';
                        }
                      })
                    }
                  >
                    <option value="ZSCORE_MEAN_REVERSION">{t('strategyBuilder.editor.csModeZscore')}</option>
                    <option value="MULTI_FACTOR_RANK">{t('strategyBuilder.editor.csModeMultiFactor')}</option>
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.csRebalanceBars')}</span>
                  <input
                    type="number"
                    min={1}
                    max={168}
                    className="sf-input w-full text-[12px] font-code tabular-nums"
                    value={draft.crossSectional.rebalanceEveryBars}
                    onChange={e =>
                      patch(n => {
                        if (n.crossSectional) n.crossSectional.rebalanceEveryBars = Math.max(1, Number(e.target.value) || 1);
                      })
                    }
                  />
                </label>
                <label className="space-y-1">
                  <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.csWeighting')}</span>
                  <select
                    className="sf-input w-full text-[12px]"
                    value={draft.crossSectional.weighting}
                    onChange={e =>
                      patch(n => {
                        if (n.crossSectional) n.crossSectional.weighting = e.target.value as 'EQUAL' | 'INVERSE_VOL';
                      })
                    }
                  >
                    <option value="EQUAL">{t('strategyBuilder.editor.csWeightEqual')}</option>
                    <option value="INVERSE_VOL">{t('strategyBuilder.editor.csWeightInvVol')}</option>
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.csZEntry')}</span>
                  <input
                    type="number"
                    step="0.1"
                    className="sf-input w-full text-[12px] font-code tabular-nums"
                    value={draft.crossSectional.zscoreEntryThreshold}
                    onChange={e =>
                      patch(n => {
                        if (n.crossSectional) n.crossSectional.zscoreEntryThreshold = Number(e.target.value) || 0;
                      })
                    }
                  />
                </label>
                <label className="space-y-1">
                  <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.csZExit')}</span>
                  <input
                    type="number"
                    step="0.1"
                    className="sf-input w-full text-[12px] font-code tabular-nums"
                    value={draft.crossSectional.zscoreExitThreshold}
                    onChange={e =>
                      patch(n => {
                        if (n.crossSectional) n.crossSectional.zscoreExitThreshold = Number(e.target.value) || 0;
                      })
                    }
                  />
                </label>
                <label className="space-y-1">
                  <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.csTopBottom')}</span>
                  <input
                    type="number"
                    step="0.05"
                    min="0.1"
                    max="0.5"
                    className="sf-input w-full text-[12px] font-code tabular-nums"
                    value={draft.crossSectional.topBottomFraction}
                    onChange={e =>
                      patch(n => {
                        if (n.crossSectional) n.crossSectional.topBottomFraction = Number(e.target.value) || 0.25;
                      })
                    }
                  />
                </label>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-[12px] border-collapse">
                  <thead>
                    <tr className="border-b border-line text-left text-[11px] text-ink-3">
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.csFactorKind')}</th>
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.csFactorWeight')}</th>
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.csFactorLookback')}</th>
                      <th className="py-1.5 font-normal">{t('strategyBuilder.editor.indSource')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {draft.crossSectional.factors.map((f, idx) => (
                      <tr key={f.id} className="border-b border-line/60">
                        <td className="py-1.5 pr-2 font-code text-ink">{f.kind}</td>
                        <td className="py-1.5 pr-2">
                          <input
                            type="number"
                            step="0.05"
                            className="sf-input text-[11px] font-code tabular-nums w-20 py-0.5 px-1.5"
                            value={f.weight}
                            onChange={e =>
                              patch(n => {
                                if (n.crossSectional) n.crossSectional.factors[idx].weight = Number(e.target.value);
                              })
                            }
                          />
                        </td>
                        <td className="py-1.5 pr-2">
                          <input
                            type="number"
                            min={2}
                            max={240}
                            className="sf-input text-[11px] font-code tabular-nums w-20 py-0.5 px-1.5"
                            value={f.lookbackBars}
                            onChange={e =>
                              patch(n => {
                                if (n.crossSectional) {
                                  n.crossSectional.factors[idx].lookbackBars = Math.max(2, Number(e.target.value) || 24);
                                }
                              })
                            }
                          />
                        </td>
                        <td className="py-1.5 text-[11px] text-ink-3 font-code">
                          {f.sourceQuote ? `"${f.sourceQuote}"` : '--'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <>
              {/* Indicator Set Table */}
              <div className="border border-line bg-surface p-3 space-y-2">
                <div className="flex items-center justify-between gap-2 border-b border-line pb-1.5">
                  <div className="text-[12px] font-medium text-ink">
                    {t('strategyBuilder.editor.indicatorsTitle')}
                  </div>
                  <button
                    type="button"
                    onClick={addIndicator}
                    className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
                  >
                    <Plus className="w-3 h-3" aria-hidden="true" />
                    <span>{t('strategyBuilder.editor.addIndicator')}</span>
                  </button>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-[12px] border-collapse">
                    <thead>
                      <tr className="border-b border-line text-left text-[11px] text-ink-3">
                        <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.indId')}</th>
                        <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.indKind')}</th>
                        <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.indTimeframe')}</th>
                        <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.indParams')}</th>
                        <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.indSource')}</th>
                        <th className="py-1.5 font-normal text-right" />
                      </tr>
                    </thead>
                    <tbody>
                      {draft.indicators.map((ind, idx) => {
                        const meta = catalogIndicators.find(c => c.kind === ind.kind);
                        const paramKeys = Object.keys(meta?.paramBounds ?? ind.params);
                        return (
                          <tr key={`${ind.id}_${idx}`} className="border-b border-line/60">
                            <td className="py-1.5 pr-2">
                              <input
                                type="text"
                                className="sf-input text-[11px] font-code py-0.5 px-1.5 w-[108px]"
                                value={ind.id}
                                onChange={e =>
                                  patch(n => {
                                    n.indicators[idx].id = e.target.value.replace(/[^a-zA-Z0-9_]/g, '');
                                  })
                                }
                              />
                            </td>
                            <td className="py-1.5 pr-2">
                              <select
                                className="sf-input text-[11px] py-0.5 px-1.5 max-w-[180px]"
                                value={ind.kind}
                                onChange={e => {
                                  const kind = e.target.value as IndicatorKind;
                                  const nextMeta = catalogIndicators.find(c => c.kind === kind);
                                  patch(n => {
                                    n.indicators[idx].kind = kind;
                                    n.indicators[idx].params = nextMeta ? { ...nextMeta.defaultParams } : {};
                                  });
                                }}
                              >
                                {catalogIndicators.map(c => (
                                  <option key={c.kind} value={c.kind}>
                                    {locale === 'zh-CN' ? c.labelZh : c.labelEn}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td className="py-1.5 pr-2">
                              <select
                                className="sf-input text-[11px] font-code py-0.5 px-1.5"
                                value={ind.timeframe ?? ''}
                                onChange={e =>
                                  patch(n => {
                                    const val = e.target.value as SupportedTimeframe | '';
                                    if (!val) delete n.indicators[idx].timeframe;
                                    else n.indicators[idx].timeframe = val;
                                  })
                                }
                              >
                                <option value="">{t('strategyBuilder.editor.indExecTf')} ({draft.timeframe})</option>
                                {supportedTimeframes.map(tf => (
                                  <option key={tf} value={tf}>{tf}</option>
                                ))}
                              </select>
                            </td>
                            <td className="py-1.5 pr-2">
                              <div className="flex flex-wrap items-center gap-1.5">
                                {paramKeys.length === 0 ? (
                                  <span className="text-[11px] text-ink-3">--</span>
                                ) : (
                                  paramKeys.map(pk => (
                                    <label key={pk} className="inline-flex items-center gap-1 text-[11px] text-ink-3">
                                      <span className="font-code">{pk}:</span>
                                      <input
                                        type="number"
                                        step="any"
                                        className="sf-input text-[11px] font-code tabular-nums py-0.5 px-1.5 w-[58px]"
                                        value={ind.params[pk] ?? meta?.defaultParams[pk] ?? 0}
                                        onChange={e =>
                                          patch(n => {
                                            n.indicators[idx].params[pk] = Number(e.target.value);
                                          })
                                        }
                                      />
                                    </label>
                                  ))
                                )}
                              </div>
                            </td>
                            <td className="py-1.5 pr-2 text-[11px] text-ink-3 font-code max-w-[160px] truncate" title={ind.sourceQuote}>
                              {ind.sourceQuote ? `"${ind.sourceQuote}"` : '--'}
                            </td>
                            <td className="py-1.5 text-right">
                              <button
                                type="button"
                                onClick={() => patch(n => { n.indicators.splice(idx, 1); })}
                                className="sf-btn sf-btn-sm sf-btn-secondary"
                                aria-label={t('strategyBuilder.editor.remove')}
                              >
                                <Trash2 className="w-3 h-3" aria-hidden="true" />
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Entry / Exit Condition Trees */}
              <div className="grid grid-cols-1 gap-2.5">
                {draft.direction !== 'SHORT_ONLY' && (
                  <>
                    <ConditionBranchEditor
                      title={t('strategyBuilder.editor.rulesEntryLong')}
                      node={draft.entryLong}
                      indicatorIds={indicatorIds}
                      onChange={node => patch(n => { n.entryLong = node; })}
                    />
                    <ConditionBranchEditor
                      title={t('strategyBuilder.editor.rulesExitLong')}
                      node={draft.exitLong}
                      indicatorIds={indicatorIds}
                      onChange={node => patch(n => { n.exitLong = node; })}
                    />
                  </>
                )}
                {draft.direction !== 'LONG_ONLY' && (
                  <>
                    <ConditionBranchEditor
                      title={t('strategyBuilder.editor.rulesEntryShort')}
                      node={draft.entryShort}
                      indicatorIds={indicatorIds}
                      onChange={node => patch(n => { n.entryShort = node; })}
                    />
                    <ConditionBranchEditor
                      title={t('strategyBuilder.editor.rulesExitShort')}
                      node={draft.exitShort}
                      indicatorIds={indicatorIds}
                      onChange={node => patch(n => { n.exitShort = node; })}
                    />
                  </>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 2: Universe, Sizing, Risk & Execution */}
      {tab === 'risk' && (
        <div className="space-y-3">
          {/* Symbols */}
          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.editor.symbolsLabel')}</div>
            <div className="flex flex-wrap gap-1.5">
              {supportedSymbols.map(sym => {
                const active = draft.symbols.includes(sym);
                return (
                  <button
                    key={sym}
                    type="button"
                    onClick={() => toggleSymbol(sym)}
                    className={`sf-btn sf-btn-sm font-code whitespace-nowrap ${active ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                  >
                    {sym.replace('USDT', '')}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Sizing */}
          <div className="border border-line bg-surface p-3 space-y-2.5">
            <div className="text-[12px] font-medium text-ink border-b border-line pb-1.5">
              {t('strategyBuilder.editor.sizingTitle')}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              <label className="space-y-1 sm:col-span-2">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.sizingMode')}</span>
                <select
                  className="sf-input w-full text-[12px]"
                  value={draft.sizing.mode}
                  onChange={e => patch(n => { n.sizing.mode = e.target.value as StrategySpecV1['sizing']['mode']; })}
                >
                  <option value="FIXED_FRACTION">{t('strategyBuilder.editor.sizingFixed')}</option>
                  <option value="VOLATILITY_TARGET">{t('strategyBuilder.editor.sizingVolTarget')}</option>
                  <option value="ATR_RISK_BUDGET">{t('strategyBuilder.editor.sizingAtrRisk')}</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.fixedFraction')}</span>
                <input
                  type="number"
                  step="0.05"
                  min="0.05"
                  max="1"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.sizing.fixedFraction}
                  onChange={e => patch(n => { n.sizing.fixedFraction = Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.maxPosFraction')}</span>
                <input
                  type="number"
                  step="0.1"
                  min="0.1"
                  max="5"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.sizing.maxPositionFraction}
                  onChange={e => patch(n => { n.sizing.maxPositionFraction = Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.targetVolAnn')}</span>
                <input
                  type="number"
                  step="1"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.sizing.targetVolAnnPct}
                  onChange={e => patch(n => { n.sizing.targetVolAnnPct = Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.riskPerTrade')}</span>
                <input
                  type="number"
                  step="0.25"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.sizing.riskPerTradePct}
                  onChange={e => patch(n => { n.sizing.riskPerTradePct = Number(e.target.value); })}
                />
              </label>
            </div>
          </div>

          {/* Risk Controls */}
          <div className="border border-line bg-surface p-3 space-y-2.5">
            <div className="text-[12px] font-medium text-ink border-b border-line pb-1.5">
              {t('strategyBuilder.editor.riskTitle')}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.stopLossPct')}</span>
                <input
                  type="number"
                  step="0.5"
                  placeholder="--"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.stopLossPct ?? ''}
                  onChange={e => patch(n => { n.risk.stopLossPct = e.target.value === '' ? null : Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.stopLossAtr')}</span>
                <input
                  type="number"
                  step="0.5"
                  placeholder="--"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.stopLossAtrMult ?? ''}
                  onChange={e => patch(n => { n.risk.stopLossAtrMult = e.target.value === '' ? null : Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.takeProfitPct')}</span>
                <input
                  type="number"
                  step="0.5"
                  placeholder="--"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.takeProfitPct ?? ''}
                  onChange={e => patch(n => { n.risk.takeProfitPct = e.target.value === '' ? null : Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.takeProfitAtr')}</span>
                <input
                  type="number"
                  step="0.5"
                  placeholder="--"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.takeProfitAtrMult ?? ''}
                  onChange={e => patch(n => { n.risk.takeProfitAtrMult = e.target.value === '' ? null : Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.trailingStopPct')}</span>
                <input
                  type="number"
                  step="0.5"
                  placeholder="--"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.trailingStopPct ?? ''}
                  onChange={e => patch(n => { n.risk.trailingStopPct = e.target.value === '' ? null : Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.maxHoldingBars')}</span>
                <input
                  type="number"
                  step="1"
                  placeholder="--"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.maxHoldingBars ?? ''}
                  onChange={e => patch(n => { n.risk.maxHoldingBars = e.target.value === '' ? null : Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.cooldownBars')}</span>
                <input
                  type="number"
                  step="1"
                  min="0"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.cooldownBars}
                  onChange={e => patch(n => { n.risk.cooldownBars = Math.max(0, Number(e.target.value) || 0); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.maxLeverage')}</span>
                <input
                  type="number"
                  step="0.25"
                  min="0.25"
                  max="5"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.maxLeverage}
                  onChange={e => patch(n => { n.risk.maxLeverage = Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.maxDdCircuit')}</span>
                <input
                  type="number"
                  step="1"
                  placeholder="--"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.risk.maxDrawdownCircuitBreakerPct ?? ''}
                  onChange={e =>
                    patch(n => {
                      n.risk.maxDrawdownCircuitBreakerPct = e.target.value === '' ? null : Number(e.target.value);
                    })
                  }
                />
              </label>
            </div>
          </div>

          {/* Execution & Costs */}
          <div className="border border-line bg-surface p-3 space-y-2.5">
            <div className="text-[12px] font-medium text-ink border-b border-line pb-1.5">
              {t('strategyBuilder.editor.execTitle')}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.lookbackBars')}</span>
                <input
                  type="number"
                  min="160"
                  max="2400"
                  step="20"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.execution.lookbackBars}
                  onChange={e => patch(n => { n.execution.lookbackBars = Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.commissionBps')}</span>
                <input
                  type="number"
                  step="0.5"
                  min="0"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.execution.commissionBpsPerSide}
                  onChange={e => patch(n => { n.execution.commissionBpsPerSide = Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.slippageBps')}</span>
                <input
                  type="number"
                  step="0.5"
                  min="0"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.execution.slippageBps}
                  onChange={e => patch(n => { n.execution.slippageBps = Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.spreadBps')}</span>
                <input
                  type="number"
                  step="0.5"
                  min="0"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.execution.spreadBps}
                  onChange={e => patch(n => { n.execution.spreadBps = Number(e.target.value); })}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-[11px] text-ink-3">{t('strategyBuilder.editor.initialEquity')}</span>
                <input
                  type="number"
                  step="1000"
                  min="500"
                  className="sf-input w-full text-[12px] font-code tabular-nums"
                  value={draft.execution.initialEquityUsdt}
                  onChange={e => patch(n => { n.execution.initialEquityUsdt = Number(e.target.value); })}
                />
              </label>
            </div>
            <label className="inline-flex items-center gap-2 text-[12px] text-ink-2 cursor-pointer">
              <input
                type="checkbox"
                checked={draft.execution.includeFunding}
                onChange={e => patch(n => { n.execution.includeFunding = e.target.checked; })}
              />
              <span>{t('strategyBuilder.editor.includeFunding')}</span>
            </label>
          </div>
        </div>
      )}

      {/* TAB 3: Version Diff & DSL JSON */}
      {tab === 'json' && (
        <div className="space-y-3">
          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.editor.diffTitle')}</div>
            {diffsFromPrev.length === 0 ? (
              <p className="text-[12px] text-ink-3">{t('strategyBuilder.editor.diffEmpty')}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-[12px] border-collapse">
                  <thead>
                    <tr className="border-b border-line text-left text-[11px] text-ink-3">
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.diffField')}</th>
                      <th className="py-1.5 pr-2 font-normal">{t('strategyBuilder.editor.diffBefore')}</th>
                      <th className="py-1.5 font-normal">{t('strategyBuilder.editor.diffAfter')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {diffsFromPrev.map((d, i) => (
                      <tr key={i} className="border-b border-line/60">
                        <td className="py-1.5 pr-2">
                          <div className="text-ink font-medium">{d.labelZh}</div>
                          <div className="text-[10px] font-code text-ink-3">{d.path}</div>
                        </td>
                        <td className="py-1.5 pr-2 font-code text-[11px] text-down break-all">{d.before}</td>
                        <td className="py-1.5 font-code text-[11px] text-up break-all">{d.after}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="border border-line bg-surface p-3 space-y-2">
            <div className="text-[12px] font-medium text-ink">{t('strategyBuilder.editor.jsonTitle')}</div>
            <pre className="text-[11px] font-code bg-paper border border-line p-2.5 overflow-x-auto max-h-[340px] text-ink-2">
              {JSON.stringify(draft, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
};
