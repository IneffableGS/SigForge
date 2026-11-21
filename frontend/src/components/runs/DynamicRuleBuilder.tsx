import React, { useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';

import { useI18n, type MessageKey } from '../../i18n';
import type { GenericIndicatorSlot, GenericRuleClause, IndicatorCatalogEntry } from '../../utils/intradaySpecs';

const TF_CHOICES = [1, 5, 15, 60, 240, 1440];
const RULE_OPS = [
  '>',
  '<',
  '>=',
  '<=',
  'cross_above',
  'cross_below',
  'rising',
  'falling',
  'pct_above',
  'pct_below',
  'expr',
];

const BUILTIN_SERIES = [
  'close',
  'open',
  'high',
  'low',
  'volume',
  'hl2',
  'hlc3',
  'prev_close',
  'prev_high',
  'prev_low',
  'atr',
  'ml_signal',
];

interface Props {
  execTimeframeMinutes: number;
  catalog: IndicatorCatalogEntry[];
  value: Record<string, unknown>;
  onChange: (patch: Record<string, unknown>) => void;
}

const RuleListEditor: React.FC<{
  idKey: string;
  title: string;
  rules: GenericRuleClause[];
  exprValue: string;
  seriesChoices: string[];
  onChangeRules: (next: GenericRuleClause[]) => void;
  onChangeExpr: (next: string) => void;
}> = ({ idKey, title, rules, exprValue, seriesChoices, onChangeRules, onChangeExpr }) => {
  const { t } = useI18n();
  const addRule = () => {
    const first = seriesChoices[0] ?? 'close';
    const second = seriesChoices.length > 1 ? seriesChoices[1] : 0;
    onChangeRules([...rules, { left: first, op: '>', right: second, offset_atr: 0, offset_pct: 0 }]);
  };
  const updateRule = (idx: number, patch: Partial<GenericRuleClause>) => {
    onChangeRules(rules.map((r, i) => (i === idx ? { ...r, ...patch } : r)));
  };
  const removeRule = (idx: number) => onChangeRules(rules.filter((_, i) => i !== idx));

  return (
    <div className="rounded border border-line bg-bg p-3 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[12px] font-semibold text-ink">{title}</span>
        <button type="button" onClick={addRule} className="sf-btn sf-btn-secondary py-1 px-2 text-[12px]">
          <Plus className="w-3 h-3" aria-hidden="true" />
          <span>{t('intraday.ruleBuilder.addRule')}</span>
        </button>
      </div>
      {rules.length === 0 ? (
        <p className="m-0 text-[12px] text-ink-4">{t('intraday.ruleBuilder.emptyRules')}</p>
      ) : (
        <div className="space-y-1.5">
          {rules.map((rule, idx) => (
            <div key={idx} className="flex flex-wrap items-center gap-1.5 text-[12px]">
              {rule.op === 'expr' ? (
                <input
                  className="sf-field flex-1 min-w-[14rem] font-code text-[12px]"
                  placeholder="close > ema_fast and rsi_exec < 65"
                  value={rule.expr ?? ''}
                  onChange={e => updateRule(idx, { expr: e.target.value })}
                />
              ) : (
                <>
                  <input
                    list={`sf-series-${idKey}`}
                    className="sf-field w-32 font-code text-[12px]"
                    value={rule.left ?? ''}
                    onChange={e => updateRule(idx, { left: e.target.value })}
                  />
                  <select
                    className="sf-field w-36 font-code text-[12px]"
                    value={rule.op}
                    onChange={e => updateRule(idx, { op: e.target.value })}
                  >
                    {RULE_OPS.map(op => (
                      <option key={op} value={op}>{t(`intraday.ruleBuilder.ops.${op}` as MessageKey)}</option>
                    ))}
                  </select>
                  <input
                    list={`sf-series-${idKey}`}
                    className="sf-field w-32 font-code text-[12px]"
                    value={String(rule.right ?? '')}
                    onChange={e => updateRule(idx, { right: e.target.value })}
                  />
                  <input
                    type="number"
                    step="0.05"
                    title={t('intraday.ruleBuilder.offsetAtr')}
                    placeholder="±ATR"
                    className="sf-field w-20 font-code text-[12px]"
                    value={rule.offset_atr ?? 0}
                    onChange={e => updateRule(idx, { offset_atr: Number(e.target.value) || 0 })}
                  />
                </>
              )}
              <button
                type="button"
                aria-label={t('intraday.ruleBuilder.remove')}
                onClick={() => removeRule(idx)}
                className="p-1.5 rounded text-ink-4 hover:text-down"
              >
                <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
      )}
      <datalist id={`sf-series-${idKey}`}>
        {seriesChoices.map(s => (
          <option key={s} value={s} />
        ))}
      </datalist>
      <label className="block space-y-1">
        <span className="block text-[11px] text-ink-4">{t('intraday.ruleBuilder.exprHint')}</span>
        <input
          className="sf-field font-code text-[12px]"
          placeholder="e.g. close > ema_fast and cross_above(ema_fast, ema_slow)"
          value={exprValue}
          onChange={e => onChangeExpr(e.target.value)}
        />
      </label>
    </div>
  );
};

export const DynamicRuleBuilder: React.FC<Props> = ({ execTimeframeMinutes, catalog, value, onChange }) => {
  const { t } = useI18n();
  const [showJson, setShowJson] = useState(false);
  const [jsonError, setJsonError] = useState<string | null>(null);

  const indicators = (Array.isArray(value.indicators) ? value.indicators : []) as GenericIndicatorSlot[];
  const longEntry = (Array.isArray(value.long_entry_rules) ? value.long_entry_rules : []) as GenericRuleClause[];
  const shortEntry = (Array.isArray(value.short_entry_rules) ? value.short_entry_rules : []) as GenericRuleClause[];
  const longExit = (Array.isArray(value.long_exit_rules) ? value.long_exit_rules : []) as GenericRuleClause[];
  const shortExit = (Array.isArray(value.short_exit_rules) ? value.short_exit_rules : []) as GenericRuleClause[];

  const seriesChoices = [
    ...indicators.map(i => i.alias).filter(Boolean),
    ...BUILTIN_SERIES,
  ];

  const applyPreset = (kind: 'trend_st' | 'donchian_adx' | 'vwap_rsi' | 'bb_reversion') => {
    const htf = Math.max(execTimeframeMinutes, 60);
    if (kind === 'donchian_adx') {
      onChange({
        entry_order_mode: 'atr_breakout',
        entry_offset_atr: 0.1,
        stop_mode: 'swing_hl',
        tp_mode: 'rr',
        indicators: [
          { alias: 'dc_hi', tf: execTimeframeMinutes, name: 'dc', params: { length: 20 }, output: 'upper' },
          { alias: 'dc_lo', tf: execTimeframeMinutes, name: 'dc', params: { length: 20 }, output: 'lower' },
          { alias: 'adx_htf', tf: htf, name: 'dmi', params: { di_length: 14, adx_smoothing: 14 }, output: 'adx' },
        ],
        long_entry_rules: [
          { left: 'close', op: '>', right: 'dc_hi', offset_atr: -0.05, offset_pct: 0 },
          { left: 'adx_htf', op: '>', right: 20, offset_atr: 0, offset_pct: 0 },
        ],
        short_entry_rules: [
          { left: 'close', op: '<', right: 'dc_lo', offset_atr: 0.05, offset_pct: 0 },
          { left: 'adx_htf', op: '>', right: 20, offset_atr: 0, offset_pct: 0 },
        ],
        long_exit_rules: [],
        short_exit_rules: [],
      });
    } else if (kind === 'vwap_rsi') {
      onChange({
        entry_order_mode: 'market',
        stop_mode: 'atr',
        tp_mode: 'rr',
        indicators: [
          { alias: 'vwap_d', tf: execTimeframeMinutes, name: 'vwap', params: { anchor: 'day' }, output: 'vwap' },
          { alias: 'rsi_exec', tf: execTimeframeMinutes, name: 'rsi', params: { length: 14, source: 'close' }, output: 'rsi' },
        ],
        long_entry_rules: [
          { left: 'close', op: '>', right: 'vwap_d', offset_atr: 0, offset_pct: 0 },
          { left: 'rsi_exec', op: 'cross_above', right: 35, offset_atr: 0, offset_pct: 0 },
        ],
        short_entry_rules: [
          { left: 'close', op: '<', right: 'vwap_d', offset_atr: 0, offset_pct: 0 },
          { left: 'rsi_exec', op: 'cross_below', right: 65, offset_atr: 0, offset_pct: 0 },
        ],
        long_exit_rules: [],
        short_exit_rules: [],
      });
    } else if (kind === 'bb_reversion') {
      onChange({
        entry_order_mode: 'dynamic_fib_zone',
        stop_mode: 'atr',
        tp_mode: 'rr',
        indicators: [
          { alias: 'bb_lo', tf: execTimeframeMinutes, name: 'bb', params: { length: 20, mult: 2.0, source: 'close' }, output: 'lower' },
          { alias: 'bb_hi', tf: execTimeframeMinutes, name: 'bb', params: { length: 20, mult: 2.0, source: 'close' }, output: 'upper' },
          { alias: 'rsi_15m', tf: Math.max(execTimeframeMinutes, 15), name: 'rsi', params: { length: 14, source: 'close' }, output: 'rsi' },
        ],
        long_entry_rules: [
          { left: 'close', op: 'cross_above', right: 'bb_lo', offset_atr: 0, offset_pct: 0 },
          { left: 'rsi_15m', op: '<', right: 40, offset_atr: 0, offset_pct: 0 },
        ],
        short_entry_rules: [
          { left: 'close', op: 'cross_below', right: 'bb_hi', offset_atr: 0, offset_pct: 0 },
          { left: 'rsi_15m', op: '>', right: 60, offset_atr: 0, offset_pct: 0 },
        ],
        long_exit_rules: [],
        short_exit_rules: [],
      });
    } else {
      onChange({
        entry_order_mode: 'market',
        stop_mode: 'atr',
        tp_mode: 'rr',
        indicators: [
          { alias: 'ema_fast', tf: execTimeframeMinutes, name: 'ema', params: { length: 20, source: 'close' }, output: 'value' },
          { alias: 'ema_slow', tf: execTimeframeMinutes, name: 'ema', params: { length: 50, source: 'close' }, output: 'value' },
          { alias: 'st_htf', tf: htf, name: 'supertrend', params: { factor: 3.0, atr_period: 10 }, output: 'direction' },
        ],
        long_entry_rules: [
          { left: 'ema_fast', op: 'cross_above', right: 'ema_slow', offset_atr: 0, offset_pct: 0 },
          { left: 'st_htf', op: '>', right: 0, offset_atr: 0, offset_pct: 0 },
        ],
        short_entry_rules: [
          { left: 'ema_fast', op: 'cross_below', right: 'ema_slow', offset_atr: 0, offset_pct: 0 },
          { left: 'st_htf', op: '<', right: 0, offset_atr: 0, offset_pct: 0 },
        ],
        long_exit_rules: [],
        short_exit_rules: [],
      });
    }
  };

  const addIndicator = () => {
    const first = catalog[0];
    const defParams = Object.fromEntries((first?.params ?? []).map(p => [p.name, p.default]));
    const nextIdx = indicators.length + 1;
    onChange({
      indicators: [
        ...indicators,
        {
          alias: `${first?.id ?? 'ind'}_${nextIdx}`,
          tf: execTimeframeMinutes,
          name: first?.id ?? 'ema',
          params: defParams,
          output: first?.outputs?.[0]?.name ?? 'value',
        },
      ],
    });
  };

  const updateIndicator = (idx: number, patch: Partial<GenericIndicatorSlot>) => {
    onChange({
      indicators: indicators.map((slot, i) => (i === idx ? { ...slot, ...patch } : slot)),
    });
  };

  const removeIndicator = (idx: number) => {
    onChange({ indicators: indicators.filter((_, i) => i !== idx) });
  };

  const extraNames = [
    ...catalog.map(c => ({ id: c.id, label: c.display_name, outputs: c.outputs.map(o => o.name), params: c.params })),
    { id: 'macd_divergence', label: 'MACD Divergence (Causal)', outputs: ['bullish', 'bearish'], params: [] },
    { id: 'rsi_divergence', label: 'RSI Divergence (Causal)', outputs: ['bullish', 'bearish'], params: [] },
    { id: 'price', label: 'OHLCV Price', outputs: ['close', 'high', 'low', 'open', 'volume', 'hl2'], params: [] },
  ];

  const jsonPayload = JSON.stringify(
    {
      indicators,
      long_entry_rules: longEntry,
      short_entry_rules: shortEntry,
      long_exit_rules: longExit,
      short_exit_rules: shortExit,
      long_entry_expr: value.long_entry_expr ?? '',
      short_entry_expr: value.short_entry_expr ?? '',
    },
    null,
    2,
  );

  return (
    <div className="space-y-3 rounded border border-line bg-inset p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="space-y-0.5">
          <div className="text-[13px] font-semibold text-ink">{t('intraday.ruleBuilder.title')}</div>
          <div className="text-[12px] text-ink-3">
            {t('intraday.ruleBuilder.summary', {
              ind: indicators.length,
              long: longEntry.length,
              short: shortEntry.length,
              exit: longExit.length + shortExit.length,
            })}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <button type="button" className="sf-btn sf-btn-quiet text-[12px]" onClick={() => applyPreset('trend_st')}>
            {t('intraday.ruleBuilder.presetTrend')}
          </button>
          <button type="button" className="sf-btn sf-btn-quiet text-[12px]" onClick={() => applyPreset('donchian_adx')}>
            {t('intraday.ruleBuilder.presetDonchian')}
          </button>
          <button type="button" className="sf-btn sf-btn-quiet text-[12px]" onClick={() => applyPreset('vwap_rsi')}>
            {t('intraday.ruleBuilder.presetVwap')}
          </button>
          <button type="button" className="sf-btn sf-btn-quiet text-[12px]" onClick={() => applyPreset('bb_reversion')}>
            {t('intraday.ruleBuilder.presetBb')}
          </button>
          <button type="button" className="sf-btn sf-btn-secondary text-[12px] py-1 px-2" onClick={() => setShowJson(v => !v)}>
            {showJson ? t('intraday.ruleBuilder.hideJson') : t('intraday.ruleBuilder.showJson')}
          </button>
        </div>
      </div>

      {/* Multi-Timeframe Indicator Slots */}
      <div className="rounded border border-line bg-bg p-3 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[12px] font-semibold text-ink">{t('intraday.ruleBuilder.indicatorsTitle')}</span>
          <button type="button" onClick={addIndicator} className="sf-btn sf-btn-secondary py-1 px-2 text-[12px]">
            <Plus className="w-3 h-3" aria-hidden="true" />
            <span>{t('intraday.ruleBuilder.addIndicator')}</span>
          </button>
        </div>
        <div className="space-y-2">
          {indicators.map((slot, idx) => {
            const meta = extraNames.find(m => m.id === slot.name);
            const outs = meta?.outputs ?? ['value'];
            return (
              <div key={idx} className="flex flex-wrap items-center gap-1.5 text-[12px]">
                <input
                  className="sf-field w-28 font-code text-[12px]"
                  placeholder="alias"
                  value={slot.alias}
                  onChange={e => updateIndicator(idx, { alias: e.target.value })}
                />
                <select
                  className="sf-field w-20 text-[12px]"
                  value={slot.tf}
                  onChange={e => updateIndicator(idx, { tf: Number(e.target.value) })}
                >
                  {TF_CHOICES.filter(tf => tf >= execTimeframeMinutes).map(tf => (
                    <option key={tf} value={tf}>{tf >= 60 ? `${tf / 60}h` : `${tf}m`}</option>
                  ))}
                </select>
                <select
                  className="sf-field min-w-[12rem] text-[12px]"
                  value={slot.name}
                  onChange={e => {
                    const nextMeta = extraNames.find(m => m.id === e.target.value);
                    const nextParams = Object.fromEntries((nextMeta?.params ?? []).map(p => [p.name, p.default]));
                    updateIndicator(idx, {
                      name: e.target.value,
                      params: nextParams,
                      output: nextMeta?.outputs?.[0] ?? 'value',
                    });
                  }}
                >
                  {extraNames.map(item => (
                    <option key={item.id} value={item.id}>{item.label}</option>
                  ))}
                </select>
                <select
                  className="sf-field w-28 font-code text-[12px]"
                  value={slot.output}
                  onChange={e => updateIndicator(idx, { output: e.target.value })}
                >
                  {outs.map(o => (
                    <option key={o} value={o}>{o}</option>
                  ))}
                </select>
                <input
                  className="sf-field flex-1 min-w-[10rem] font-code text-[12px]"
                  title={t('intraday.ruleBuilder.paramsHint')}
                  value={JSON.stringify(slot.params ?? {})}
                  onChange={e => {
                    try {
                      const parsed = JSON.parse(e.target.value);
                      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
                        updateIndicator(idx, { params: parsed });
                      }
                    } catch {
                      // allow intermediate typing in JSON params
                    }
                  }}
                />
                <button
                  type="button"
                  aria-label={t('intraday.ruleBuilder.remove')}
                  onClick={() => removeIndicator(idx)}
                  className="p-1.5 rounded text-ink-4 hover:text-down"
                >
                  <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {/* Entry & Exit Rule Builders */}
      <div className="grid gap-3 md:grid-cols-2">
        <RuleListEditor
          idKey="long-entry"
          title={t('intraday.ruleBuilder.longEntry')}
          rules={longEntry}
          exprValue={String(value.long_entry_expr ?? '')}
          seriesChoices={seriesChoices}
          onChangeRules={next => onChange({ long_entry_rules: next })}
          onChangeExpr={next => onChange({ long_entry_expr: next })}
        />
        <RuleListEditor
          idKey="short-entry"
          title={t('intraday.ruleBuilder.shortEntry')}
          rules={shortEntry}
          exprValue={String(value.short_entry_expr ?? '')}
          seriesChoices={seriesChoices}
          onChangeRules={next => onChange({ short_entry_rules: next })}
          onChangeExpr={next => onChange({ short_entry_expr: next })}
        />
        <RuleListEditor
          idKey="long-exit"
          title={t('intraday.ruleBuilder.longExit')}
          rules={longExit}
          exprValue={String(value.long_exit_expr ?? '')}
          seriesChoices={seriesChoices}
          onChangeRules={next => onChange({ long_exit_rules: next })}
          onChangeExpr={next => onChange({ long_exit_expr: next })}
        />
        <RuleListEditor
          idKey="short-exit"
          title={t('intraday.ruleBuilder.shortExit')}
          rules={shortExit}
          exprValue={String(value.short_exit_expr ?? '')}
          seriesChoices={seriesChoices}
          onChangeRules={next => onChange({ short_exit_rules: next })}
          onChangeExpr={next => onChange({ short_exit_expr: next })}
        />
      </div>

      {showJson && (
        <div className="space-y-1.5">
          <div className="text-[12px] text-ink-3">{t('intraday.ruleBuilder.jsonHint')}</div>
          <textarea
            rows={8}
            className="sf-field font-code text-[12px]"
            defaultValue={jsonPayload}
            onBlur={e => {
              try {
                const parsed = JSON.parse(e.target.value);
                if (parsed && typeof parsed === 'object') {
                  onChange(parsed);
                  setJsonError(null);
                }
              } catch (exc) {
                setJsonError(exc instanceof Error ? exc.message : String(exc));
              }
            }}
          />
          {jsonError && <div className="text-[12px] text-down">{jsonError}</div>}
        </div>
      )}
    </div>
  );
};
