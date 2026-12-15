import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';

import { useHypothesisRecords, useStrategySpecs } from '../../hooks/useResearchObjects';
import { useI18n, type MessageKey, type TFunction } from '../../i18n';
import { apiFetch } from '../../utils/api';
import { readRefusal } from '../../utils/factorProposals';
import { jumpGuidedWorkflow, saveGuidedWorkflow } from '../../utils/guidedWorkflow';
import { openHypotheses, toggle } from '../../utils/hypothesisRecords';
import { NO_DATA, num, pct } from '../../utils/researchObjects';
import { anyBusy, type RunChecks, type RunRecord } from '../../utils/runRecords';
import {
  buildSpecBody,
  canCheckSpec,
  canProposeSpec,
  emptySpecDraft,
  isRuleKind,
  universeFor,
  windowFloor,
  type SpecDraft,
  type StrategySpec,
  type StrategySpecView,
} from '../../utils/strategySpecs';
import { NextStepGuide } from '../proposals/NextStepGuide';
import { ErrorNotice, jsonBody } from '../proposals/shared';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { RunCostNotice, RunRecordList, runRefusalText, type RunActions } from './RunRecordList';

// Strategy specs on the Strategy build & backtest page: the form, the owner's approval and the one exploration
// backtest each approved spec runs (the weekly backtest engine, in a child process of the backend).

const POLL_MS = 3000;

const actions: RunActions = {
  approve: (id, body) => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/approve`, { method: 'POST', ...jsonBody(body) }),
  decline: (id, body) => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/decline`, { method: 'POST', ...jsonBody(body) }),
  withdraw: (id, body) => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/withdraw`, { method: 'POST', ...jsonBody(body) }),
  retry: (id, body) => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}/retry`, { method: 'POST', ...jsonBody(body) }),
  detail: id => apiFetch(`/api/research/strategy-specs/${encodeURIComponent(id)}`),
};

const universeName = (t: TFunction, u: string): string => (u === 'u100' || u === 'index20' ? t(`specs.universe.${u}` as MessageKey) : u);

/** One line that says what a spec is, in the reader's language. */
export function describeSpec(t: TFunction, spec: StrategySpec): string {
  const universe = universeName(t, spec.universe);
  const window = t('specs.describe.window', { start: spec.start, end: spec.end });
  if (spec.rule.kind === 'trend_sign') {
    return `${t('specs.describe.trend', { universe, days: (spec.rule.lookbacks_days ?? []).join(' / ') })} · ${window}`;
  }
  const signal =
    spec.signal?.source === 'panel_factor'
      ? t('specs.describe.panel', { factor: spec.signal.factor })
      : spec.signal?.source === 'model_experiment'
      ? t('specs.describe.model', { id: spec.signal.record_id })
      : '--';
  const direction = t(spec.rule.direction === 'short' ? 'specs.describe.short' : 'specs.describe.long');
  const body =
    spec.rule.kind === 'quantile_long_short'
      ? t('specs.describe.quantile', { universe, signal, q: `${Math.round((spec.rule.quantile ?? 0) * 100)}%`, direction })
      : t('specs.describe.count', { universe, signal, n: spec.rule.per_leg ?? null, direction });
  return `${body} · ${window}`;
}

const Field: React.FC<{ label: string; hint?: string; children: React.ReactNode }> = ({ label, hint, children }) => (
  <label className="block min-w-0 space-y-1">
    <span className="block text-[13px] text-ink-2">{label}</span>
    {children}
    {hint && <span className="block text-[12px] text-ink-4">{hint}</span>}
  </label>
);

interface StrategyGuidedLike {
  hypothesisId: string | null;
  target: string;
  rationale: string;
  missingItems: string[];
  prefill: Record<string, unknown>;
  updatedAt: string;
}

const MAJOR_COIN_PRESETS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT', 'DOGEUSDT'] as const;

const SpecForm: React.FC<{
  view: StrategySpecView | null;
  onProposed: () => void;
  guided?: StrategyGuidedLike | null;
  seed?: { rev: number; draft: SpecDraft } | null;
}> = ({ view, onProposed, guided, seed = null }) => {
  const { t } = useI18n();
  const form = view?.form ?? null;
  const hypotheses = openHypotheses(useHypothesisRecords().data);
  const [draft, setDraft] = useState<SpecDraft>(emptySpecDraft);
  const [busy, setBusy] = useState<'check' | 'propose' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checked, setChecked] = useState<RunChecks | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const set = <K extends keyof SpecDraft>(key: K, value: SpecDraft[K]) => {
    setDraft(prev => ({ ...prev, [key]: value }));
    setChecked(null);
  };
  const cross = draft.rule !== 'trend_sign';
  const floor = windowFloor(draft, form);

  const send = async (dryRun: boolean) => {
    setBusy(dryRun ? 'check' : 'propose');
    setError(null);
    setDone(null);
    setChecked(null);
    try {
      const res = await apiFetch('/api/research/strategy-specs', { method: 'POST', ...jsonBody(buildSpecBody(draft, form, dryRun)) });
      const body: unknown = await res.json().catch(() => null);
      if (!res.ok) {
        setError(t('specs.form.refused', { what: runRefusalText(t, readRefusal(res.status, body)) }));
        return;
      }
      const ok = body as { dry_run?: boolean; report?: RunChecks; record?: RunRecord };
      if (ok.dry_run && ok.report) {
        setChecked(ok.report);
      } else if (ok.record) {
        setDone(ok.record.record_id);
        setDraft(prev => ({ ...emptySpecDraft, submittedBy: prev.submittedBy }));
        onProposed();
      }
    } catch (exc) {
      setError(t('specs.form.requestFailed', { error: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(null);
    }
  };

  const [coinFilter, setCoinFilter] = useState('');
  const [customCoinsOpen, setCustomCoinsOpen] = useState(false);
  const [appliedGuideKey, setAppliedGuideKey] = useState<string | null>(null);

  useEffect(() => {
    if (!guided || guided.target !== 'strategy_spec') return;
    const key = `${guided.updatedAt}:${guided.hypothesisId ?? ''}`;
    if (appliedGuideKey === key) return;
    const p = guided.prefill ?? {};
    const ruleRaw = String(p.rule ?? '');
    const uni = p.universe === 'index20' || p.universe === 'u100' ? String(p.universe) : undefined;
    const syms = Array.isArray(p.symbols)
      ? p.symbols.map(s => String(s).trim().toUpperCase()).filter(Boolean)
      : [];
    setDraft(prev => ({
      ...prev,
      name: typeof p.name === 'string' && p.name.trim() ? p.name : prev.name,
      universe: uni ?? prev.universe,
      symbols: syms.length > 0 ? syms : (Array.isArray(p.symbols) ? [] : prev.symbols),
      rule: isRuleKind(ruleRaw) ? ruleRaw : prev.rule,
      direction: p.direction === 'short' ? 'short' : p.direction === 'long' ? 'long' : prev.direction,
      quantile: typeof p.quantile === 'number' ? p.quantile : prev.quantile,
      perLeg: typeof p.perLeg === 'number' ? p.perLeg : prev.perLeg,
      signalSource:
        p.signalSource === 'model_experiment' || p.signalSource === 'panel_factor' ? p.signalSource : prev.signalSource,
      factor: typeof p.factor === 'string' ? p.factor : prev.factor,
      experiment: typeof p.experiment === 'string' ? p.experiment : prev.experiment,
      hypothesisId: guided.hypothesisId ?? prev.hypothesisId,
    }));
    if (syms.length > 0) setCustomCoinsOpen(true);
    setAppliedGuideKey(key);
    setChecked(null);
    setError(null);
    setDone(null);
  }, [guided, appliedGuideKey]);

  useEffect(() => {
    if (!seed) return;
    setDraft(seed.draft);
    if (seed.draft.symbols.length > 0) setCustomCoinsOpen(true);
    setChecked(null);
    setError(null);
    setDone(null);
  }, [seed]);

  const activeUniverse = draft.rule === 'trend_sign' ? draft.universe : (form?.panel_universe ?? 'u100');
  const poolSymbols = form?.symbols_by_universe?.[activeUniverse] ?? [];
  const visiblePoolSymbols = coinFilter.trim()
    ? poolSymbols.filter(s => s.includes(coinFilter.trim().toUpperCase()))
    : poolSymbols;

  return (
    <div className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="min-w-0 space-y-4">
        {guided && guided.target === 'strategy_spec' && (
          <div className="sf-notice" data-tone="warn">
            <span className="min-w-0 break-words">{t('specs.form.guidedNotice', { id: guided.hypothesisId ?? '--' })}</span>
          </div>
        )}
        <div className="rounded border border-line bg-inset p-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[13px] font-semibold text-ink">{t('specs.form.coinScopeTitle')}</span>
            <Tag>{universeName(t, activeUniverse)}</Tag>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <Field label={t('specs.form.universe')}>
              <select
                className="sf-field"
                value={activeUniverse}
                disabled={draft.rule !== 'trend_sign'}
                onChange={e => {
                  const u = e.target.value;
                  setDraft(prev => ({ ...prev, universe: u, symbols: [] }));
                }}
              >
                {(form?.universes ?? ['u100', 'index20']).map(u => (
                  <option key={u} value={u}>
                    {universeName(t, u)}
                  </option>
                ))}
              </select>
            </Field>
            <div className="flex flex-col justify-end gap-1.5 pb-0.5 text-[13px] text-ink-2">
              <label className="inline-flex items-center gap-2">
                <input
                  type="radio"
                  name="spec-coin-scope"
                  checked={!customCoinsOpen && draft.symbols.length === 0}
                  onChange={() => {
                    setCustomCoinsOpen(false);
                    set('symbols', []);
                  }}
                />
                <span>{t('specs.form.scopeFullPool')}</span>
              </label>
              <label className="inline-flex items-center gap-2">
                <input
                  type="radio"
                  name="spec-coin-scope"
                  checked={customCoinsOpen || draft.symbols.length > 0}
                  onChange={() => setCustomCoinsOpen(true)}
                />
                <span>{t('specs.form.scopeCustomCoins')}</span>
              </label>
            </div>
          </div>
          {draft.rule !== 'trend_sign' && (
            <span className="block text-[12px] text-ink-4">{t('specs.form.universeFixed')}</span>
          )}
          {(customCoinsOpen || draft.symbols.length > 0) && (
            <div className="space-y-2 border-t border-line pt-2.5">
              <div className="flex flex-wrap items-center gap-2">
                <input
                  className="sf-field flex-1 min-w-[10rem] text-[13px]"
                  placeholder={t('specs.form.coinSearchPlaceholder')}
                  value={coinFilter}
                  onChange={e => setCoinFilter(e.target.value)}
                />
                <button
                  type="button"
                  className="sf-btn sf-btn-secondary sf-btn-sm"
                  disabled={poolSymbols.length === 0}
                  onClick={() => {
                    const majors = MAJOR_COIN_PRESETS.filter(s => poolSymbols.includes(s));
                    set('symbols', majors);
                  }}
                >
                  {t('specs.form.coinQuickMajor')}
                </button>
                {draft.symbols.length > 0 && (
                  <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => set('symbols', [])}>
                    {t('specs.form.coinClear')}
                  </button>
                )}
                <span className="text-[12px] text-ink-3 tabular-nums">
                  {t('specs.form.coinSelectedCount', { n: draft.symbols.length })}
                </span>
              </div>
              {poolSymbols.length === 0 ? (
                <p className="m-0 text-[12px] text-ink-4">{t('specs.form.coinEmpty')}</p>
              ) : (
                <div className="max-h-36 overflow-y-auto grid grid-cols-3 sm:grid-cols-4 md:grid-cols-6 gap-1.5 rounded border border-border-1 bg-surface-1 p-2">
                  {visiblePoolSymbols.slice(0, 120).map(sym => {
                    const checked = draft.symbols.includes(sym);
                    return (
                      <label
                        key={sym}
                        className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[12px] font-code cursor-pointer ${
                          checked ? 'bg-tide/15 text-ink font-semibold' : 'text-ink-3 hover:bg-surface-2'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => set('symbols', toggle(draft.symbols, sym))}
                        />
                        <span className="truncate">{sym.replace(/USDT$/, '')}</span>
                      </label>
                    );
                  })}
                </div>
              )}
              <p className="m-0 text-[12px] text-ink-4">
                {draft.rule === 'trend_sign'
                  ? t('specs.form.coinMinHintTrend')
                  : draft.rule === 'quantile_long_short'
                  ? t('specs.form.coinMinHintQuantile', { min: 5 })
                  : t('specs.form.coinMinHintCount', { leg: draft.perLeg, min: draft.perLeg * 3 })}
              </p>
            </div>
          )}
        </div>

        <Field label={t('specs.form.name')} hint={t('specs.form.nameHint')}>
          <input className="sf-field" value={draft.name} onChange={e => set('name', e.target.value)} />
        </Field>
        <Field label={t('specs.form.rule')} hint={t('specs.form.ruleHint')}>
          <select className="sf-field" value={draft.rule} onChange={e => isRuleKind(e.target.value) && set('rule', e.target.value)}>
            {(form?.rules.kinds ?? ['quantile_long_short', 'count_long_short', 'trend_sign']).filter(isRuleKind).map(k => (
              <option key={k} value={k}>
                {t(`specs.rule.${k}` as MessageKey)}
              </option>
            ))}
          </select>
        </Field>

        {cross ? (
          <>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <Field label={t('specs.form.direction')}>
                <select className="sf-field" value={draft.direction} onChange={e => set('direction', e.target.value === 'short' ? 'short' : 'long')}>
                  <option value="long">{t('specs.form.directionLong')}</option>
                  <option value="short">{t('specs.form.directionShort')}</option>
                </select>
              </Field>
              {draft.rule === 'quantile_long_short' ? (
                <Field label={t('specs.form.quantile')}>
                  <select className="sf-field" value={String(draft.quantile)} onChange={e => set('quantile', Number(e.target.value))}>
                    {(form?.rules.quantiles ?? [0.3]).map(q => (
                      <option key={q} value={String(q)}>
                        {Math.round(q * 100)}%
                      </option>
                    ))}
                  </select>
                </Field>
              ) : (
                <Field label={t('specs.form.perLeg')}>
                  <select className="sf-field" value={String(draft.perLeg)} onChange={e => set('perLeg', Number(e.target.value))}>
                    {(form?.rules.per_leg ?? [10]).map(n => (
                      <option key={n} value={String(n)}>
                        {n}
                      </option>
                    ))}
                  </select>
                </Field>
              )}
            </div>
            <fieldset className="m-0 min-w-0 space-y-2 border-0 p-0">
              <legend className="p-0 text-[13px] text-ink-2">{t('specs.form.signalSource')}</legend>
              <div className="flex flex-wrap gap-x-5 gap-y-1 text-[14px] text-ink-2">
                <label className="inline-flex items-center gap-2">
                  <input type="radio" name="spec-signal" checked={draft.signalSource === 'panel_factor'} onChange={() => set('signalSource', 'panel_factor')} />
                  {t('specs.form.sourcePanel')}
                </label>
                <label className="inline-flex items-center gap-2">
                  <input type="radio" name="spec-signal" checked={draft.signalSource === 'model_experiment'} onChange={() => set('signalSource', 'model_experiment')} />
                  {t('specs.form.sourceModel')}
                </label>
              </div>
              {draft.signalSource === 'panel_factor' ? (
                <select className="sf-field" aria-label={t('specs.form.factor')} value={draft.factor} disabled={!form?.panel_factors.length} onChange={e => set('factor', e.target.value)}>
                  <option value="">{form?.panel_factors.length ? t('specs.form.factorPick') : t('specs.form.factorNone')}</option>
                  {(form?.panel_factors ?? []).map(f => (
                    <option key={f.factor} value={f.factor}>
                      {f.factor} ({f.family})
                    </option>
                  ))}
                </select>
              ) : (
                <select className="sf-field" aria-label={t('specs.form.experiment')} value={draft.experiment} disabled={!form?.model_experiments.length} onChange={e => set('experiment', e.target.value)}>
                  <option value="">{form?.model_experiments.length ? t('specs.form.experimentPick') : t('specs.form.experimentNone')}</option>
                  {(form?.model_experiments ?? []).map(m => (
                    <option key={m.record_id} value={m.record_id}>
                      {m.record_id}
                    </option>
                  ))}
                </select>
              )}
              <span className="block text-[12px] text-ink-4">{t('specs.form.universeFixed')}</span>
            </fieldset>
          </>
        ) : (
          <fieldset className="m-0 min-w-0 space-y-1.5 border-0 p-0">
            <legend className="p-0 text-[13px] text-ink-2">{t('specs.form.lookbacks', { max: form?.rules.max_lookbacks ?? 3 })}</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[14px] text-ink-2">
              {(form?.rules.lookbacks_days ?? [28, 84]).map(days => (
                <label key={days} className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={draft.lookbacks.includes(days)} onChange={() => set('lookbacks', toggle(draft.lookbacks, days))} />
                  {days}
                </label>
              ))}
            </div>
          </fieldset>
        )}

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <Field label={t('specs.form.start')}>
            <input type="date" className="sf-field" value={draft.start} onChange={e => set('start', e.target.value)} />
          </Field>
          <Field label={t('specs.form.end')}>
            <input type="date" className="sf-field" value={draft.end} onChange={e => set('end', e.target.value)} />
          </Field>
        </div>
        <p className="m-0 text-[12px] text-ink-4">
          {t('specs.form.windowHint', { floor, ceiling: form?.window.last_complete_monday ?? null, weeks: form?.window.min_weeks ?? null })}
        </p>
        <Field label={t('specs.form.hypothesis')}>
          <select className="sf-field" value={draft.hypothesisId} onChange={e => set('hypothesisId', e.target.value)}>
            <option value="">{t('specs.form.hypothesisNone')}</option>
            {hypotheses.map(h => (
              <option key={h.hypothesis_id} value={h.hypothesis_id}>
                {h.hypothesis_id} · {h.statement.slice(0, 60)}
              </option>
            ))}
          </select>
        </Field>

        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="sf-btn sf-btn-secondary" disabled={!canCheckSpec(draft) || busy !== null || !view} onClick={() => void send(true)}>
            {busy === 'check' ? t('specs.form.checking') : t('specs.form.check')}
          </button>
          <button type="button" className="sf-btn sf-btn-action" disabled={!canProposeSpec(draft) || busy !== null || !view} onClick={() => void send(false)}>
            {busy === 'propose' ? t('specs.form.proposing') : t('specs.form.propose')}
          </button>
        </div>
        {!canProposeSpec(draft) && !busy && <p className="m-0 text-[13px] text-ink-4">{t('specs.form.needMore')}</p>}
        {error && <ErrorNotice>{error}</ErrorNotice>}
        {checked && (
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">
              {checked.coverage
                ? t('specs.form.checked', {
                    withSignal: checked.coverage.weeks_with_signal,
                    weeks: checked.coverage.weeks_in_window,
                    median: checked.coverage.median_symbols,
                    sha: (checked.spec_sha256 ?? '').slice(0, 12),
                  })
                : t('specs.form.checkedNoSignal', { sha: (checked.spec_sha256 ?? '').slice(0, 12) })}
            </span>
          </div>
        )}
        {done && (
          <div className="sf-notice" data-tone="up" role="status">
            <span className="min-w-0 break-words">{t('specs.form.proposed', { id: done })}</span>
          </div>
        )}
      </div>

      <div className="min-w-0 space-y-4">
        <RunCostNotice view={view} />
        <div className="space-y-1.5 text-[13px] leading-relaxed text-ink-3">
          <p className="m-0">
            {t('specs.form.fixed', {
              bps: form?.cost_bps_per_side ?? null,
              boot: form?.statistics.n_boot ?? null,
              block: form?.statistics.block_weeks ?? null,
            })}
          </p>
          <p className="m-0">{t('specs.form.weights')}</p>
          <p className="m-0 font-code text-[12px] text-ink-4">{universeName(t, universeFor(draft, form))}</p>
        </div>
      </div>
    </div>
  );
};

const StrategyNextStepGuide: React.FC<{
  record: RunRecord<StrategySpec>;
  benchmark: number | null;
  liveStrategyIds?: ReadonlySet<string>;
  inline?: boolean;
}> = ({ record, benchmark, liveStrategyIds, inline = false }) => {
  const { t } = useI18n();
  const spec = record.spec;
  const s = record.summary;
  const isLive =
    !!liveStrategyIds?.has(record.record_id) ||
    (spec.signal?.source === 'model_experiment' && !!liveStrategyIds?.has(spec.signal.record_id));
  const sharpe = s?.sharpe_annualized ?? null;
  const mean2x = s?.mean_weekly_2x_cost ?? null;
  const strong =
    sharpe !== null &&
    benchmark !== null &&
    sharpe > benchmark &&
    mean2x !== null &&
    mean2x > 0;
  const marginal =
    !strong &&
    sharpe !== null &&
    (benchmark === null ? sharpe > 0 : sharpe > benchmark * 0.8) &&
    (mean2x === null || mean2x >= 0);

  const tone = strong ? 'up' : marginal ? 'tide' : 'warn';
  const diagnosis = strong
    ? t('specs.guide.diagStrong', { sharpe: num(sharpe, 2), bench: num(benchmark, 2), mean2x: pct(mean2x, 3) })
    : marginal
    ? t('specs.guide.diagMarginal', { sharpe: num(sharpe, 2), bench: num(benchmark, 2), mean2x: pct(mean2x, 3) })
    : t('specs.guide.diagNegative', { sharpe: num(sharpe, 2), bench: num(benchmark, 2), mean2x: pct(mean2x, 3) });

  const signalFactor = spec.signal?.source === 'panel_factor' ? spec.signal.factor : null;
  const signalExp = spec.signal?.source === 'model_experiment' ? spec.signal.record_id : null;

  return (
    <NextStepGuide
      badge={t('specs.guide.badge')}
      tone={tone}
      diagnosis={diagnosis}
      note={t('specs.guide.note')}
      inline={inline}
      actions={[
        {
          label: t('specs.guide.cloneVariant'),
          primary: true,
          onClick: () => {
            saveGuidedWorkflow({
              ideaText: record.name,
              hypothesisId: record.hypothesis_id ?? null,
              statement: `${record.name} · ${t('specs.guide.variantTag')}`,
              direction: spec.rule.direction === 'short' ? 'short' : 'long',
              target: 'strategy_spec',
              rationale: diagnosis,
              missingItems: [],
              suggestions: [],
              prefill: {
                name: `${record.name} · ${t('specs.guide.variantTag')}`,
                universe: spec.universe,
                symbols: spec.symbols ?? [],
                rule: spec.rule.kind,
                direction: spec.rule.direction === 'short' ? 'short' : 'long',
                quantile: spec.rule.quantile,
                perLeg: spec.rule.per_leg,
                signalSource: spec.signal?.source,
                factor: signalFactor ?? undefined,
                experiment: signalExp ?? undefined,
              },
              mode: 'rule_fallback',
              model: null,
              updatedAt: new Date().toISOString(),
              sourceRecord: { id: record.record_id, stage: 'strategy', verdict: `Sharpe ${num(sharpe, 2)}` },
            });
            document.getElementById('strategy-spec-anchor')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
          },
        },
        ...(signalFactor
          ? [
              {
                label: t('specs.guide.toModel'),
                onClick: () =>
                  jumpGuidedWorkflow(
                    {
                      ideaText: record.name,
                      hypothesisId: record.hypothesis_id ?? null,
                      statement: t('specs.guide.modelStatement', { factor: signalFactor }),
                      direction: spec.rule.direction === 'short' ? 'short' : 'long',
                      target: 'model_experiment',
                      rationale: diagnosis,
                      missingItems: [],
                      suggestions: [],
                      prefill: {
                        name: t('specs.guide.modelName', { factor: signalFactor }),
                        panelFactor: signalFactor,
                        family: 'ridge',
                      },
                      mode: 'rule_fallback',
                      model: null,
                      updatedAt: new Date().toISOString(),
                      sourceRecord: { id: record.record_id, stage: 'strategy', verdict: `Sharpe ${num(sharpe, 2)}` },
                    },
                    '#/research/experiments',
                  ),
              },
            ]
          : []),
        {
          label: t('specs.guide.toHypothesis'),
          onClick: () =>
            jumpGuidedWorkflow(
              {
                ideaText: record.name,
                hypothesisId: record.hypothesis_id ?? null,
                statement: t('specs.guide.revStatement', { name: record.name }),
                direction: spec.rule.direction === 'short' ? 'short' : 'long',
                target: 'hypothesis_revision',
                rationale: diagnosis,
                missingItems: [],
                suggestions: [],
                prefill: {
                  kind: signalFactor ? 'factor' : 'strategy',
                  frequency: 'weekly',
                  shape: spec.rule.kind === 'trend_sign' ? 'single_asset_timing' : 'cross_section',
                  direction: spec.rule.direction === 'short' ? 'short' : 'long',
                  statement: t('specs.guide.revStatement', { name: record.name }),
                  mechanism: t('specs.guide.revMechanism', {
                    id: record.record_id,
                    sharpe: num(sharpe, 2),
                    mean2x: pct(mean2x, 3),
                  }),
                  falsification: t('specs.guide.revFalsification'),
                  supersedes: record.hypothesis_id ?? '',
                },
                mode: 'rule_fallback',
                model: null,
                updatedAt: new Date().toISOString(),
                sourceRecord: { id: record.record_id, stage: 'strategy', verdict: `Sharpe ${num(sharpe, 2)}` },
                supersedesHypothesisId: record.hypothesis_id ?? null,
              },
              '#/research/validation',
            ),
        },
        {
          label: t('specs.guide.toIncubation'),
          disabled: !isLive,
          disabledReason: t('specs.guide.notLiveHint'),
          onClick: () => {
            window.location.hash = '#/models/strategies';
          },
        },
      ]}
    />
  );
};

/** The spec form (collapsed until asked for) and the specs started in the interface, unified in one view. */
export const StrategySpecSection: React.FC<{
  guided?: StrategyGuidedLike | null;
  embedded?: boolean;
  liveStrategyIds?: ReadonlySet<string>;
  /** The run list is portaled into the shared workbench ledger. */
  ledger?: boolean;
  recordsHost?: HTMLElement | null;
  seed?: { rev: number; draft: SpecDraft } | null;
  refreshToken?: number;
}> = ({ guided, embedded = false, liveStrategyIds, ledger = false, recordsHost = null, seed = null, refreshToken = 0 }) => {
  const { t } = useI18n();
  const specs = useStrategySpecs();
  const [formOpen, setFormOpen] = useState(() => guided?.target === 'strategy_spec');

  useEffect(() => {
    if (guided?.target === 'strategy_spec') setFormOpen(true);
  }, [guided]);
  useEffect(() => {
    if (seed) setFormOpen(true);
  }, [seed]);
  const view = specs.data;
  const refresh = specs.refresh;
  const busy = anyBusy(view);
  useEffect(() => {
    if (refreshToken > 0) void refresh();
  }, [refreshToken, refresh]);

  useEffect(() => {
    if (!busy) return undefined;
    const timer = window.setInterval(() => void refresh(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [busy, refresh]);

  const recordsList = (
    <RunRecordList
      view={view}
      error={specs.error}
      describe={record => describeSpec(t, record.spec as StrategySpec)}
      actions={actions}
      onChanged={() => void refresh()}
      views={{
        nextStep: (record, benchmark) => (
          <StrategyNextStepGuide
            record={record as RunRecord<StrategySpec>}
            benchmark={benchmark}
            liveStrategyIds={liveStrategyIds}
          />
        ),
      }}
    />
  );

  const body = (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="m-0 text-[13px] text-ink-3">{t('specs.section.recordsMeta')}</p>
        <button type="button" className="sf-btn sf-btn-secondary" aria-expanded={formOpen} onClick={() => setFormOpen(v => !v)}>
          {formOpen ? t('specs.section.close') : t('specs.section.open')}
        </button>
      </div>
      {formOpen && (
        <div className="border-t border-line pt-4">
          <SpecForm view={view} onProposed={() => void refresh()} guided={guided} seed={seed} />
        </div>
      )}
      {!ledger && (
        <div className="border-t border-line pt-4 space-y-2">
          <h4 className="sf-subhead">{t('specs.section.recordsTitle')}</h4>
          {recordsList}
        </div>
      )}
    </div>
  );

  if (ledger) {
    return (
      <>
        <div id="strategy-spec-anchor" className="min-w-0">
          {body}
        </div>
        {recordsHost
          ? createPortal(
              <Panel
                title={t('backtests.workbench.recordsTitle')}
                meta={t('backtests.workbench.recordsMeta', { mode: t('backtests.workbench.tabWeekly') })}
                className="min-w-0"
              >
                {recordsList}
              </Panel>,
              recordsHost,
            )
          : null}
      </>
    );
  }

  if (embedded) {
    return (
      <div id="strategy-spec-anchor" className="min-w-0">
        {body}
      </div>
    );
  }

  return (
    <div id="strategy-spec-anchor">
      <Panel
        title={t('specs.section.title')}
        meta={t('specs.section.meta')}
        badge={<Tag tone="sim">{t('common.research.exploratory')}</Tag>}
        className="min-w-0"
      >
        {body}
      </Panel>
    </div>
  );
};
