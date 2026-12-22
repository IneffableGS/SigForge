import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowLeft, CheckCircle2, Download, Lock, Play, RefreshCw, RotateCcw, Save, ShieldAlert } from 'lucide-react';

import {
  approveWorkbenchRun,
  compareWorkbenchRuns,
  fetchDraftDiff,
  fetchStrategyDrafts,
  fetchStrategySchema,
  fetchWorkbenchRunDetail,
  fetchWorkbenchRunLog,
  fetchWorkbenchRuns,
  fetchWorkbenchRunTrades,
  proposeWorkbenchRun,
  saveStrategyDraft,
  validateStrategyConfig,
  type CompareRunsResponse,
  type CsMaptKind,
  type CsMaptStrategyId,
  type DraftRecord,
  type ParamDiffRow,
  type RunLogResponse,
  type RunTradesResponse,
  type StrategySchemaResponse,
  type ValidateResponse,
  type WorkbenchParamDef,
  type WorkbenchRunDetail,
  type WorkbenchRunItem,
} from '../../../api/csMaptWorkbench';
import { useI18n } from '../../../i18n';
import { Panel, ScreenHead } from '../../ui/Panel';
import { Readout, ReadoutItem } from '../../ui/Readout';
import { Tag } from '../../ui/Tag';
import { FactorAttributionBarsSvg, MultiEquitySvg, SensitivityHeatmapSvg } from './CsMaptCharts';

type WorkbenchTab = 'overview' | 'parameters' | 'governance' | 'runs' | 'results' | 'compare';

function fmtPct(v: unknown): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '--';
  return `${(v * 100).toFixed(2)}%`;
}

function fmtNum(v: unknown, digits = 3): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '--';
  return v.toFixed(digits);
}

function parseNumberList(raw: string): number[] {
  return raw
    .split(',')
    .map(s => Number(s.trim()))
    .filter(n => Number.isFinite(n));
}

export const CsMaptStrategyWorkbench: React.FC<{
  strategyId: CsMaptStrategyId;
  onBack: () => void;
}> = ({ strategyId, onBack }) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';

  const [tab, setTab] = useState<WorkbenchTab>('overview');
  const [schema, setSchema] = useState<StrategySchemaResponse | null>(null);
  const [mode, setMode] = useState<string>('L2');
  const [params, setParams] = useState<Record<string, unknown>>({});
  const [validation, setValidation] = useState<ValidateResponse | null>(null);
  const [drafts, setDrafts] = useState<DraftRecord[]>([]);
  const [selectedDraftId, setSelectedDraftId] = useState<string>('');
  const [draftName, setDraftName] = useState<string>('');
  const [draftNote, setDraftNote] = useState<string>('');
  const [diffBase, setDiffBase] = useState<string>('default');
  const [diffTarget, setDiffTarget] = useState<string>('v1');
  const [diffRows, setDiffRows] = useState<ParamDiffRow[]>([]);

  const [showAdvanced, setShowAdvanced] = useState<boolean>(false);
  const [paramQuery, setParamQuery] = useState<string>('');
  const [highlightParam, setHighlightParam] = useState<string | null>(null);

  // Bounded 1D/2D Sensitivity Grid state
  const [gridEnabled, setGridEnabled] = useState<boolean>(false);
  const [axis1Param, setAxis1Param] = useState<string>('');
  const [axis1Vals, setAxis1Vals] = useState<string>('');
  const [axis2Param, setAxis2Param] = useState<string>('');
  const [axis2Vals, setAxis2Vals] = useState<string>('');

  // Proposal & Owner Double-Confirmation Approval state
  const [runName, setRunName] = useState<string>('');
  const [submittedBy, setSubmittedBy] = useState<string>('IneffableGS');
  const [proposedRecord, setProposedRecord] = useState<WorkbenchRunDetail | null>(null);
  const [confirmId, setConfirmId] = useState<string>('');
  const [approvedBy, setApprovedBy] = useState<string>('IneffableGS');
  const [confirmShaPrefix, setConfirmShaPrefix] = useState<string>('');
  const [disclosureAck, setDisclosureAck] = useState<boolean>(false);

  // Runs, Logs, Results & Compare state
  const [runsList, setRunsList] = useState<WorkbenchRunItem[]>([]);
  const [selectedRun, setSelectedRun] = useState<WorkbenchRunDetail | null>(null);
  const [runLog, setRunLog] = useState<RunLogResponse | null>(null);
  const [tradesPage, setTradesPage] = useState<RunTradesResponse | null>(null);
  const [tradeSymbolFilter, setTradeSymbolFilter] = useState<string>('');
  const [compareBasket, setCompareBasket] = useState<{ kind: CsMaptKind; record_id: string }[]>([]);
  const [compareResult, setCompareResult] = useState<CompareRunsResponse | null>(null);

  const [banner, setBanner] = useState<{ tone: 'up' | 'down' | 'warn'; text: string } | null>(null);
  const [busy, setBusy] = useState<boolean>(false);

  const loadRuns = useCallback(async () => {
    try {
      const r = await fetchWorkbenchRuns(strategyId);
      setRunsList(r.items);
    } catch {
      // keep existing
    }
  }, [strategyId]);

  const loadDrafts = useCallback(async () => {
    try {
      const r = await fetchStrategyDrafts(strategyId);
      setDrafts(r.drafts);
    } catch {
      // keep existing
    }
  }, [strategyId]);

  // Initial load on strategy change
  useEffect(() => {
    const ctrl = new AbortController();
    setBanner(null);
    setSelectedRun(null);
    setProposedRecord(null);
    setCompareBasket([]);
    setCompareResult(null);
    void fetchStrategySchema(strategyId, ctrl.signal)
      .then(sc => {
        if (ctrl.signal.aborted) return;
        setSchema(sc);
        setMode(sc.default_mode);
        const defs: Record<string, unknown> = {};
        for (const p of sc.parameters) defs[p.id] = p.default;
        setParams(defs);
        const sensParams = sc.parameters.filter(p => p.sensitivity_eligible && p.state === 'EDITABLE');
        if (sensParams[0]) setAxis1Param(sensParams[0].id);
        setRunName(`${strategyId}-${sc.default_mode}-01`);
      })
      .catch(err => {
        if (!ctrl.signal.aborted) {
          setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
        }
      });
    void loadDrafts();
    void loadRuns();
    return () => ctrl.abort();
  }, [strategyId, loadDrafts, loadRuns]);

  const sensitivityGridPayload = useMemo(() => {
    if (!gridEnabled || !axis1Param) return null;
    const v1 = parseNumberList(axis1Vals);
    if (v1.length < 2) return null;
    const axes: { param_id: string; values: number[] }[] = [{ param_id: axis1Param, values: v1 }];
    if (axis2Param && axis2Param !== axis1Param) {
      const v2 = parseNumberList(axis2Vals);
      if (v2.length >= 2) axes.push({ param_id: axis2Param, values: v2 });
    }
    return { axes };
  }, [gridEnabled, axis1Param, axis1Vals, axis2Param, axis2Vals]);

  // Live backend validation whenever params, mode, or grid change
  useEffect(() => {
    if (!schema || Object.keys(params).length === 0) return;
    const handle = window.setTimeout(() => {
      void validateStrategyConfig({
        strategy_id: strategyId,
        mode,
        params,
        sensitivity_grid: sensitivityGridPayload,
      })
        .then(setValidation)
        .catch(() => {});
    }, 180);
    return () => window.clearTimeout(handle);
  }, [schema, strategyId, mode, params, sensitivityGridPayload]);

  // Poll live log when selected run is active
  useEffect(() => {
    if (!selectedRun) return;
    const active = selectedRun.state === 'QUEUED' || selectedRun.state === 'RUNNING';
    const fetchLogAndDetail = () => {
      void fetchWorkbenchRunLog(selectedRun.kind, selectedRun.record_id).then(setRunLog).catch(() => {});
      if (active) {
        void fetchWorkbenchRunDetail(selectedRun.kind, selectedRun.record_id).then(setSelectedRun).catch(() => {});
      }
    };
    fetchLogAndDetail();
    if (!active) return;
    const id = window.setInterval(fetchLogAndDetail, 2500);
    return () => window.clearInterval(id);
  }, [selectedRun?.record_id, selectedRun?.kind, selectedRun?.state]);

  const setParamValue = (pid: string, val: unknown) => {
    setParams(prev => ({ ...prev, [pid]: val }));
  };

  const applyPreset = (presetId: string) => {
    if (!schema) return;
    const preset = schema.presets.find(p => p.preset_id === presetId);
    if (!preset) return;
    const next: Record<string, unknown> = {};
    for (const p of schema.parameters) next[p.id] = p.default;
    Object.assign(next, preset.values);
    setMode(preset.mode);
    setParams(next);
  };

  const restoreDefaults = () => {
    if (!schema) return;
    const next: Record<string, unknown> = {};
    for (const p of schema.parameters) next[p.id] = p.default;
    setParams(next);
    setMode(schema.default_mode);
  };

  const normalizeCsWeights = (equal = false) => {
    const enabled = Array.isArray(params['cs.factors.enabled'])
      ? (params['cs.factors.enabled'] as string[]).filter(f => f !== 'F4')
      : [];
    if (enabled.length === 0) return;
    const cur = (params['cs.factors.weights'] as Record<string, number>) || {};
    const next: Record<string, number> = { ...cur };
    if (equal) {
      const w = Number((1 / enabled.length).toFixed(4));
      for (const k of Object.keys(next)) next[k] = enabled.includes(k) ? w : 0;
      for (const f of enabled) next[f] = w;
    } else {
      const tot = enabled.reduce((acc, f) => acc + Math.max(0, Number(cur[f] ?? 0)), 0);
      for (const k of Object.keys(next)) {
        if (!enabled.includes(k)) next[k] = 0;
        else next[k] = tot > 0 ? Number((Math.max(0, Number(cur[k] ?? 0)) / tot).toFixed(4)) : Number((1 / enabled.length).toFixed(4));
      }
    }
    setParamValue('cs.factors.weights', next);
  };

  const handleSaveDraft = async () => {
    const name = draftName.trim() || `${strategyId}-draft`;
    setBusy(true);
    setBanner(null);
    try {
      const res = await saveStrategyDraft({
        strategy_id: strategyId,
        name,
        mode,
        params,
        note: draftNote,
        draft_id: selectedDraftId || null,
        sensitivity_grid: sensitivityGridPayload,
      });
      setSelectedDraftId(res.draft_id);
      setDraftName(name);
      setDraftNote('');
      setBanner({ tone: 'up', text: t('csMaptWorkbench.params.savedOk', { ver: res.version_no }) });
      await loadDrafts();
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const handleRunDiff = async () => {
    if (!selectedDraftId) return;
    try {
      const res = await fetchDraftDiff(selectedDraftId, strategyId, diffBase, diffTarget);
      setDiffRows(res.diffs);
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    }
  };

  const handlePropose = async () => {
    setBusy(true);
    setBanner(null);
    try {
      const res = await proposeWorkbenchRun({
        strategy_id: strategyId,
        name: runName.trim() || `${strategyId}-${mode}`,
        mode,
        params,
        sensitivity_grid: sensitivityGridPayload,
        submitted_by: submittedBy.trim() || 'owner',
      });
      if (res.record) {
        setProposedRecord(res.record);
        setBanner({
          tone: 'up',
          text: t('csMaptWorkbench.governance.proposedOk', {
            id: res.record.record_id,
            sha: res.record.spec_sha256.slice(0, 8),
          }),
        });
        await loadRuns();
      }
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const handleApprove = async () => {
    if (!proposedRecord) return;
    if (confirmShaPrefix.trim().toLowerCase() !== proposedRecord.spec_sha256.slice(0, 8).toLowerCase()) {
      setBanner({ tone: 'down', text: 'SHA256_PREFIX_MISMATCH' });
      return;
    }
    setBusy(true);
    setBanner(null);
    try {
      await approveWorkbenchRun(proposedRecord.kind, proposedRecord.record_id, {
        confirm: confirmId.trim(),
        approved_by: approvedBy.trim(),
        confirm_spec_sha256: proposedRecord.spec_sha256,
        risk_disclosure_ack: disclosureAck,
      });
      setBanner({ tone: 'up', text: t('csMaptWorkbench.governance.approvedOk', { id: proposedRecord.record_id }) });
      const det = await fetchWorkbenchRunDetail(proposedRecord.kind, proposedRecord.record_id);
      setSelectedRun(det);
      setTab('runs');
      await loadRuns();
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const openRunDetail = async (item: WorkbenchRunItem, targetTab: WorkbenchTab = 'results') => {
    try {
      const det = await fetchWorkbenchRunDetail(item.kind, item.record_id);
      setSelectedRun(det);
      const tr = await fetchWorkbenchRunTrades(item.kind, item.record_id, 1, 50);
      setTradesPage(tr);
      const lg = await fetchWorkbenchRunLog(item.kind, item.record_id, 200);
      setRunLog(lg);
      setTab(targetTab);
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    }
  };

  const toggleCompare = (item: WorkbenchRunItem) => {
    setCompareBasket(prev => {
      const exists = prev.some(x => x.record_id === item.record_id);
      if (exists) return prev.filter(x => x.record_id !== item.record_id);
      if (prev.length >= 4) return prev;
      return [...prev, { kind: item.kind, record_id: item.record_id }];
    });
  };

  const handleRunCompare = async () => {
    if (compareBasket.length < 2) return;
    setBusy(true);
    try {
      const res = await compareWorkbenchRuns(compareBasket);
      setCompareResult(res);
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const exportTradesCsv = () => {
    if (!tradesPage || tradesPage.rows.length === 0) return;
    const cols = Object.keys(tradesPage.rows[0]);
    const csv = [
      cols.join(','),
      ...tradesPage.rows.map(r => cols.map(c => JSON.stringify(r[c] ?? '')).join(',')),
    ].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${tradesPage.record_id}_trades_research_only.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const groupedParams = useMemo(() => {
    if (!schema) return [];
    const q = paramQuery.trim().toLowerCase();
    const list = schema.parameters.filter(p => {
      if (!showAdvanced && p.tier === 'advanced') return false;
      if (strategyId === 'CS-MAPT-CS' && (p.id === 'cs.factors.enabled' || p.id === 'cs.factors.weights')) return false;
      if (!q) return true;
      return (
        p.id.toLowerCase().includes(q) ||
        p.label_zh.toLowerCase().includes(q) ||
        p.label_en.toLowerCase().includes(q) ||
        p.math_symbol.toLowerCase().includes(q)
      );
    });
    const groups = new Map<string, WorkbenchParamDef[]>();
    for (const p of list) {
      const arr = groups.get(p.group) ?? [];
      arr.push(p);
      groups.set(p.group, arr);
    }
    return Array.from(groups.entries());
  }, [schema, showAdvanced, paramQuery, strategyId]);

  const jumpToParam = (pid: string) => {
    setShowAdvanced(true);
    setHighlightParam(pid);
    setTab('parameters');
  };

  const auth = validation?.authorization ?? schema?.authorization;
  const resultObj = (selectedRun?.result ?? null) as Record<string, unknown> | null;
  const summaryObj = (resultObj?.summary ?? null) as Record<string, unknown> | null;
  const equityCurve = (resultObj?.equity_curve ?? []) as { timestamp_ms: number; equity: number; drawdown?: number }[];
  const sensResults = (resultObj?.sensitivity_results ?? []) as {
    point: Record<string, unknown>;
    status?: string;
    summary?: Record<string, unknown> | null;
  }[];

  const tabs: { id: WorkbenchTab; label: string }[] = [
    { id: 'overview', label: t('csMaptWorkbench.nav.overview') },
    { id: 'parameters', label: t('csMaptWorkbench.nav.parameters') },
    { id: 'governance', label: t('csMaptWorkbench.nav.governance') },
    { id: 'runs', label: t('csMaptWorkbench.nav.runs') },
    { id: 'results', label: t('csMaptWorkbench.nav.results') },
    { id: 'compare', label: t('csMaptWorkbench.nav.compare') },
  ];

  const renderParamControl = (p: WorkbenchParamDef) => {
    const val = params[p.id];
    const disabled = p.state !== 'EDITABLE';
    const isHighlighted = highlightParam === p.id;
    const stateTag =
      p.state === 'DATA_BLOCKED'
        ? <Tag tone="down">{t('csMaptWorkbench.params.stateBlocked')}</Tag>
        : p.state === 'GOVERNANCE_LOCKED'
          ? <Tag tone="warn"><Lock className="inline h-3 w-3 mr-1" />{t('csMaptWorkbench.params.stateLocked')}</Tag>
          : p.state === 'DERIVED_READONLY'
            ? <Tag tone="neutral">{t('csMaptWorkbench.params.stateDerived')}</Tag>
            : <Tag tone="up">{t('csMaptWorkbench.params.stateEditable')}</Tag>;

    return (
      <div
        key={p.id}
        className={`p-3 border ${isHighlighted ? 'border-[#0462d3] bg-[#f0f6ff]' : 'border-line bg-white'} space-y-1.5`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="text-[13.5px] font-semibold text-ink">{isEn ? p.label_en : p.label_zh}</span>
            <span className="ml-2 font-code text-[11.5px] text-ink-3">{p.id}</span>
            {p.math_symbol && <span className="ml-2 font-code text-[11.5px] text-[#4e41bb]">[{p.math_symbol}]</span>}
          </div>
          {stateTag}
        </div>
        <p className="text-[12px] text-ink-3">{p.description_zh}</p>
        {p.blocker_reason_zh && (
          <p className="text-[12px] text-down font-code">{p.blocker_code}: {p.blocker_reason_zh}</p>
        )}
        <div className="pt-1">
          {p.type === 'boolean' && (
            <label className="inline-flex items-center gap-2 text-[13px]">
              <input
                type="checkbox"
                checked={Boolean(val)}
                disabled={disabled}
                onChange={e => setParamValue(p.id, e.target.checked)}
              />
              <span className="font-code">{String(Boolean(val))}</span>
            </label>
          )}
          {p.type === 'enum' && (
            <select
              className="sf-field w-full"
              disabled={disabled}
              value={String(val ?? '')}
              onChange={e => {
                const opt = p.options?.find(o => String(o.value) === e.target.value);
                setParamValue(p.id, opt ? opt.value : e.target.value);
              }}
            >
              {(p.options ?? []).map(o => (
                <option key={String(o.value)} value={String(o.value)}>
                  {isEn ? o.label_en : o.label_zh}
                </option>
              ))}
            </select>
          )}
          {p.type === 'multi_enum' && (
            <div className="flex flex-wrap gap-2">
              {(p.options ?? []).map(o => {
                const arr = Array.isArray(val) ? val : [];
                const checked = arr.includes(o.value);
                return (
                  <label
                    key={String(o.value)}
                    className={`inline-flex items-center gap-1.5 border px-2 py-1 text-[12px] ${o.blocked ? 'border-[#f2c2ca] bg-[#fbecee] text-down' : 'border-line bg-[#fafafa]'}`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={disabled || Boolean(o.blocked)}
                      onChange={e => {
                        const next = e.target.checked ? [...arr, o.value] : arr.filter(x => x !== o.value);
                        setParamValue(p.id, next);
                      }}
                    />
                    <span>{isEn ? o.label_en : o.label_zh}</span>
                  </label>
                );
              })}
            </div>
          )}
          {(p.type === 'number' || p.type === 'integer') && (
            <div className="flex items-center gap-2">
              <input
                type="number"
                className="sf-field w-40 font-code"
                disabled={disabled}
                min={p.min ?? undefined}
                max={p.max ?? undefined}
                step={p.step ?? 'any'}
                value={typeof val === 'number' ? val : ''}
                onChange={e => {
                  const n = Number(e.target.value);
                  if (Number.isFinite(n)) setParamValue(p.id, p.type === 'integer' ? Math.round(n) : n);
                }}
              />
              {p.unit && <span className="font-code text-[12px] text-ink-3">{p.unit}</span>}
              {p.min !== null && p.max !== null && (
                <span className="font-code text-[11px] text-ink-3">[{p.min} .. {p.max}]</span>
              )}
            </div>
          )}
          {(p.type === 'date' || p.type === 'string') && (
            <input
              type={p.type === 'date' ? 'date' : 'text'}
              className="sf-field w-56 font-code"
              disabled={disabled}
              value={String(val ?? '')}
              onChange={e => setParamValue(p.id, e.target.value)}
            />
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <ScreenHead
        title={`${strategyId} · ${schema ? (isEn ? schema.name_en : schema.name_zh) : ''}`}
        lede={schema ? (isEn ? schema.subtitle_en : schema.subtitle_zh) : ''}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Tag tone="sim">{t('csMaptWorkbench.hub.researchOnlyBadge')}</Tag>
            <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={onBack}>
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('csMaptWorkbench.nav.backToHub')}</span>
            </button>
          </div>
        }
      >
        <div className="flex flex-wrap items-center gap-2 pb-3">
          {(schema?.supported_modes ?? []).map(m => (
            <button
              key={m}
              type="button"
              className={`sf-btn sf-btn-sm ${mode === m ? 'sf-btn-action' : 'sf-btn-secondary'}`}
              onClick={() => setMode(m)}
            >
              {m}
            </button>
          ))}
        </div>
        <Readout label={strategyId}>
          <ReadoutItem lead label={t('csMaptWorkbench.header.mode')} value={mode} />
          <ReadoutItem
            label={t('csMaptWorkbench.header.specSha')}
            value={validation?.spec_sha256_short ?? '--'}
            note={validation?.spec_sha256 ? validation.spec_sha256.slice(0, 24) + '…' : '--'}
          />
          <ReadoutItem
            label={t('csMaptWorkbench.header.dataQual')}
            value={
              !validation
                ? '--'
                : validation.executable
                  ? t('csMaptWorkbench.header.executable')
                  : validation.valid
                    ? t('csMaptWorkbench.header.blocked')
                    : t('csMaptWorkbench.header.invalid')
            }
            tone={validation?.executable ? 'up' : 'warn'}
          />
          <ReadoutItem
            label={t('csMaptWorkbench.header.trials')}
            value={
              validation && auth
                ? `${validation.estimated_trials} / ${auth.remaining_trials}`
                : '--'
            }
            tone={auth && auth.remaining_trials > 0 ? undefined : 'warn'}
          />
        </Readout>
      </ScreenHead>

      {banner && (
        <div className="sf-notice" data-tone={banner.tone === 'down' ? 'down' : banner.tone === 'warn' ? 'warn' : undefined} role="status">
          <span>{banner.text}</span>
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 border-b border-line pb-3" role="tablist">
        {tabs.map(item => (
          <button
            key={item.id}
            type="button"
            role="tab"
            data-testid={`wb-tab-${item.id}`}
            aria-selected={tab === item.id}
            className={`sf-btn sf-btn-sm ${tab === item.id ? 'sf-btn-action' : 'sf-btn-secondary'}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {/* TAB 1: Overview & Math */}
      {tab === 'overview' && schema && (
        <div className="space-y-6">
          <Panel
            title={t('csMaptWorkbench.overview.verdictTitle')}
            badge={<Tag tone="warn">{schema.empirical_verdict.status}</Tag>}
            meta={`${schema.empirical_verdict.experiment_id} · ${schema.empirical_verdict.evidence_ref}`}
          >
            <p className="text-[13.5px] text-ink-2 leading-relaxed">{schema.empirical_verdict.summary_zh}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {schema.empirical_verdict.retained_candidates.map(c => (
                <Tag key={c} tone="sim">{c}</Tag>
              ))}
            </div>
          </Panel>

          <Panel title={t('csMaptWorkbench.overview.formulasTitle')} meta={t('csMaptWorkbench.overview.formulasNote')}>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              {schema.formulas.map(f => (
                <div key={f.id} className="sf-well space-y-2">
                  <h4 className="text-[14px] font-semibold text-ink">{f.title_zh}</h4>
                  <pre className="font-code text-[12px] bg-white border border-line p-2.5 overflow-x-auto text-[#0f172a]">
                    {f.latex}
                  </pre>
                  <p className="text-[12.5px] text-ink-2">{f.note_zh}</p>
                  <div className="flex flex-wrap gap-1.5">
                    {f.linked_params.map(pid => (
                      <button
                        key={pid}
                        type="button"
                        className="sf-btn sf-btn-secondary sf-btn-sm font-code text-[11px]"
                        onClick={() => jumpToParam(pid)}
                      >
                        {pid}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </Panel>

          <Panel title={t('csMaptWorkbench.overview.depsTitle')}>
            <div className="overflow-x-auto">
              <table className="sf-table text-[12.5px]">
                <thead>
                  <tr>
                    <th>{t('csMaptWorkbench.overview.colParam')}</th>
                    <th>{t('csMaptWorkbench.overview.colSource')}</th>
                    <th>{t('csMaptWorkbench.overview.colWarmup')}</th>
                    <th>{t('csMaptWorkbench.overview.colState')}</th>
                    <th>{t('csMaptWorkbench.overview.colConsumer')}</th>
                  </tr>
                </thead>
                <tbody>
                  {schema.parameters.map(p => (
                    <tr key={p.id}>
                      <td className="font-code">{p.id}</td>
                      <td className="font-code text-ink-2">{p.data_source}</td>
                      <td className="font-code text-ink-2">{p.warmup_hint}</td>
                      <td>
                        <Tag tone={p.state === 'EDITABLE' ? 'up' : p.state === 'DATA_BLOCKED' ? 'down' : 'warn'}>
                          {p.state}
                        </Tag>
                      </td>
                      <td className="font-code text-[11.5px] text-ink-3">{p.consumer}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </div>
      )}

      {/* TAB 2: Parameters, Factor Weights & Versioning */}
      {tab === 'parameters' && schema && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1fr_360px]">
          <div className="space-y-4">
            <Panel title={t('csMaptWorkbench.nav.parameters')}>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <label className="space-y-1 text-[12px]">
                  <span className="text-ink-3">{t('csMaptWorkbench.params.presetLabel')}</span>
                  <select className="sf-field w-full" defaultValue="" onChange={e => e.target.value && applyPreset(e.target.value)}>
                    <option value="">--</option>
                    {schema.presets.map(pr => (
                      <option key={pr.preset_id} value={pr.preset_id}>
                        {isEn ? pr.name_en : pr.name_zh}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1 text-[12px]">
                  <span className="text-ink-3">{t('csMaptWorkbench.params.draftLabel')}</span>
                  <select
                    className="sf-field w-full"
                    value={selectedDraftId}
                    onChange={e => {
                      const did = e.target.value;
                      setSelectedDraftId(did);
                      const found = drafts.find(d => d.draft_id === did);
                      if (found && found.versions.length > 0) {
                        const latest = found.versions[found.versions.length - 1];
                        setDraftName(found.name);
                        setMode(latest.mode);
                        setParams(latest.params);
                        setDiffTarget(`v${latest.version_no}`);
                      }
                    }}
                  >
                    <option value="">--</option>
                    {drafts.map(d => (
                      <option key={d.draft_id} value={d.draft_id}>
                        {d.name} (v{d.latest_version} · {d.spec_sha256_short})
                      </option>
                    ))}
                  </select>
                </label>
                <div className="flex items-end gap-2">
                  <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={restoreDefaults}>
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t('csMaptWorkbench.params.restoreDefault')}</span>
                  </button>
                  <button
                    type="button"
                    className={`sf-btn sf-btn-sm ${showAdvanced ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                    onClick={() => setShowAdvanced(s => !s)}
                  >
                    {showAdvanced ? t('csMaptWorkbench.params.tierAll') : t('csMaptWorkbench.params.tierBasic')}
                  </button>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-[1fr_1fr_auto]">
                <input
                  type="text"
                  className="sf-field"
                  placeholder={t('csMaptWorkbench.params.newDraftPlaceholder')}
                  value={draftName}
                  onChange={e => setDraftName(e.target.value)}
                />
                <input
                  type="text"
                  className="sf-field"
                  placeholder={t('csMaptWorkbench.params.notePlaceholder')}
                  value={draftNote}
                  onChange={e => setDraftNote(e.target.value)}
                />
                <button type="button" className="sf-btn sf-btn-secondary" disabled={busy} onClick={handleSaveDraft}>
                  <Save className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t('csMaptWorkbench.params.saveVersion')}</span>
                </button>
              </div>

              <div className="mt-3">
                <input
                  type="search"
                  className="sf-field w-full"
                  placeholder={t('csMaptWorkbench.params.searchPlaceholder')}
                  value={paramQuery}
                  onChange={e => setParamQuery(e.target.value)}
                />
              </div>
            </Panel>

            {/* CS Eight-Factor Matrix */}
            {strategyId === 'CS-MAPT-CS' && (
              <Panel
                title={t('csMaptWorkbench.params.factorMatrixTitle')}
                actions={
                  <div className="flex gap-2">
                    <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => normalizeCsWeights(false)}>
                      {t('csMaptWorkbench.params.normalizeBtn')}
                    </button>
                    <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => normalizeCsWeights(true)}>
                      {t('csMaptWorkbench.params.equalBtn')}
                    </button>
                  </div>
                }
              >
                <div className="space-y-2">
                  {(schema.parameters.find(p => p.id === 'cs.factors.enabled')?.options ?? []).map(opt => {
                    const f = String(opt.value);
                    const enabledArr = Array.isArray(params['cs.factors.enabled']) ? (params['cs.factors.enabled'] as string[]) : [];
                    const isOn = enabledArr.includes(f);
                    const wMap = (params['cs.factors.weights'] as Record<string, number>) || {};
                    const normW = (validation?.derived_values?.normalized_weights as Record<string, number>) || {};
                    return (
                      <div key={f} className="grid grid-cols-[1fr_140px_90px] items-center gap-3 border border-line p-2.5 bg-white text-[13px]">
                        <label className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            disabled={Boolean(opt.blocked)}
                            checked={isOn}
                            onChange={e => {
                              const next = e.target.checked ? [...enabledArr, f] : enabledArr.filter(x => x !== f);
                              setParamValue('cs.factors.enabled', next);
                            }}
                          />
                          <span className="font-code font-semibold">{f}</span>
                          <span className="text-ink-2 text-[12.5px]">{isEn ? opt.label_en : opt.label_zh}</span>
                          {opt.blocked && <Tag tone="down">{opt.blocker_code}</Tag>}
                        </label>
                        <input
                          type="number"
                          className="sf-field font-code text-right"
                          min={0}
                          max={1}
                          step={0.05}
                          disabled={!isOn || Boolean(opt.blocked)}
                          value={isOn ? Number(wMap[f] ?? 0) : 0}
                          onChange={e => {
                            const nextMap = { ...wMap, [f]: Math.max(0, Number(e.target.value) || 0) };
                            setParamValue('cs.factors.weights', nextMap);
                          }}
                        />
                        <span className="font-code text-right text-[12px] text-[#0462d3]">
                          {isOn && normW[f] != null ? `${(normW[f] * 100).toFixed(1)}%` : '--'}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </Panel>
            )}

            {/* Grouped parameter cards */}
            {groupedParams.map(([grp, list]) => (
              <Panel key={grp} title={grp.toUpperCase()}>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {list.map(renderParamControl)}
                </div>
              </Panel>
            ))}

            {/* Version Diff */}
            {selectedDraftId && (
              <Panel title={t('csMaptWorkbench.params.diffTitle')}>
                <div className="flex flex-wrap items-center gap-2 mb-3">
                  <input className="sf-field w-32 font-code" value={diffBase} onChange={e => setDiffBase(e.target.value)} aria-label={t('csMaptWorkbench.params.diffBase')} />
                  <span>→</span>
                  <input className="sf-field w-32 font-code" value={diffTarget} onChange={e => setDiffTarget(e.target.value)} aria-label={t('csMaptWorkbench.params.diffTarget')} />
                  <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={handleRunDiff}>Diff</button>
                </div>
                {diffRows.length === 0 ? (
                  <p className="text-[13px] text-ink-3">{t('csMaptWorkbench.params.diffEmpty')}</p>
                ) : (
                  <table className="sf-table text-[12.5px]">
                    <thead>
                      <tr><th>Param</th><th>Before</th><th>After</th></tr>
                    </thead>
                    <tbody>
                      {diffRows.map(d => (
                        <tr key={d.param_id}>
                          <td className="font-code">{d.param_id}</td>
                          <td className="font-code text-ink-3">{JSON.stringify(d.before)}</td>
                          <td className="font-code text-ink">{JSON.stringify(d.after)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </Panel>
            )}
          </div>

          {/* Sticky validation sidebar */}
          <div className="space-y-4">
            <Panel title={t('csMaptWorkbench.params.sidebarTitle')}>
              <div className="space-y-3 text-[12.5px]">
                <div>
                  <span className="text-ink-3">SHA256: </span>
                  <span className="font-code break-all text-ink">{validation?.spec_sha256 ?? '--'}</span>
                </div>
                {validation && validation.errors.length > 0 && (
                  <div className="space-y-1">
                    <p className="font-semibold text-down">{t('csMaptWorkbench.params.errorsLabel')} ({validation.errors.length})</p>
                    {validation.errors.map((e, i) => (
                      <p key={i} className="text-down font-code text-[11.5px]">{e.code}: {e.message_zh}</p>
                    ))}
                  </div>
                )}
                {validation && validation.blockers.length > 0 && (
                  <div className="space-y-1">
                    <p className="font-semibold text-down">{t('csMaptWorkbench.params.blockersLabel')} ({validation.blockers.length})</p>
                    {validation.blockers.map((b, i) => (
                      <p key={i} className="text-down font-code text-[11.5px]">{b.code}: {b.message_zh}</p>
                    ))}
                  </div>
                )}
                {validation && validation.warnings.length > 0 && (
                  <div className="space-y-1">
                    <p className="font-semibold text-[#9a5c0a]">{t('csMaptWorkbench.params.warningsLabel')} ({validation.warnings.length})</p>
                    {validation.warnings.map((w, i) => (
                      <p key={i} className="text-[#9a5c0a] text-[12px]">{w.code}: {w.message_zh}</p>
                    ))}
                  </div>
                )}
                {validation && (
                  <div className="sf-well space-y-1">
                    <p className="font-semibold text-ink">{t('csMaptWorkbench.params.derivedLabel')}</p>
                    {Object.entries(validation.derived_values).map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-2 font-code text-[11.5px]">
                        <span className="text-ink-3">{k}</span>
                        <span className="text-ink">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</span>
                      </div>
                    ))}
                  </div>
                )}
                <button
                  type="button"
                  className="sf-btn sf-btn-action w-full justify-center"
                  onClick={() => setTab('governance')}
                >
                  {t('csMaptWorkbench.params.goGovernance')}
                </button>
              </div>
            </Panel>
          </div>
        </div>
      )}

      {/* TAB 3: Data Qualification, Sensitivity Grid & Approval */}
      {tab === 'governance' && schema && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Panel title={t('csMaptWorkbench.governance.modesTitle')}>
              <dl className="grid grid-cols-3 gap-3 text-[12.5px]">
                <div className="sf-well">
                  <dt className="text-ink-3">Engineering Ready</dt>
                  <dd className="font-code text-[16px] text-ink">{schema.readiness_summary.engineering_ready_count} / 17</dd>
                </div>
                <div className="sf-well">
                  <dt className="text-ink-3">L3 External Blocked</dt>
                  <dd className="font-code text-[16px] text-down">{schema.readiness_summary.external_blocked_count} / 17</dd>
                </div>
                <div className="sf-well">
                  <dt className="text-ink-3">23 SHA Lock</dt>
                  <dd className="font-code text-[16px] text-up">
                    {schema.readiness_summary.pair_repo_files_all_match ? 'MATCH' : 'DRIFT'}
                  </dd>
                </div>
              </dl>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {schema.readiness_summary.external_evidence_blocked_bindings.map(b => (
                  <Tag key={b} tone="warn">{b}</Tag>
                ))}
              </div>
            </Panel>

            <Panel
              title={t('csMaptWorkbench.governance.authTitle')}
              badge={<Tag tone={auth?.status === 'ACTIVE' ? 'up' : 'warn'}>{auth?.status ?? '--'}</Tag>}
            >
              <div className="space-y-2 text-[13px]">
                {auth?.reason_zh && <p className="text-[#9a5c0a]">{auth.reason_zh}</p>}
                <dl className="grid grid-cols-2 gap-2 font-code text-[12px]">
                  <div><dt className="text-ink-3">Owner</dt><dd>{auth?.owner ?? '--'}</dd></div>
                  <div><dt className="text-ink-3">Remaining Trials</dt><dd>{auth ? `${auth.remaining_trials} / ${auth.max_trials ?? 30}` : '--'}</dd></div>
                  <div><dt className="text-ink-3">Expires</dt><dd>{auth?.expires ?? '--'}</dd></div>
                  <div><dt className="text-ink-3">L3 Promotion</dt><dd>FORBIDDEN</dd></div>
                </dl>
                {auth?.template_path && (
                  <p className="font-code text-[11.5px] text-ink-3">
                    {t('csMaptWorkbench.governance.authTemplateHint', { path: auth.template_path, grant: auth.grant_path })}
                  </p>
                )}
              </div>
            </Panel>
          </div>

          <Panel title={t('csMaptWorkbench.governance.gridTitle')}>
            <label className="inline-flex items-center gap-2 text-[13px] mb-3">
              <input type="checkbox" checked={gridEnabled} onChange={e => setGridEnabled(e.target.checked)} />
              <span>{t('csMaptWorkbench.governance.gridEnable')}</span>
            </label>
            {gridEnabled && (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="space-y-2">
                  <label className="block text-[12px] text-ink-3">{t('csMaptWorkbench.governance.gridAxis1')}</label>
                  <select className="sf-field w-full font-code" value={axis1Param} onChange={e => setAxis1Param(e.target.value)}>
                    {schema.parameters.filter(p => p.sensitivity_eligible && p.state === 'EDITABLE').map(p => (
                      <option key={p.id} value={p.id}>{p.id} ({isEn ? p.label_en : p.label_zh})</option>
                    ))}
                  </select>
                  <input
                    className="sf-field w-full font-code"
                    placeholder={t('csMaptWorkbench.governance.gridValuesPlaceholder')}
                    value={axis1Vals}
                    onChange={e => setAxis1Vals(e.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <label className="block text-[12px] text-ink-3">{t('csMaptWorkbench.governance.gridAxis2')}</label>
                  <select className="sf-field w-full font-code" value={axis2Param} onChange={e => setAxis2Param(e.target.value)}>
                    <option value="">--</option>
                    {schema.parameters.filter(p => p.sensitivity_eligible && p.state === 'EDITABLE' && p.id !== axis1Param).map(p => (
                      <option key={p.id} value={p.id}>{p.id} ({isEn ? p.label_en : p.label_zh})</option>
                    ))}
                  </select>
                  <input
                    className="sf-field w-full font-code"
                    placeholder={t('csMaptWorkbench.governance.gridValuesPlaceholder')}
                    value={axis2Vals}
                    onChange={e => setAxis2Vals(e.target.value)}
                  />
                </div>
                <p className="font-code text-[12px] text-ink-2 md:col-span-2">
                  {t('csMaptWorkbench.governance.gridPointsCount', { count: validation?.sensitivity_points.length ?? 0 })}
                </p>
              </div>
            )}
          </Panel>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Panel title={t('csMaptWorkbench.governance.proposeTitle')}>
              <div className="space-y-3">
                <input
                  className="sf-field w-full"
                  placeholder={t('csMaptWorkbench.governance.runNamePlaceholder')}
                  value={runName}
                  onChange={e => setRunName(e.target.value)}
                />
                <input
                  className="sf-field w-full"
                  placeholder={t('csMaptWorkbench.governance.submitterLabel')}
                  value={submittedBy}
                  onChange={e => setSubmittedBy(e.target.value)}
                />
                <button
                  type="button"
                  className="sf-btn sf-btn-secondary"
                  disabled={busy || !validation?.executable}
                  onClick={handlePropose}
                >
                  {t('csMaptWorkbench.governance.proposeBtn')}
                </button>
              </div>
            </Panel>

            <Panel title={t('csMaptWorkbench.governance.approveTitle')}>
              <div className="space-y-3 text-[13px]">
                {proposedRecord ? (
                  <div className="sf-well font-code text-[12px] space-y-1">
                    <div>record_id: <strong>{proposedRecord.record_id}</strong></div>
                    <div>spec_sha256: <strong>{proposedRecord.spec_sha256.slice(0, 8)}</strong> ({proposedRecord.spec_sha256})</div>
                  </div>
                ) : (
                  <p className="text-ink-3">--</p>
                )}
                <input
                  className="sf-field w-full font-code"
                  placeholder={t('csMaptWorkbench.governance.confirmIdLabel')}
                  value={confirmId}
                  onChange={e => setConfirmId(e.target.value)}
                />
                <input
                  className="sf-field w-full"
                  placeholder={t('csMaptWorkbench.governance.ownerLabel')}
                  value={approvedBy}
                  onChange={e => setApprovedBy(e.target.value)}
                />
                <input
                  className="sf-field w-full font-code"
                  placeholder={t('csMaptWorkbench.governance.confirmShaLabel')}
                  value={confirmShaPrefix}
                  onChange={e => setConfirmShaPrefix(e.target.value)}
                />
                <label className="flex items-start gap-2 text-[12.5px] text-ink-2">
                  <input type="checkbox" checked={disclosureAck} onChange={e => setDisclosureAck(e.target.checked)} />
                  <span>{t('csMaptWorkbench.governance.disclosureAck')}</span>
                </label>
                <button
                  type="button"
                  className="sf-btn sf-btn-action"
                  disabled={busy || !proposedRecord || !disclosureAck}
                  onClick={handleApprove}
                >
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t('csMaptWorkbench.governance.approveBtn')}</span>
                </button>
              </div>
            </Panel>
          </div>
        </div>
      )}

      {/* TAB 4: Runs Queue & Live Logs */}
      {tab === 'runs' && (
        <div className="space-y-6">
          <Panel
            title={t('csMaptWorkbench.runs.title')}
            actions={
              <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => void loadRuns()}>
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t('csMaptWorkbench.runs.refresh')}</span>
              </button>
            }
          >
            {runsList.length === 0 ? (
              <p className="sf-empty">{t('csMaptWorkbench.runs.empty')}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="sf-table text-[12.5px]">
                  <thead>
                    <tr>
                      <th>{t('csMaptWorkbench.runs.colId')}</th>
                      <th>{t('csMaptWorkbench.runs.colName')}</th>
                      <th>{t('csMaptWorkbench.runs.colMode')}</th>
                      <th>{t('csMaptWorkbench.runs.colState')}</th>
                      <th>{t('csMaptWorkbench.runs.colTrials')}</th>
                      <th>{t('csMaptWorkbench.runs.colSha')}</th>
                      <th>{t('csMaptWorkbench.runs.colActions')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runsList.map(r => {
                      const inBasket = compareBasket.some(b => b.record_id === r.record_id);
                      return (
                        <tr key={r.record_id}>
                          <td className="font-code">{r.record_id}</td>
                          <td>{r.name}</td>
                          <td className="font-code">{r.mode}</td>
                          <td>
                            <Tag tone={r.state === 'DONE' ? 'up' : r.state === 'FAILED' ? 'down' : 'sim'}>
                              {r.state}
                            </Tag>
                          </td>
                          <td className="font-code">{r.trials}</td>
                          <td className="font-code">{r.spec_sha256_short}</td>
                          <td className="space-x-2 whitespace-nowrap">
                            <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => void openRunDetail(r, 'results')}>
                              {t('csMaptWorkbench.runs.viewResult')}
                            </button>
                            <button
                              type="button"
                              className={`sf-btn sf-btn-sm ${inBasket ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                              onClick={() => toggleCompare(r)}
                            >
                              {t('csMaptWorkbench.runs.addCompare')}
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

          <Panel
            title={t('csMaptWorkbench.runs.logTitle')}
            meta={runLog ? `${runLog.record_id} · ${t('csMaptWorkbench.runs.heartbeat')}: ${runLog.heartbeat_age_s ?? '--'}s` : undefined}
          >
            {!runLog ? (
              <p className="sf-empty">{t('csMaptWorkbench.runs.logEmpty')}</p>
            ) : (
              <pre className="font-code text-[12px] bg-[#f4f5f7] border border-line p-3 max-h-72 overflow-auto">
                {runLog.lines.length > 0 ? runLog.lines.join('\n') : (runLog.error || '--')}
              </pre>
            )}
          </Panel>
        </div>
      )}

      {/* TAB 5: Results, Attribution & Risk */}
      {tab === 'results' && (
        <div className="space-y-6">
          {!selectedRun || !resultObj ? (
            <Panel title={t('csMaptWorkbench.nav.results')}>
              <p className="sf-empty">{t('csMaptWorkbench.results.empty')}</p>
            </Panel>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <Tag tone="sim">{selectedRun.record_id} · {selectedRun.mode}</Tag>
                {((resultObj.disclosures as string[]) ?? []).map(d => (
                  <Tag key={d} tone="warn">{d}</Tag>
                ))}
              </div>

              {String(resultObj.status || '').startsWith('BLOCKED') && (
                <div className="sf-notice" data-tone="down" role="alert">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  <span>{t('csMaptWorkbench.results.blockedNotice', { status: String(resultObj.status) })}</span>
                </div>
              )}

              {summaryObj && (
                <Readout label={selectedRun.record_id}>
                  <ReadoutItem lead label="Total Return" value={fmtPct(summaryObj.total_return)} />
                  <ReadoutItem label="Sharpe" value={fmtNum(summaryObj.sharpe, 3)} />
                  <ReadoutItem label="Max DD" value={fmtPct(summaryObj.max_drawdown)} tone="down" />
                  <ReadoutItem label="Trades" value={String(summaryObj.n_trades ?? '--')} />
                  <ReadoutItem label="Fees (USDT)" value={fmtNum(summaryObj.total_fees_usdt, 2)} />
                </Readout>
              )}

              {equityCurve.length > 1 && (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Panel title={t('csMaptWorkbench.results.equityTitle')}>
                    <MultiEquitySvg
                      series={[{ id: selectedRun.record_id, label: selectedRun.name, color: '#0462d3', points: equityCurve }]}
                      mode="equity"
                      emptyText="--"
                    />
                  </Panel>
                  <Panel title="Drawdown (%)">
                    <MultiEquitySvg
                      series={[{ id: selectedRun.record_id, label: selectedRun.name, color: '#c22c44', points: equityCurve }]}
                      mode="drawdown"
                      emptyText="--"
                    />
                  </Panel>
                </div>
              )}

              {/* CS Attribution */}
              {strategyId === 'CS-MAPT-CS' && Boolean(resultObj.attribution) && (
                <Panel title={t('csMaptWorkbench.results.attributionTitle')}>
                  <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                    <FactorAttributionBarsSvg
                      entries={Object.entries(((resultObj.attribution as Record<string, Record<string, number>>).by_factor) || {})}
                      emptyText="--"
                    />
                    <FactorAttributionBarsSvg
                      entries={Object.entries(((resultObj.attribution as Record<string, Record<string, number>>).by_symbol) || {})}
                      emptyText="--"
                    />
                  </div>
                </Panel>
              )}

              {/* INTRA Diagnostics */}
              {strategyId === 'CS-MAPT-INTRA' && Boolean(resultObj.diagnostics) && (
                <Panel title={t('csMaptWorkbench.results.intraFunnelTitle')}>
                  <pre className="font-code text-[12px] bg-[#f4f5f7] border border-line p-3 overflow-x-auto">
                    {JSON.stringify(resultObj.diagnostics, null, 2)}
                  </pre>
                </Panel>
              )}

              {/* EVT Matrix & Dual Ledger */}
              {strategyId === 'CS-MAPT-EVT' && Array.isArray(resultObj.evt_matrix) && (
                <Panel title={t('csMaptWorkbench.results.evtMatrixTitle')}>
                  <div className="overflow-x-auto">
                    <table className="sf-table text-[12px]">
                      <thead>
                        <tr><th>Symbol</th><th>Side</th><th>VaR</th><th>ES</th><th>ξ</th><th>Kupiec p</th><th>FZ0(R03)</th><th>ΔFZ0</th></tr>
                      </thead>
                      <tbody>
                        {(resultObj.evt_matrix as Record<string, unknown>[]).map((row, idx) => (
                          <tr key={idx} className="font-code">
                            <td>{String(row.symbol)}</td>
                            <td>{String(row.side)}</td>
                            <td>{fmtPct(row.mean_var)}</td>
                            <td>{fmtPct(row.mean_es)}</td>
                            <td>{fmtNum(row.mean_xi, 3)}</td>
                            <td>{fmtNum(row.kupiec_p, 3)}</td>
                            <td>{fmtNum(row.fz0_r03, 3)}</td>
                            <td>{fmtNum(row.delta_fz0, 3)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Panel>
              )}

              {strategyId === 'CS-MAPT-EVT' && Boolean(resultObj.dual_ledger) && (
                <Panel
                  title={t('csMaptWorkbench.results.dualLedgerTitle')}
                  badge={
                    <Tag tone={(resultObj.summary as Record<string, unknown>)?.reconciled ? 'up' : 'down'}>
                      <CheckCircle2 className="inline h-3.5 w-3.5 mr-1" />
                      {(resultObj.summary as Record<string, unknown>)?.reconciled
                        ? t('csMaptWorkbench.results.reconciledPass')
                        : t('csMaptWorkbench.results.reconciledFail')}
                    </Tag>
                  }
                >
                  <pre className="font-code text-[12px] bg-[#f4f5f7] border border-line p-3 overflow-x-auto">
                    {JSON.stringify(resultObj.dual_ledger, null, 2)}
                  </pre>
                </Panel>
              )}

              {/* Trades Table */}
              <Panel
                title={t('csMaptWorkbench.results.tradesTitle')}
                actions={
                  <div className="flex items-center gap-2">
                    <input
                      className="sf-field w-32 font-code text-[12px]"
                      placeholder="BTCUSDT"
                      value={tradeSymbolFilter}
                      onChange={e => {
                        const v = e.target.value;
                        setTradeSymbolFilter(v);
                        void fetchWorkbenchRunTrades(selectedRun.kind, selectedRun.record_id, 1, 50, v || undefined)
                          .then(setTradesPage)
                          .catch(() => {});
                      }}
                    />
                    <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={exportTradesCsv}>
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{t('csMaptWorkbench.results.exportCsv')}</span>
                    </button>
                  </div>
                }
              >
                {!tradesPage || tradesPage.rows.length === 0 ? (
                  <p className="sf-empty">{t('csMaptWorkbench.results.noTrades')}</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="sf-table text-[12px]">
                      <thead>
                        <tr>
                          {Object.keys(tradesPage.rows[0]).slice(0, 9).map(col => (
                            <th key={col} className="font-code">{col}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {tradesPage.rows.map((row, idx) => (
                          <tr key={idx} className="font-code">
                            {Object.keys(tradesPage.rows[0]).slice(0, 9).map(col => (
                              <td key={col}>{String(row[col] ?? '--')}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Panel>
            </>
          )}
        </div>
      )}

      {/* TAB 6: Sensitivity, Multi-Run Comparison & Dual-Alpha Fusion Contribution */}
      {tab === 'compare' && (
        <div className="space-y-6">
          <Panel title={t('csMaptWorkbench.compare.sensitivityTitle')}>
            <SensitivityHeatmapSvg
              results={sensResults}
              emptyText={t('csMaptWorkbench.compare.sensitivityEmpty')}
            />
          </Panel>

          <Panel
            title={t('csMaptWorkbench.compare.multiRunTitle', { count: compareBasket.length })}
            actions={
              <button
                type="button"
                className="sf-btn sf-btn-action sf-btn-sm"
                disabled={busy || compareBasket.length < 2}
                onClick={handleRunCompare}
              >
                {t('csMaptWorkbench.compare.runCompareBtn')}
              </button>
            }
          >
            {!compareResult ? (
              <p className="sf-empty">{t('csMaptWorkbench.compare.multiRunEmpty')}</p>
            ) : (
              <div className="space-y-4">
                <MultiEquitySvg
                  series={compareResult.series.map((s, idx) => ({
                    id: s.record_id,
                    label: s.label,
                    color: ['#0462d3', '#0d7a50', '#4e41bb', '#9a5c0a'][idx % 4],
                    points: s.equity_curve,
                  }))}
                  emptyText="--"
                />
                <div className="overflow-x-auto">
                  <table className="sf-table text-[12px]">
                    <thead>
                      <tr><th>Record</th><th>Strategy</th><th>Mode</th><th>Return</th><th>Sharpe</th><th>MaxDD</th><th>Diff Params</th></tr>
                    </thead>
                    <tbody>
                      {compareResult.runs.map(r => (
                        <tr key={r.record_id} className="font-code">
                          <td>{r.record_id}</td>
                          <td>{r.strategy_id}</td>
                          <td>{r.mode}</td>
                          <td>{fmtPct(r.summary?.total_return)}</td>
                          <td>{fmtNum(r.summary?.sharpe, 3)}</td>
                          <td>{fmtPct(r.summary?.max_drawdown)}</td>
                          <td>{r.diffs_vs_first.map(d => `${d.param_id}:${JSON.stringify(d.after)}`).join('; ') || '--'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </Panel>

          <Panel title={t('csMaptWorkbench.compare.fusionTitle')}>
            {resultObj?.fusion_comparison ? (
              <MultiEquitySvg
                series={[
                  {
                    id: 'cs_only',
                    label: 'CS Only',
                    color: '#0462d3',
                    points: (((resultObj.fusion_comparison as Record<string, { equity_curve?: { timestamp_ms: number; equity: number }[] }>).cs_only?.equity_curve) ?? []),
                  },
                  {
                    id: 'intra_only',
                    label: 'INTRA Only',
                    color: '#9a5c0a',
                    points: (((resultObj.fusion_comparison as Record<string, { equity_curve?: { timestamp_ms: number; equity: number }[] }>).intra_only?.equity_curve) ?? []),
                  },
                  {
                    id: 'fusion',
                    label: 'Synchronized Dual-Alpha Fusion',
                    color: '#0d7a50',
                    points: equityCurve,
                  },
                ]}
                emptyText={t('csMaptWorkbench.compare.fusionEmpty')}
              />
            ) : (
              <p className="sf-empty">{t('csMaptWorkbench.compare.fusionEmpty')}</p>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
};
