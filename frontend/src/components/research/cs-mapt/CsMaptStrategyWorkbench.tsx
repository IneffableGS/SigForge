import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  FileDiff,
  GitCompare,
  Lock,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  ShieldAlert,
  Sliders,
  Terminal,
  X,
} from 'lucide-react';

import {
  WorkbenchApiError,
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
import { Panel } from '../../ui/Panel';
import { Tag } from '../../ui/Tag';
import { CsFactorLabPanel } from './CsFactorLabPanel';
import { CsMaptCompareView } from './CsMaptCompareView';
import { CsMaptResultsView } from './CsMaptResultsView';
import { EvtFusionCanvasPanel } from './EvtFusionCanvasPanel';
import { IntraSignalCanvasPanel } from './IntraSignalCanvasPanel';
import {
  ARCHIVED_EVT_20261221_01,
  ARCHIVED_L1_20261221_01,
  CS_FACTOR_DUAL_META,
  computeTrialBudget,
  formatDisclosureLabel,
  formatModeLabel,
  formatRunStatusTag,
  groupLabel,
  groupOrder,
  isAuthorizedForMode,
  sortRecentRuns,
} from './csMaptDomainMeta';

type PrimaryView = 'config' | 'results' | 'compare' | 'theory';
type ActiveDrawer = null | 'approval' | 'queue' | 'drafts' | 'formulaDiff';

function parseNumberList(raw: string): number[] {
  return raw
    .split(',')
    .map(s => Number(s.trim()))
    .filter(n => Number.isFinite(n));
}

function valuesEqual(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

export const CsMaptStrategyWorkbench: React.FC<{
  strategyId: CsMaptStrategyId;
  onBack: () => void;
  initialSchema?: StrategySchemaResponse | null;
}> = ({ strategyId, onBack, initialSchema = null }) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';

  const [view, setView] = useState<PrimaryView>('config');
  const [drawer, setDrawer] = useState<ActiveDrawer>(null);
  const [schema, setSchema] = useState<StrategySchemaResponse | null>(initialSchema);
  const [schemaError, setSchemaError] = useState<{ status: number; code: string; message: string } | null>(null);
  const [loadingSchema, setLoadingSchema] = useState<boolean>(false);

  const [mode, setMode] = useState<string>('L2');
  const [params, setParams] = useState<Record<string, unknown>>({});
  const [savedSnapshotJson, setSavedSnapshotJson] = useState<string>('');
  const [validation, setValidation] = useState<ValidateResponse | null>(null);

  const [drafts, setDrafts] = useState<DraftRecord[]>([]);
  const [selectedDraftId, setSelectedDraftId] = useState<string>('');
  const [draftName, setDraftName] = useState<string>('');
  const [draftNote, setDraftNote] = useState<string>('');
  const [diffBase, setDiffBase] = useState<string>('default');
  const [diffTarget, setDiffTarget] = useState<string>('v1');
  const [diffRows, setDiffRows] = useState<ParamDiffRow[]>([]);

  const [showAdvanced, setShowAdvanced] = useState<boolean>(false);
  const [modifiedOnly, setModifiedOnly] = useState<boolean>(false);
  const [paramQuery, setParamQuery] = useState<string>('');
  const [activeGroup, setActiveGroup] = useState<string>(strategyId === 'CS-MAPT-CS' ? 'factors' : '__ALL__');
  const [highlightParam, setHighlightParam] = useState<string | null>(null);
  const groupRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const [gridEnabled, setGridEnabled] = useState<boolean>(false);
  const [axis1Param, setAxis1Param] = useState<string>('');
  const [axis1Vals, setAxis1Vals] = useState<string>('');
  const [axis2Param, setAxis2Param] = useState<string>('');
  const [axis2Vals, setAxis2Vals] = useState<string>('');

  const [runName, setRunName] = useState<string>('');
  const [submittedBy, setSubmittedBy] = useState<string>('IneffableGS');
  const [proposedRecord, setProposedRecord] = useState<WorkbenchRunDetail | null>(null);
  const [confirmId, setConfirmId] = useState<string>('');
  const [approvedBy, setApprovedBy] = useState<string>('IneffableGS');
  const [confirmShaPrefix, setConfirmShaPrefix] = useState<string>('');
  const [disclosureAck, setDisclosureAck] = useState<boolean>(false);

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
      setRunsList(sortRecentRuns(r.items));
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

  const loadSchema = useCallback(
    async (signal?: AbortSignal) => {
      setLoadingSchema(true);
      setSchemaError(null);
      try {
        const s = await fetchStrategySchema(strategyId, signal);
        if (signal?.aborted) return;
        setSchema(s);
        setMode(s.default_mode);
        const defs: Record<string, unknown> = {};
        for (const p of s.parameters) {
          defs[p.id] = p.default;
        }
        setParams(defs);
        setSavedSnapshotJson(JSON.stringify({ mode: s.default_mode, params: defs }));
        const eligible = s.parameters.filter(p => p.sensitivity_eligible);
        setAxis1Param(eligible[0]?.id ?? '');
        setAxis1Vals('');
        setAxis2Param('');
        setAxis2Vals('');
        setActiveGroup(strategyId === 'CS-MAPT-CS' ? 'factors' : '__ALL__');
      } catch (err) {
        if (signal?.aborted) return;
        if (err instanceof WorkbenchApiError) {
          setSchemaError({ status: err.status, code: err.code, message: err.message });
        } else {
          setSchemaError({
            status: 0,
            code: 'NETWORK_UNAVAILABLE',
            message: err instanceof Error ? err.message : String(err),
          });
        }
      } finally {
        if (!signal?.aborted) setLoadingSchema(false);
      }
    },
    [strategyId],
  );

  useEffect(() => {
    const ctrl = new AbortController();
    setView('config');
    setDrawer(null);
    setSelectedRun(null);
    setProposedRecord(null);
    setCompareBasket([]);
    setCompareResult(null);
    setBanner(null);
    setParamQuery('');
    setModifiedOnly(false);
    setGridEnabled(false);
    setAxis1Param('');
    setAxis1Vals('');
    setAxis2Param('');
    setAxis2Vals('');
    void loadSchema(ctrl.signal);
    void loadDrafts();
    void loadRuns();
    return () => ctrl.abort();
  }, [strategyId, loadSchema, loadDrafts, loadRuns]);

  const sensitivityPayload = useMemo(() => {
    if (!gridEnabled || !axis1Param) return null;
    const v1 = parseNumberList(axis1Vals);
    if (v1.length === 0) return null;
    const axes: { param_id: string; values: number[] }[] = [{ param_id: axis1Param, values: v1 }];
    if (axis2Param && axis2Param !== axis1Param) {
      const v2 = parseNumberList(axis2Vals);
      if (v2.length > 0) axes.push({ param_id: axis2Param, values: v2 });
    }
    return { axes };
  }, [gridEnabled, axis1Param, axis1Vals, axis2Param, axis2Vals]);

  const gridPointsCount = useMemo(() => {
    if (!sensitivityPayload) return 0;
    return sensitivityPayload.axes.reduce((acc, a) => acc * a.values.length, 1);
  }, [sensitivityPayload]);

  useEffect(() => {
    if (!schema) return;
    const timer = window.setTimeout(() => {
      void validateStrategyConfig({
        strategy_id: strategyId,
        mode,
        params,
        sensitivity_grid: sensitivityPayload,
      })
        .then(res => setValidation(res))
        .catch(() => {
          // keep last validation
        });
    }, 180);
    return () => window.clearTimeout(timer);
  }, [schema, strategyId, mode, params, sensitivityPayload]);

  useEffect(() => {
    const active = runsList.some(r => r.state === 'RUNNING' || r.state === 'QUEUED');
    if (!active && drawer !== 'queue') return;
    const id = window.setInterval(() => {
      void loadRuns();
      if (selectedRun && (selectedRun.state === 'RUNNING' || selectedRun.state === 'QUEUED')) {
        void fetchWorkbenchRunDetail(selectedRun.kind, selectedRun.record_id)
          .then(setSelectedRun)
          .catch(() => {});
        void fetchWorkbenchRunLog(selectedRun.kind, selectedRun.record_id)
          .then(setRunLog)
          .catch(() => {});
      }
    }, 2500);
    return () => window.clearInterval(id);
  }, [runsList, drawer, selectedRun, loadRuns]);

  const paramMap = useMemo(() => {
    const m = new Map<string, WorkbenchParamDef>();
    for (const p of schema?.parameters ?? []) m.set(p.id, p);
    return m;
  }, [schema]);

  const defaultMap = useMemo(() => {
    const m: Record<string, unknown> = {};
    for (const p of schema?.parameters ?? []) m[p.id] = p.default;
    return m;
  }, [schema]);

  const modifiedParamIds = useMemo(() => {
    const s = new Set<string>();
    for (const p of schema?.parameters ?? []) {
      if (!valuesEqual(params[p.id], p.default)) {
        s.add(p.id);
      }
    }
    return s;
  }, [schema, params]);

  const hasUnsavedChanges = useMemo(() => {
    if (!savedSnapshotJson) return false;
    return JSON.stringify({ mode, params }) !== savedSnapshotJson;
  }, [mode, params, savedSnapshotJson]);

  const updateParam = useCallback((id: string, val: unknown) => {
    setParams(prev => ({ ...prev, [id]: val }));
  }, []);

  const restoreDefaults = () => {
    if (!schema) return;
    const defs: Record<string, unknown> = {};
    for (const p of schema.parameters) defs[p.id] = p.default;
    setParams(defs);
    setMode(schema.default_mode);
    setBanner({ tone: 'up', text: t('csMaptWorkbench.workbench.msgRestored') });
  };

  const applyPreset = (presetId: string) => {
    const preset = schema?.presets.find(p => p.preset_id === presetId);
    if (!preset) return;
    setMode(preset.mode);
    setParams(prev => ({ ...prev, ...preset.values }));
    setBanner({
      tone: 'up',
      text: t('csMaptWorkbench.workbench.msgPresetLoaded', {
        name: isEn ? preset.name_en : preset.name_zh,
      }),
    });
  };

  const handleSaveDraft = async () => {
    const targetName = draftName.trim() || `${strategyId}-draft`;
    setBusy(true);
    try {
      const resp = await saveStrategyDraft({
        strategy_id: strategyId,
        name: targetName,
        mode,
        params,
        note: draftNote.trim(),
        draft_id: selectedDraftId || null,
        sensitivity_grid: sensitivityPayload,
      });
      setSelectedDraftId(resp.draft_id);
      setDraftName(resp.draft.name);
      setSavedSnapshotJson(JSON.stringify({ mode, params }));
      setBanner({
        tone: 'up',
        text: t('csMaptWorkbench.params.savedOk', { ver: resp.version_no }),
      });
      await loadDrafts();
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const loadDraftIntoForm = (draftId: string) => {
    setSelectedDraftId(draftId);
    const d = drafts.find(x => x.draft_id === draftId);
    if (!d || d.versions.length === 0) return;
    const latest = d.versions[d.versions.length - 1];
    setMode(latest.mode);
    setParams(latest.params);
    setDraftName(d.name);
    setSavedSnapshotJson(JSON.stringify({ mode: latest.mode, params: latest.params }));
    setDiffTarget(`v${latest.version_no}`);
    setBanner({
      tone: 'up',
      text: t('csMaptWorkbench.workbench.msgDraftLoaded', { name: d.name, ver: latest.version_no }),
    });
  };

  const handleLoadDiff = async () => {
    if (!selectedDraftId) return;
    try {
      const resp = await fetchDraftDiff(selectedDraftId, strategyId, diffBase, diffTarget);
      setDiffRows(resp.diffs);
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    }
  };

  const jumpToParam = (paramId: string) => {
    setView('config');
    setShowAdvanced(true);
    setModifiedOnly(false);
    setParamQuery('');
    setActiveGroup('__ALL__');
    setHighlightParam(paramId);
    window.setTimeout(() => {
      const el = document.getElementById(`param-row-${paramId}`);
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 80);
  };

  const jumpToGroup = (groupKey: string) => {
    setView('config');
    setShowAdvanced(true);
    setActiveGroup(groupKey);
    window.setTimeout(() => {
      const el = groupRefs.current[groupKey];
      el?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
  };

  const handlePropose = async () => {
    if (!runName.trim()) {
      setBanner({ tone: 'warn', text: t('csMaptWorkbench.workbench.msgRunNameRequired') });
      return;
    }
    setBusy(true);
    try {
      const resp = await proposeWorkbenchRun({
        strategy_id: strategyId,
        name: runName.trim(),
        mode,
        params,
        sensitivity_grid: sensitivityPayload,
        submitted_by: submittedBy.trim() || 'IneffableGS',
      });
      if (resp.record) {
        setProposedRecord(resp.record);
        setConfirmId('');
        setConfirmShaPrefix('');
        setDisclosureAck(false);
        setBanner({
          tone: 'up',
          text: t('csMaptWorkbench.governance.proposedOk', {
            id: resp.record.record_id,
            sha: resp.record.spec_sha256_short,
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
    setBusy(true);
    try {
      const resp = await approveWorkbenchRun(proposedRecord.kind, proposedRecord.record_id, {
        confirm: confirmId.trim(),
        approved_by: approvedBy.trim(),
        confirm_spec_sha256: confirmShaPrefix.trim(),
        risk_disclosure_ack: disclosureAck,
      });
      setBanner({ tone: 'up', text: t('csMaptWorkbench.governance.approvedOk', { id: resp.record_id }) });
      await loadRuns();
      const detail = await fetchWorkbenchRunDetail(proposedRecord.kind, proposedRecord.record_id);
      setSelectedRun(detail);
      setDrawer('queue');
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const inspectRun = async (item: WorkbenchRunItem, openResultsView = false) => {
    setBusy(true);
    try {
      const [detail, log, trades] = await Promise.all([
        fetchWorkbenchRunDetail(item.kind, item.record_id),
        fetchWorkbenchRunLog(item.kind, item.record_id).catch(() => null),
        fetchWorkbenchRunTrades(item.kind, item.record_id, 1, 50).catch(() => null),
      ]);
      setSelectedRun(detail);
      setRunLog(log);
      setTradesPage(trades);
      setTradeSymbolFilter('');
      if (openResultsView) {
        setDrawer(null);
        setView('results');
      }
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const reloadTrades = async (sym?: string) => {
    if (!selectedRun) return;
    try {
      const tr = await fetchWorkbenchRunTrades(selectedRun.kind, selectedRun.record_id, 1, 50, sym || undefined);
      setTradesPage(tr);
    } catch {
      // ignore
    }
  };

  const cloneRunAsDraft = (run: WorkbenchRunDetail) => {
    if (!run.spec?.params) return;
    setMode(run.spec.mode);
    setParams(run.spec.params);
    setSelectedDraftId('');
    setDraftName(`${run.name || run.record_id}-clone`);
    setView('config');
    setDrawer(null);
    setBanner({
      tone: 'up',
      text: t('csMaptWorkbench.workbench.msgClonedRun', { id: run.record_id }),
    });
  };

  const cloneGridPointAsDraft = (pointOverrides: Record<string, unknown>) => {
    const base = selectedRun?.spec?.params ?? params;
    setParams({ ...base, ...pointOverrides });
    setSelectedDraftId('');
    const suffix = Object.entries(pointOverrides)
      .map(([k, v]) => `${k.split('.').pop()}=${String(v)}`)
      .join('_');
    setDraftName(`${strategyId}-${suffix}`);
    setView('config');
    setBanner({
      tone: 'up',
      text: t('csMaptWorkbench.workbench.msgClonedPoint', { suffix }),
    });
  };

  const toggleCompareBasket = (item: WorkbenchRunItem) => {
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
      const resp = await compareWorkbenchRuns(compareBasket);
      setCompareResult(resp);
    } catch (err) {
      setBanner({ tone: 'down', text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  };

  const isParamInactiveInCurrentSetup = useCallback(
    (p: WorkbenchParamDef): boolean => {
      if (strategyId === 'CS-MAPT-EVT') {
        const isL2 = mode === 'L2';
        if (isL2 && p.group === 'tail_risk' && p.id !== 'evt.tail.enable_evt_sizing' && !params['evt.tail.enable_evt_sizing']) return true;
        if (isL2 && p.group === 'scenarios' && !params['evt.tail.enable_evt_sizing']) return true;
        if (p.group === 'probability' && p.id !== 'evt.prob.enable_probability_gate' && !params['evt.prob.enable_probability_gate']) return true;
        if (p.group === 'bocpd' && !params['evt.fusion.enable_regime_switch']) return true;
      }
      if (strategyId === 'CS-MAPT-INTRA') {
        const variant = String(params['intra.model'] ?? 'STRUCTURE');
        if (variant !== 'STRUCTURE' && (p.group === 'volume_profile' || p.group === 'structure')) return true;
        if (variant === 'STRUCTURE' && p.group === 'holding') return true;
        if (variant === 'CSMOM' && p.id === 'intra.trend_4h_bars') return true;
      }
      return false;
    },
    [strategyId, mode, params],
  );

  const allGroups = useMemo(() => {
    const map = new Map<string, WorkbenchParamDef[]>();
    for (const p of schema?.parameters ?? []) {
      if (strategyId === 'CS-MAPT-CS' && (p.id === 'cs.factors.enabled' || p.id === 'cs.factors.weights')) {
        continue;
      }
      const list = map.get(p.group) ?? [];
      list.push(p);
      map.set(p.group, list);
    }
    return Array.from(map.entries()).sort((a, b) => groupOrder(a[0]) - groupOrder(b[0]));
  }, [schema, strategyId]);

  const filteredGroups = useMemo(() => {
    const q = paramQuery.trim().toLowerCase();
    return allGroups
      .filter(([gk]) => activeGroup === '__ALL__' || gk === activeGroup || q.length > 0)
      .map(([gk, list]) => {
        const kept = list.filter(p => {
          if (!q && !modifiedOnly && !showAdvanced && p.tier === 'advanced') return false;
          if (modifiedOnly && !modifiedParamIds.has(p.id)) return false;
          if (!q) return true;
          return (
            p.id.toLowerCase().includes(q) ||
            p.label_zh.toLowerCase().includes(q) ||
            p.label_en.toLowerCase().includes(q) ||
            p.math_symbol.toLowerCase().includes(q) ||
            p.description_zh.toLowerCase().includes(q)
          );
        });
        return [gk, kept] as [string, WorkbenchParamDef[]];
      })
      .filter(([, list]) => list.length > 0);
  }, [allGroups, activeGroup, paramQuery, modifiedOnly, showAdvanced, modifiedParamIds]);

  const errorParamIds = useMemo(() => {
    const s = new Set<string>();
    for (const e of validation?.errors ?? []) {
      if (e.param_id) s.add(e.param_id);
      if (e.field) s.add(e.field);
    }
    return s;
  }, [validation]);

  const auth = validation?.authorization ?? schema?.authorization;
  const budget = computeTrialBudget(auth);
  const authCheck = isAuthorizedForMode(auth, mode);
  const isValid = validation ? validation.valid : true;
  const blockersCount = validation?.blockers.length ?? 0;
  const errorsCount = validation?.errors.length ?? 0;
  const canLaunchRun = Boolean(
    validation?.valid && validation?.executable && blockersCount === 0 && authCheck.allowed && !budget.budgetFrozen,
  );
  const hasRunningTask = runsList.some(r => r.state === 'RUNNING' || r.state === 'QUEUED');
  const fmtInt = (v: number | null) => (v === null ? '--' : String(v));

  const eligibleParams = useMemo(
    () => (schema?.parameters ?? []).filter(p => p.sensitivity_eligible),
    [schema],
  );

  const renderParamInput = (p: WorkbenchParamDef) => {
    const val = params[p.id];
    const disabled = p.state === 'DATA_BLOCKED' || p.state === 'GOVERNANCE_LOCKED' || p.state === 'DERIVED_READONLY';
    if (p.type === 'boolean') {
      return (
        <label className="inline-flex items-center gap-2 text-[12px] cursor-pointer">
          <input
            type="checkbox"
            checked={Boolean(val)}
            disabled={disabled}
            onChange={e => updateParam(p.id, e.target.checked)}
          />
          <span className="font-code text-ink">
            {Boolean(val) ? t('csMaptWorkbench.workbench.boolOn') : t('csMaptWorkbench.workbench.boolOff')}
          </span>
        </label>
      );
    }
    if (p.type === 'enum' && p.options) {
      return (
        <select
          aria-label={isEn ? p.label_en : p.label_zh}
          className="sf-input w-full text-[12px] py-1"
          disabled={disabled}
          value={String(val ?? p.default)}
          onChange={e => updateParam(p.id, e.target.value)}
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
    if (p.type === 'multi_enum' && p.options) {
      const selected = Array.isArray(val) ? (val as (string | number)[]) : [];
      return (
        <div className="flex flex-wrap gap-1.5">
          {p.options.map(opt => {
            const checked = selected.includes(opt.value);
            return (
              <label
                key={String(opt.value)}
                className={`inline-flex items-center gap-1 border px-2 py-0.5 text-[11.5px] ${
                  opt.blocked
                    ? 'border-down/50 bg-down-soft/40 text-ink-3'
                    : checked
                      ? 'border-sim bg-sim-soft text-sim'
                      : 'border-line bg-surface text-ink-2'
                }`}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={disabled || opt.blocked}
                  onChange={e => {
                    const next = e.target.checked
                      ? [...selected, opt.value]
                      : selected.filter(x => x !== opt.value);
                    updateParam(p.id, next);
                  }}
                />
                <span>{isEn ? opt.label_en : opt.label_zh}</span>
              </label>
            );
          })}
        </div>
      );
    }
    if (p.type === 'number' || p.type === 'integer') {
      return (
        <div className="flex items-center gap-1.5">
          <input
            type="number"
            aria-label={isEn ? p.label_en : p.label_zh}
            className="sf-input w-full font-code text-[12px] py-1 text-right"
            disabled={disabled}
            min={p.min ?? undefined}
            max={p.max ?? undefined}
            step={p.step ?? (p.type === 'integer' ? 1 : 0.01)}
            value={typeof val === 'number' ? val : Number(p.default ?? 0)}
            onChange={e => updateParam(p.id, Number(e.target.value))}
          />
          {p.unit && <span className="font-code text-[11px] text-ink-3 shrink-0">{p.unit}</span>}
        </div>
      );
    }
    return (
      <input
        type="text"
        aria-label={isEn ? p.label_en : p.label_zh}
        className="sf-input w-full font-code text-[12px] py-1"
        disabled={disabled}
        value={String(val ?? '')}
        onChange={e => updateParam(p.id, e.target.value)}
      />
    );
  };

  return (
    <div className="space-y-3">
      <div className="border-b border-line pb-2 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="sf-btn sf-btn-ghost sf-btn-sm" onClick={onBack}>
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('csMaptWorkbench.nav.backToHub')}</span>
            </button>
            <span className="text-line-strong">/</span>
            <h1 className="font-display text-[19px] font-semibold tracking-tight text-ink">
              {schema ? (isEn ? schema.name_en : schema.name_zh) : strategyId}
            </h1>
            <span className="font-code text-[11.5px] text-ink-3">{strategyId}</span>
            {schema?.algorithm_version && <Tag tone="sim">{schema.algorithm_version}</Tag>}
            <Tag tone="sim">{t('csMaptWorkbench.hub.researchOnlyBadge')}</Tag>
            {budget.budgetFrozen && (
              <Tag tone="down" data-testid="wb-header-frozen-tag">
                {t('csMaptWorkbench.workbench.budgetFrozenBadge')}
              </Tag>
            )}
            {hasUnsavedChanges && <Tag tone="warn">{t('csMaptWorkbench.workbench.unsavedTag')}</Tag>}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              data-testid="open-drawer-drafts"
              className="sf-btn sf-btn-secondary sf-btn-sm"
              onClick={() => setDrawer('drafts')}
            >
              <FileDiff className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('csMaptWorkbench.workbench.btnDrafts', { count: drafts.length })}</span>
            </button>
            <button
              type="button"
              data-testid="open-drawer-queue"
              className="sf-btn sf-btn-secondary sf-btn-sm"
              onClick={() => setDrawer('queue')}
            >
              <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('csMaptWorkbench.workbench.btnQueue', { count: runsList.length })}</span>
            </button>
            <button
              type="button"
              data-testid="open-drawer-approval"
              className={`sf-btn sf-btn-sm ${canLaunchRun ? 'sf-btn-action' : 'sf-btn-secondary'}`}
              onClick={() => setDrawer('approval')}
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('csMaptWorkbench.workbench.btnApproval')}</span>
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1 border-b border-transparent" role="tablist">
            {(
              [
                ['config', t('csMaptWorkbench.nav.config'), Sliders],
                ['results', t('csMaptWorkbench.nav.results'), Activity],
                ['compare', t('csMaptWorkbench.nav.compare'), GitCompare],
                ['theory', t('csMaptWorkbench.nav.theory'), BookOpen],
              ] as [PrimaryView, string, React.FC<{ className?: string }>][]
            ).map(([id, label, Icon]) => {
              const active = view === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  data-testid={`wb-tab-${id}`}
                  onClick={() => setView(id)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1 text-[12.5px] border-b-2 transition-colors cursor-pointer ${
                    active
                      ? 'border-sim text-sim font-semibold bg-sim-soft/60'
                      : 'border-transparent text-ink-2 hover:text-ink hover:bg-surface-sunk'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {banner && (
        <div className="sf-notice" data-tone={banner.tone} role="status">
          {banner.tone === 'up' ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          ) : (
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          )}
          <div className="flex-1 flex items-center justify-between gap-2 text-[12.5px]">
            <span>{banner.text}</span>
            <button type="button" className="text-ink-3 hover:text-ink" onClick={() => setBanner(null)}>
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      {schemaError && (
        <div className="sf-notice" data-tone="down" role="alert" data-testid="wb-schema-error">
          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="flex-1 space-y-1.5 text-[12.5px]">
            <div className="font-medium text-ink">
              {schemaError.status === 404
                ? t('csMaptWorkbench.workbench.err404', { sid: strategyId })
                : schemaError.status === 503
                  ? t('csMaptWorkbench.workbench.err503', { sid: strategyId })
                  : t('csMaptWorkbench.workbench.errNet', { sid: strategyId, code: schemaError.code })}
            </div>
            <p className="text-ink-2">{t('csMaptWorkbench.workbench.errHint')}</p>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                className="sf-btn sf-btn-secondary sf-btn-sm"
                onClick={() => void loadSchema()}
                disabled={loadingSchema}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loadingSchema ? 'animate-spin' : ''}`} aria-hidden="true" />
                <span>{t('csMaptWorkbench.workbench.retrySchema')}</span>
              </button>
              <span className="font-code text-[11px] text-ink-3">
                HTTP {schemaError.status || 'NETWORK'} · {schemaError.message}
              </span>
            </div>
          </div>
        </div>
      )}

      {view === 'config' ? (
        <div className="sf-wb-3col" data-testid="wb-three-column-layout">
          <aside className="sf-wb-left space-y-3 border border-line bg-surface p-2.5" aria-label="Parameter navigation">
            <div className="space-y-2">
              <div className="relative">
                <Search className="h-3.5 w-3.5 text-ink-3 absolute left-2 top-2" aria-hidden="true" />
                <input
                  type="text"
                  aria-label="Search parameters"
                  className="sf-input w-full pl-7 py-1 text-[12px]"
                  placeholder={t('csMaptWorkbench.workbench.searchPlaceholder')}
                  value={paramQuery}
                  onChange={e => setParamQuery(e.target.value)}
                />
              </div>

              <div className="sf-wb-seg w-full">
                <button
                  type="button"
                  className="flex-1"
                  data-active={!showAdvanced}
                  onClick={() => setShowAdvanced(false)}
                >
                  {t('csMaptWorkbench.workbench.tierBasic')}
                </button>
                <button
                  type="button"
                  className="flex-1"
                  data-active={showAdvanced}
                  onClick={() => setShowAdvanced(true)}
                >
                  {t('csMaptWorkbench.workbench.tierAll')}
                </button>
              </div>

              <label className="flex items-center justify-between text-[11.5px] text-ink-2 cursor-pointer px-1">
                <span>{t('csMaptWorkbench.workbench.modifiedOnly', { count: modifiedParamIds.size })}</span>
                <input type="checkbox" checked={modifiedOnly} onChange={e => setModifiedOnly(e.target.checked)} />
              </label>
            </div>

            <nav className="border-t border-line-soft pt-2 space-y-0.5">
              <button
                type="button"
                className="sf-wb-nav-item"
                data-active={activeGroup === '__ALL__'}
                onClick={() => setActiveGroup('__ALL__')}
              >
                <span>{t('csMaptWorkbench.workbench.allGroups')}</span>
                <span className="font-code text-[10.5px] text-ink-3">{schema?.parameter_stats.total ?? '--'}</span>
              </button>
              {allGroups.map(([gk, list]) => {
                const modCount = list.filter(p => modifiedParamIds.has(p.id)).length;
                const errCount = list.filter(p => errorParamIds.has(p.id)).length;
                return (
                  <button
                    key={gk}
                    type="button"
                    className="sf-wb-nav-item"
                    title={groupLabel(gk, isEn)}
                    data-active={activeGroup === gk}
                    onClick={() => jumpToGroup(gk)}
                  >
                    <span className="truncate">{groupLabel(gk, isEn)}</span>
                    <span className="flex items-center gap-1 shrink-0 font-code text-[10.5px]">
                      {errCount > 0 && <span className="text-down font-semibold">!{errCount}</span>}
                      {modCount > 0 && <span className="text-sim">*{modCount}</span>}
                      <span className="text-ink-3">{list.length}</span>
                    </span>
                  </button>
                );
              })}
            </nav>

            {schema && schema.presets.length > 0 && (
              <div className="border-t border-line-soft pt-2.5 space-y-1.5">
                <div className="text-[11px] font-medium text-ink-3 px-1">
                  {t('csMaptWorkbench.workbench.presetsLabel')}
                </div>
                <select
                  aria-label="Load strategy preset"
                  className="sf-input w-full text-[11.5px] py-1"
                  defaultValue=""
                  onChange={e => {
                    if (e.target.value) applyPreset(e.target.value);
                  }}
                >
                  <option value="">{t('csMaptWorkbench.workbench.loadPresetPlaceholder')}</option>
                  {schema.presets.map(pr => (
                    <option key={pr.preset_id} value={pr.preset_id}>
                      {isEn ? pr.name_en : pr.name_zh}
                    </option>
                  ))}
                </select>
                {drafts.length > 0 && (
                  <select
                    aria-label="Load saved draft"
                    className="sf-input w-full text-[11.5px] py-1"
                    value={selectedDraftId}
                    onChange={e => loadDraftIntoForm(e.target.value)}
                  >
                    <option value="">
                      {t('csMaptWorkbench.workbench.loadDraftPlaceholder', { count: drafts.length })}
                    </option>
                    {drafts.map(d => (
                      <option key={d.draft_id} value={d.draft_id}>
                        {d.name} (v{d.latest_version})
                      </option>
                    ))}
                  </select>
                )}
                <button
                  type="button"
                  className="sf-btn sf-btn-ghost sf-btn-sm w-full justify-center"
                  onClick={restoreDefaults}
                >
                  <RotateCcw className="h-3 w-3" aria-hidden="true" />
                  <span>{t('csMaptWorkbench.workbench.restoreDefaults')}</span>
                </button>
              </div>
            )}
          </aside>

          <main className="min-w-0 space-y-3.5">
            {schema && strategyId === 'CS-MAPT-CS' && (activeGroup === 'factors' || activeGroup === '__ALL__' || paramQuery.length > 0) && (
              <CsFactorLabPanel
                params={params}
                paramMap={paramMap}
                derivedValues={validation?.derived_values ?? {}}
                onUpdateParam={updateParam}
                onJumpToHistoricalEvidence={() => setView('theory')}
                onOpenFormulaDiffDrawer={() => setDrawer('formulaDiff')}
              />
            )}
            {schema && strategyId === 'CS-MAPT-INTRA' && (
              <IntraSignalCanvasPanel
                params={params}
                onUpdateParam={updateParam}
                onJumpToGroup={jumpToGroup}
                onJumpToParam={jumpToParam}
              />
            )}
            {schema && strategyId === 'CS-MAPT-EVT' && (
              <EvtFusionCanvasPanel
                mode={mode}
                params={params}
                onUpdateParam={updateParam}
                onModeChange={setMode}
                onJumpToGroup={jumpToGroup}
              />
            )}

            {filteredGroups.length === 0 ? (
              <Panel title={t('csMaptWorkbench.workbench.paramMatrixTitle')}>
                <p className="sf-empty">
                  {schema
                    ? t('csMaptWorkbench.workbench.paramMatrixEmpty')
                    : loadingSchema
                      ? t('csMaptWorkbench.workbench.schemaLoading')
                      : t('csMaptWorkbench.workbench.schemaNotLoaded')}
                </p>
              </Panel>
            ) : (
              filteredGroups.map(([gk, list]) => (
                <div
                  key={gk}
                  ref={el => {
                    groupRefs.current[gk] = el;
                  }}
                >
                  <Panel
                    title={groupLabel(gk, isEn)}
                    meta={t('csMaptWorkbench.workbench.groupCountMeta', { count: list.length })}
                  >
                    <div>
                      {list.map(p => {
                        const isMod = modifiedParamIds.has(p.id);
                        const hasErr = errorParamIds.has(p.id);
                        const inactive = isParamInactiveInCurrentSetup(p);
                        return (
                          <div
                            key={p.id}
                            id={`param-row-${p.id}`}
                            className="sf-param-row"
                            data-modified={isMod ? 'true' : undefined}
                            data-highlight={highlightParam === p.id ? 'true' : undefined}
                            data-inactive={inactive ? 'true' : undefined}
                          >
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className={`text-[12.5px] font-medium ${hasErr ? 'text-down' : 'text-ink'}`}>
                                  {isEn ? p.label_en : p.label_zh}
                                </span>
                                {p.state === 'DATA_BLOCKED' && (
                                  <Tag tone="down">{t('csMaptWorkbench.workbench.tagBlocked')}</Tag>
                                )}
                                {p.state === 'GOVERNANCE_LOCKED' && (
                                  <Tag tone="warn">{t('csMaptWorkbench.workbench.tagLocked')}</Tag>
                                )}
                                {p.state === 'DERIVED_READONLY' && (
                                  <Tag tone="neutral">{t('csMaptWorkbench.workbench.tagDerived')}</Tag>
                                )}
                                {inactive && (
                                  <Tag tone="neutral">{t('csMaptWorkbench.workbench.tagInactive')}</Tag>
                                )}
                                {isMod && p.state === 'EDITABLE' && (
                                  <Tag tone="sim">{t('csMaptWorkbench.workbench.tagModified')}</Tag>
                                )}
                              </div>
                              <div className="mt-0.5 text-[11.5px] text-ink-2 leading-snug">
                                {p.blocker_reason_zh ?? p.description_zh}
                              </div>
                              <details className="mt-0.5 text-[10.5px] text-ink-3">
                                <summary className="cursor-pointer hover:text-ink">
                                  {t('csMaptWorkbench.workbench.techSymbolToggle')}
                                </summary>
                                <div className="mt-0.5 font-code">
                                  {p.id} · {p.math_symbol}
                                  {p.min != null && p.max != null ? ` · [${p.min}..${p.max}]` : ''} ·{' '}
                                  {t('csMaptWorkbench.workbench.consumerPrefix')} {p.consumer}
                                </div>
                              </details>
                            </div>

                            <div className="min-w-0">{renderParamInput(p)}</div>

                            <div className="text-right font-code text-[11px] text-ink-3">
                              {isMod && p.state === 'EDITABLE' ? (
                                <button
                                  type="button"
                                  className="text-sim hover:underline cursor-pointer"
                                  onClick={() => updateParam(p.id, defaultMap[p.id])}
                                  title={String(defaultMap[p.id])}
                                >
                                  {t('csMaptWorkbench.workbench.resetSingleDefault')}
                                </button>
                              ) : p.min != null && p.max != null ? (
                                <span>
                                  {p.min}–{p.max}
                                </span>
                              ) : (
                                <span>{p.unit || '--'}</span>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </Panel>
                </div>
              ))
            )}
          </main>

          <aside className="sf-wb-right space-y-3 border border-line bg-surface p-3.5" data-testid="wb-right-console">
            <div className="flex items-center justify-between border-b border-line-soft pb-2">
              <span className="text-[13px] font-semibold text-ink">
                {t('csMaptWorkbench.workbench.consoleTitle')}
              </span>
              <span className="font-code text-[11px] text-ink-3">
                {validation?.spec_sha256_short ?? '--'}
              </span>
            </div>

            {schema && (
              <div className="space-y-1">
                <div className="text-[11px] text-ink-3">{t('csMaptWorkbench.workbench.modeLabel')}</div>
                <div className="sf-wb-seg w-full flex">
                  {schema.supported_modes.map(m => (
                    <button
                      key={m}
                      type="button"
                      className="flex-1 text-[11px]"
                      data-active={mode === m}
                      onClick={() => setMode(m)}
                    >
                      {m === 'L1_RISK_CALIBRATION' ? t('csMaptWorkbench.workbench.modeCalibShort') : m}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Section 1: Configuration Summary */}
            <div className="border-t border-line-soft pt-2">
              <div className="text-[11px] font-medium text-ink-3 mb-1">
                {t('csMaptWorkbench.workbench.secSummary')}
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-3">{t('csMaptWorkbench.workbench.rowWindow')}</span>
                <span className="font-code text-ink">
                  {String(params['window.start_utc'] ?? '--')} → {String(params['window.end_utc'] ?? '--')}
                </span>
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-3">{t('csMaptWorkbench.workbench.rowPoolCap')}</span>
                <span className="font-code text-ink">
                  {String(params['universe.pool'] ?? '--')} · $
                  {Number(params['capital.initial_usdt'] ?? 0).toLocaleString()}
                </span>
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-3">{t('csMaptWorkbench.workbench.rowCost')}</span>
                <span className="font-code text-ink">
                  {String(params['cost.scenario'] ?? '--')} ({String(params['cost.taker_bps'] ?? '--')} /{' '}
                  {String(params['cost.slippage_bps'] ?? '--')} bps)
                </span>
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-3">{t('csMaptWorkbench.workbench.rowTrials')}</span>
                <span className="font-code">
                  <strong className="text-ink">{validation?.estimated_trials ?? 1}</strong> /{' '}
                  <strong
                    className={
                      budget.budgetFrozen
                        ? 'text-down'
                        : (budget.effectiveAvailableTrials ?? 0) > 0
                          ? 'text-up'
                          : 'text-warn'
                    }
                  >
                    {fmtInt(budget.effectiveAvailableTrials)}
                  </strong>
                </span>
              </div>
              <div className="text-[10.5px] font-code text-ink-3 text-right">
                {t('csMaptWorkbench.workbench.budgetFooter', {
                  planned: fmtInt(budget.plannedCap),
                  used: fmtInt(budget.cumulativeUsedTrials),
                  book: fmtInt(budget.bookRemainingTrials),
                  frozen: fmtInt(budget.frozenTrials),
                })}
              </div>
            </div>

            {/* Section 2: Execution Gates */}
            <div className="border-t border-line-soft pt-2 space-y-1" data-testid="console-five-statuses">
              <div className="text-[11px] font-medium text-ink-3">
                {t('csMaptWorkbench.workbench.secGates')}
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-2">{t('csMaptWorkbench.workbench.gate1')}</span>
                <Tag tone={isValid ? 'up' : 'down'}>
                  {isValid
                    ? t('csMaptWorkbench.workbench.gate1Pass')
                    : t('csMaptWorkbench.workbench.gate1Fail', { count: errorsCount })}
                </Tag>
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-2">{t('csMaptWorkbench.workbench.gate2')}</span>
                <Tag tone={blockersCount === 0 ? 'up' : 'down'}>
                  {blockersCount === 0
                    ? t('csMaptWorkbench.workbench.gate2Pass')
                    : t('csMaptWorkbench.workbench.gate2Fail', { count: blockersCount })}
                </Tag>
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-2">{t('csMaptWorkbench.workbench.gate3')}</span>
                <Tag tone={budget.budgetFrozen ? 'down' : authCheck.allowed ? 'up' : 'warn'}>
                  {budget.budgetFrozen
                    ? t('csMaptWorkbench.workbench.budgetFrozenBadge')
                    : authCheck.allowed
                      ? t('csMaptWorkbench.workbench.gate3Pass')
                      : t('csMaptWorkbench.workbench.gate3Fail')}
                </Tag>
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-2">{t('csMaptWorkbench.workbench.gate4')}</span>
                <Tag tone={hasRunningTask ? 'tide' : 'neutral'}>
                  {hasRunningTask
                    ? t('csMaptWorkbench.workbench.gate4Run')
                    : t('csMaptWorkbench.workbench.gate4Idle')}
                </Tag>
              </div>
              <div className="sf-wb-console-row">
                <span className="text-ink-2">{t('csMaptWorkbench.workbench.gate5')}</span>
                <Tag tone="sim">{t('csMaptWorkbench.workbench.gate5Val')}</Tag>
              </div>
            </div>

            {validation && validation.errors.length > 0 && (
              <div className="border border-down bg-down-soft/60 p-2 text-[11.5px] text-down space-y-1" data-testid="console-errors-box">
                <div className="font-semibold">{t('csMaptWorkbench.workbench.errorsBoxTitle')}</div>
                {validation.errors.map((e, i) => (
                  <div key={i}>• {e.message_zh}</div>
                ))}
              </div>
            )}

            {validation && validation.blockers.length > 0 && (
              <div className="border border-down bg-down-soft/60 p-2 text-[11.5px] text-down space-y-1">
                <div className="font-semibold">{t('csMaptWorkbench.workbench.blockersBoxTitle')}</div>
                {validation.blockers.map((b, i) => (
                  <div key={i}>• {b.message_zh}</div>
                ))}
              </div>
            )}

            {!authCheck.allowed && (
              <div className="border border-warn bg-warn-soft/70 p-2 text-[11.5px] text-ink-2 space-y-1 break-words [overflow-wrap:anywhere]" data-testid="console-auth-block-reason">
                <div className="font-semibold text-warn flex items-center gap-1">
                  <Lock className="h-3 w-3" aria-hidden="true" />
                  <span>{t('csMaptWorkbench.workbench.authBlockTitle')}</span>
                </div>
                <div>{isEn ? authCheck.reasonEn : authCheck.reasonZh}</div>
                <div className="text-[11px] text-ink-3">{t('csMaptWorkbench.workbench.authBlockSub')}</div>
              </div>
            )}

            {/* Section 3: Primary Actions */}
            <div className="border-t border-line-soft pt-2 space-y-2">
              <div className="text-[11px] font-medium text-ink-3">
                {t('csMaptWorkbench.workbench.secActions')}
              </div>
              <button
                type="button"
                data-testid="console-save-draft-btn"
                className="sf-btn sf-btn-secondary w-full justify-center"
                disabled={busy || !schema}
                onClick={handleSaveDraft}
              >
                <Save className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {hasUnsavedChanges
                    ? t('csMaptWorkbench.workbench.saveDraftModified')
                    : t('csMaptWorkbench.workbench.saveDraftClean')}
                </span>
              </button>

              <button
                type="button"
                data-testid="console-launch-btn"
                className="sf-btn sf-btn-action w-full justify-center"
                disabled={!canLaunchRun}
                title={canLaunchRun ? t('csMaptWorkbench.workbench.launchReady') : isEn ? authCheck.reasonEn : authCheck.reasonZh}
                onClick={() => setDrawer('approval')}
              >
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {!isValid
                    ? t('csMaptWorkbench.workbench.launchErrors')
                    : blockersCount > 0
                      ? t('csMaptWorkbench.workbench.launchBlocked')
                      : budget.budgetFrozen
                        ? t('csMaptWorkbench.workbench.launchFrozen')
                        : !authCheck.allowed
                          ? t('csMaptWorkbench.workbench.launchUnauth')
                          : t('csMaptWorkbench.workbench.launchReady')}
                </span>
              </button>
            </div>

            <details className="border-t border-line-soft pt-2 text-[11px] text-ink-3">
              <summary className="cursor-pointer hover:text-ink">
                {t('csMaptWorkbench.workbench.disclosuresToggle')}
              </summary>
              <div className="mt-1.5 space-y-1.5">
                {validation?.disclosures.map(d => (
                  <div key={d} className="text-ink-2">
                    • {formatDisclosureLabel(d, isEn)}
                  </div>
                ))}
                <div className="font-code break-all text-[10.5px]">
                  SHA256: {validation?.spec_sha256 ?? '--'}
                </div>
                {validation?.trial_preview && (
                  <div className="font-code text-[10.5px]">
                    {t('csMaptWorkbench.workbench.cumulativeTrials', {
                      now: validation.trial_preview.trials_now,
                      after: validation.trial_preview.trials_after,
                    })}
                  </div>
                )}
              </div>
            </details>
          </aside>
        </div>
      ) : view === 'results' ? (
        <CsMaptResultsView
          strategyId={strategyId}
          runsList={runsList}
          selectedRun={selectedRun}
          tradesPage={tradesPage}
          tradeSymbolFilter={tradeSymbolFilter}
          authorization={auth ?? null}
          onSelectRun={item => void inspectRun(item, false)}
          onTradeSymbolFilterChange={setTradeSymbolFilter}
          onReloadTrades={sym => void reloadTrades(sym)}
          onCloneRunAsDraft={cloneRunAsDraft}
          onOpenQueueDrawer={() => setDrawer('queue')}
        />
      ) : view === 'compare' ? (
        <CsMaptCompareView
          strategyId={strategyId}
          params={params}
          eligibleParams={eligibleParams}
          runsList={runsList}
          selectedRun={selectedRun}
          gridEnabled={gridEnabled}
          axis1Param={axis1Param}
          axis1Vals={axis1Vals}
          axis2Param={axis2Param}
          axis2Vals={axis2Vals}
          gridPointsCount={gridPointsCount}
          onGridEnabledChange={setGridEnabled}
          onAxis1ParamChange={setAxis1Param}
          onAxis1ValsChange={setAxis1Vals}
          onAxis2ParamChange={setAxis2Param}
          onAxis2ValsChange={setAxis2Vals}
          onOpenApprovalForGrid={() => setDrawer('approval')}
          compareBasket={compareBasket}
          compareResult={compareResult}
          busy={busy}
          onToggleCompareBasket={toggleCompareBasket}
          onRunCompare={() => void handleRunCompare()}
          onClonePointAsDraft={cloneGridPointAsDraft}
        />
      ) : (
        <div className="space-y-4" data-testid="wb-theory-view">
          {schema?.empirical_verdict && (
            <Panel
              title={t('csMaptWorkbench.workbench.theoryVerdictTitle')}
              meta={t('csMaptWorkbench.workbench.theoryVerdictMeta', {
                ref: schema.empirical_verdict.evidence_ref,
              })}
              badge={<Tag tone="warn">{schema.empirical_verdict.status}</Tag>}
              marks
            >
              <p className="text-[13px] text-ink leading-relaxed">{schema.empirical_verdict.summary_zh}</p>
              <div className="mt-2 font-code text-[11.5px] text-ink-3">
                {t('csMaptWorkbench.workbench.theoryVerdictFoot', {
                  id: schema.empirical_verdict.experiment_id,
                  trials: schema.empirical_verdict.trials_consumed,
                })}
              </div>
            </Panel>
          )}

          {strategyId === 'CS-MAPT-CS' && (
            <Panel
              title={t('csMaptWorkbench.workbench.theoryCsL1Title')}
              meta={t('csMaptWorkbench.workbench.theoryCsL1Meta')}
              badge={<Tag tone="warn">{t('csMaptWorkbench.workbench.theoryCsL1Badge')}</Tag>}
            >
              <div className="overflow-x-auto">
                <table className="sf-table text-[11.5px]">
                  <thead>
                    <tr>
                      <th>{t('csMaptWorkbench.resultsView.colOldFactor')}</th>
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
                    {ARCHIVED_L1_20261221_01.rows.map(r => (
                      <tr key={r.factorId}>
                        <td>
                          <span className="font-code font-semibold text-ink">{r.factorId}</span>{' '}
                          <span className="text-ink-2">{isEn ? r.archivedNameEn : r.archivedNameZh}</span>
                        </td>
                        <td className="font-code text-right">{r.ic24h.toFixed(4)}</td>
                        <td className="font-code text-right">{r.ic72h.toFixed(4)}</td>
                        <td className="font-code text-right">{r.ic168h.toFixed(4)}</td>
                        <td className="font-code text-right">
                          {r.rankIc168h.toFixed(4)} [{r.rankIcCi95[0].toFixed(3)}, {r.rankIcCi95[1].toFixed(3)}]
                        </td>
                        <td className="font-code text-right text-warn">{r.byFdrP168h.toFixed(3)}</td>
                        <td className="font-code text-right">{r.monotonicity.toFixed(1)}</td>
                        <td className={`font-code text-right ${(r.vif ?? 0) > 10 ? 'text-down font-semibold' : ''}`}>
                          {r.vif != null ? r.vif.toFixed(2) : '--'}
                        </td>
                        <td className="font-code text-right">
                          {r.corrWithF1 != null ? r.corrWithF1.toFixed(3) : '--'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="p-3 border-t border-line-soft bg-surface-sunk text-[12px] text-ink-2">
                <strong>{t('csMaptWorkbench.workbench.theoryDriftListPrefix')}</strong>
                {CS_FACTOR_DUAL_META.filter(f => f.driftStatus !== 'IDENTICAL_BLOCKED')
                  .map(
                    f =>
                      `${f.id} (${isEn ? f.currentNameEn : f.currentNameZh} vs ${isEn ? f.archivedNameEn : f.archivedNameZh})`,
                  )
                  .join('; ')}
              </div>
            </Panel>
          )}

          {strategyId === 'CS-MAPT-EVT' && (
            <Panel
              title={t('csMaptWorkbench.workbench.theoryEvtTitle')}
              meta={t('csMaptWorkbench.workbench.theoryEvtMeta')}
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
                        <td className="font-code font-semibold">{h.horizon}</td>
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
          )}

          {schema && (
            <Panel
              title={t('csMaptWorkbench.workbench.theoryFormulasTitle')}
              meta={t('csMaptWorkbench.workbench.theoryFormulasMeta')}
            >
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                {schema.formulas.map(fm => (
                  <div key={fm.id} className="border border-line p-3 space-y-1.5">
                    <div className="text-[12.5px] font-medium text-ink">{fm.title_zh}</div>
                    <div className="font-code text-[12px] bg-surface-sunk border border-line-soft px-2.5 py-1.5 text-ink">
                      {fm.latex}
                    </div>
                    <div className="text-[11.5px] text-ink-2">{fm.note_zh}</div>
                    <div className="flex flex-wrap gap-1 pt-1">
                      {fm.linked_params.map(pid => (
                        <button
                          key={pid}
                          type="button"
                          className="border border-sim/50 bg-sim-soft/60 px-1.5 py-0.5 font-code text-[10.5px] text-sim hover:bg-sim-soft cursor-pointer"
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
          )}

          {schema && (
            <Panel title={t('csMaptWorkbench.workbench.theoryDepsTitle')}>
              <div className="overflow-x-auto">
                <table className="sf-table text-[11.5px]">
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
                        <td>
                          <button
                            type="button"
                            className="text-left text-sim hover:underline cursor-pointer"
                            onClick={() => jumpToParam(p.id)}
                          >
                            {isEn ? p.label_en : p.label_zh}
                          </button>
                          <div className="font-code text-[10.5px] text-ink-3">{p.id}</div>
                        </td>
                        <td className="font-code text-ink-2">{p.data_source}</td>
                        <td className="font-code text-ink-2">{p.warmup_hint || '--'}</td>
                        <td>
                          <Tag
                            tone={
                              p.state === 'DATA_BLOCKED'
                                ? 'down'
                                : p.state === 'GOVERNANCE_LOCKED'
                                  ? 'warn'
                                  : 'neutral'
                            }
                          >
                            {p.state === 'DATA_BLOCKED'
                              ? t('csMaptWorkbench.workbench.tagBlocked')
                              : p.state === 'GOVERNANCE_LOCKED'
                                ? t('csMaptWorkbench.workbench.tagLocked')
                                : t('csMaptWorkbench.workbench.stateConsumed')}
                          </Tag>
                        </td>
                        <td className="font-code text-[10.5px] text-ink-3">{p.consumer}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          )}
        </div>
      )}

      {drawer && (
        <div
          className="sf-wb-drawer-backdrop"
          role="dialog"
          aria-modal="true"
          data-testid={`wb-drawer-${drawer}`}
          onClick={e => {
            if (e.target === e.currentTarget) setDrawer(null);
          }}
        >
          <div className="sf-wb-drawer-panel">
            <div className="flex items-center justify-between border-b border-line px-4 py-3 bg-surface-sunk">
              <div className="font-semibold text-[14px] text-ink">
                {drawer === 'approval'
                  ? t('csMaptWorkbench.workbench.drawerApprovalTitle')
                  : drawer === 'queue'
                    ? t('csMaptWorkbench.workbench.drawerQueueTitle')
                    : drawer === 'formulaDiff'
                      ? t('csMaptWorkbench.workbench.drawerFormulaTitle')
                      : t('csMaptWorkbench.workbench.drawerDraftsTitle')}
              </div>
              <button
                type="button"
                className="sf-btn sf-btn-ghost sf-btn-sm"
                onClick={() => setDrawer(null)}
                aria-label="Close drawer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              {drawer === 'approval' && (
                <>
                  <div className="border border-line p-3 space-y-2 text-[12px]">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-ink">{t('csMaptWorkbench.workbench.authCheckTitle')}</span>
                      <Tag tone={authCheck.allowed ? 'up' : 'warn'}>
                        {authCheck.allowed
                          ? t('csMaptWorkbench.workbench.authGranted')
                          : t('csMaptWorkbench.workbench.authDenied')}
                      </Tag>
                    </div>
                    <div className="text-ink-2">{isEn ? authCheck.reasonEn : authCheck.reasonZh}</div>
                    <div className="grid grid-cols-3 gap-2 pt-1 font-code text-[11px]">
                      <div className="border border-line-soft p-1.5">
                        <div className="text-ink-3">{t('csMaptWorkbench.workbench.budgetContractStatus')}</div>
                        <div className="text-ink font-semibold truncate">{budget.contractStatus}</div>
                      </div>
                      <div className="border border-line-soft p-1.5">
                        <div className="text-ink-3">{t('csMaptWorkbench.workbench.budgetPlanned')}</div>
                        <div className="text-ink font-semibold">{fmtInt(budget.plannedCap)}</div>
                      </div>
                      <div className="border border-line-soft p-1.5">
                        <div className="text-ink-3">{t('csMaptWorkbench.workbench.budgetUsed')}</div>
                        <div className="text-ink font-semibold">{fmtInt(budget.cumulativeUsedTrials)}</div>
                      </div>
                      <div className="border border-line-soft p-1.5">
                        <div className="text-ink-3">{t('csMaptWorkbench.workbench.budgetBookRemain')}</div>
                        <div className="text-ink font-semibold">{fmtInt(budget.bookRemainingTrials)}</div>
                      </div>
                      <div className="border border-line-soft p-1.5">
                        <div className="text-ink-3">{t('csMaptWorkbench.workbench.budgetFrozenCol')}</div>
                        <div className={budget.budgetFrozen ? 'text-down font-semibold' : 'text-ink-3 font-semibold'}>
                          {fmtInt(budget.frozenTrials)}
                        </div>
                      </div>
                      <div className="border border-line-soft p-1.5">
                        <div className="text-ink-3">{t('csMaptWorkbench.workbench.budgetAvail')}</div>
                        <div
                          className={
                            budget.budgetFrozen
                              ? 'text-down font-semibold'
                              : (budget.effectiveAvailableTrials ?? 0) > 0
                                ? 'text-up font-semibold'
                                : 'text-warn font-semibold'
                          }
                        >
                          {fmtInt(budget.effectiveAvailableTrials)}
                        </div>
                      </div>
                    </div>
                    <details className="text-[11px] text-ink-3">
                      <summary className="cursor-pointer hover:text-ink">
                        {t('csMaptWorkbench.workbench.authPathsToggle')}
                      </summary>
                      <div className="mt-1 font-code space-y-0.5">
                        <div>
                          {t('csMaptWorkbench.workbench.authPathLabel')}{' '}
                          {auth?.grant_path ?? 'docs/governance/cs_mapt_workbench_l2_owner.json'}
                        </div>
                        <div>
                          {t('csMaptWorkbench.workbench.templatePathLabel')}{' '}
                          {auth?.template_path ?? 'docs/governance/cs_mapt_workbench_l2_owner.template.json'}
                        </div>
                        <div>
                          {t('csMaptWorkbench.workbench.attestLabel')}{' '}
                          {auth?.attestation_scheme ?? 'HMAC-SHA256 (SIGFORGE_WORKBENCH_OWNER_KEY)'}
                        </div>
                      </div>
                    </details>
                  </div>

                  <div className="border border-line bg-surface-sunk p-3 space-y-1 text-[12px]">
                    <div className="font-medium text-ink">{t('csMaptWorkbench.workbench.immutableSpecTitle')}</div>
                    <div className="font-code text-[11px] text-ink-2">
                      {t('csMaptWorkbench.workbench.immutableSpecMeta', {
                        sid: strategyId,
                        mode: formatModeLabel(mode, isEn),
                        trials: validation?.estimated_trials ?? 1,
                      })}
                    </div>
                    <div className="font-code text-[10.5px] break-all text-ink-3">
                      {t('csMaptWorkbench.workbench.fullShaPrefix')} {validation?.spec_sha256 ?? '--'}
                    </div>
                  </div>

                  <div className="border border-line p-3 space-y-2.5">
                    <div className="text-[12.5px] font-semibold text-ink">
                      {t('csMaptWorkbench.governance.proposeTitle')}
                    </div>
                    <input
                      type="text"
                      className="sf-input w-full text-[12.5px]"
                      placeholder={t('csMaptWorkbench.governance.runNamePlaceholder')}
                      value={runName}
                      onChange={e => setRunName(e.target.value)}
                    />
                    <div className="flex items-center gap-2 text-[12px]">
                      <span className="text-ink-2 shrink-0">{t('csMaptWorkbench.governance.submitterLabel')}</span>
                      <input
                        type="text"
                        className="sf-input flex-1 text-[12px]"
                        value={submittedBy}
                        onChange={e => setSubmittedBy(e.target.value)}
                      />
                    </div>
                    {budget.budgetFrozen && (
                      <div className="border border-down bg-down-soft/60 p-2 text-[11.5px] text-down" data-testid="drawer-frozen-notice">
                        {t('csMaptWorkbench.workbench.proposeFrozenHint')}
                      </div>
                    )}
                    <button
                      type="button"
                      data-testid="drawer-propose-btn"
                      className="sf-btn sf-btn-secondary w-full justify-center"
                      disabled={busy || !isValid || blockersCount > 0 || budget.budgetFrozen || !authCheck.allowed}
                      onClick={handlePropose}
                    >
                      {budget.budgetFrozen
                        ? t('csMaptWorkbench.workbench.launchFrozen')
                        : t('csMaptWorkbench.governance.proposeBtn')}
                    </button>
                  </div>

                  <div className="border border-line p-3 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[12.5px] font-semibold text-ink">
                        {t('csMaptWorkbench.governance.approveTitle')}
                      </span>
                      {proposedRecord && <Tag tone="sim">{proposedRecord.record_id}</Tag>}
                    </div>

                    {!proposedRecord ? (
                      <p className="text-[12px] text-ink-3">{t('csMaptWorkbench.workbench.needStepA')}</p>
                    ) : (
                      <>
                        <div className="font-code text-[11px] bg-surface-sunk border border-line-soft p-2 space-y-0.5">
                          <div>
                            record_id: <strong>{proposedRecord.record_id}</strong>
                          </div>
                          <div className="break-all">spec_sha256: {proposedRecord.spec_sha256}</div>
                        </div>
                        <div className="space-y-1">
                          <label className="text-[11.5px] text-ink-2 block">
                            {t('csMaptWorkbench.governance.confirmIdLabel')}
                          </label>
                          <input
                            type="text"
                            className="sf-input w-full font-code text-[12px]"
                            placeholder={proposedRecord.record_id}
                            value={confirmId}
                            onChange={e => setConfirmId(e.target.value)}
                          />
                        </div>
                        <div className="space-y-1">
                          <label className="text-[11.5px] text-ink-2 block">
                            {t('csMaptWorkbench.governance.ownerLabel')}
                          </label>
                          <input
                            type="text"
                            className="sf-input w-full text-[12px]"
                            value={approvedBy}
                            onChange={e => setApprovedBy(e.target.value)}
                          />
                        </div>
                        <div className="space-y-1">
                          <label className="text-[11.5px] text-ink-2 block">
                            {t('csMaptWorkbench.governance.confirmShaLabel')}
                          </label>
                          <input
                            type="text"
                            className="sf-input w-full font-code text-[12px]"
                            placeholder={proposedRecord.spec_sha256_short}
                            value={confirmShaPrefix}
                            onChange={e => setConfirmShaPrefix(e.target.value)}
                          />
                        </div>
                        <label className="flex items-start gap-2 text-[11.5px] text-ink-2 cursor-pointer">
                          <input
                            type="checkbox"
                            className="mt-0.5"
                            checked={disclosureAck}
                            onChange={e => setDisclosureAck(e.target.checked)}
                          />
                          <span>{t('csMaptWorkbench.governance.disclosureAck')}</span>
                        </label>
                        <button
                          type="button"
                          data-testid="drawer-approve-launch-btn"
                          className="sf-btn sf-btn-action w-full justify-center"
                          disabled={
                            busy ||
                            !authCheck.allowed ||
                            !disclosureAck ||
                            confirmId.trim() !== proposedRecord.record_id ||
                            confirmShaPrefix.trim().length < 8
                          }
                          onClick={handleApprove}
                        >
                          <Play className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>
                            {authCheck.allowed
                              ? t('csMaptWorkbench.governance.approveBtn')
                              : t('csMaptWorkbench.workbench.approveDisabledUnauth')}
                          </span>
                        </button>
                      </>
                    )}
                  </div>
                </>
              )}

              {drawer === 'queue' && (
                <>
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] text-ink-2">
                      {t('csMaptWorkbench.workbench.queueCountMeta', { count: runsList.length })}
                    </span>
                    <button type="button" className="sf-btn sf-btn-ghost sf-btn-sm" onClick={() => void loadRuns()}>
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{t('csMaptWorkbench.runs.refresh')}</span>
                    </button>
                  </div>

                  {runsList.length === 0 ? (
                    <p className="sf-empty">{t('csMaptWorkbench.runs.empty')}</p>
                  ) : (
                    <div className="space-y-2">
                      {runsList.map(r => {
                        const st = formatRunStatusTag(r.state, isEn);
                        const inBasket = compareBasket.some(b => b.record_id === r.record_id);
                        return (
                          <div
                            key={r.record_id}
                            className={`border p-2.5 space-y-1.5 text-[12px] ${
                              selectedRun?.record_id === r.record_id ? 'border-sim bg-sim-soft/30' : 'border-line'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-code font-semibold text-ink">{r.record_id}</span>
                              <Tag tone={st.tone}>{st.label}</Tag>
                            </div>
                            <div className="text-ink-2">{r.name}</div>
                            <div className="font-code text-[11px] text-ink-3">
                              {formatModeLabel(r.mode, isEn)} · {t('csMaptWorkbench.runs.colTrials')} {r.trials} · SHA{' '}
                              {r.spec_sha256_short}
                            </div>
                            <div className="flex flex-wrap gap-1.5 pt-1">
                              <button
                                type="button"
                                className="sf-btn sf-btn-secondary sf-btn-sm"
                                onClick={() => void inspectRun(r, true)}
                              >
                                {t('csMaptWorkbench.runs.viewResult')}
                              </button>
                              <button
                                type="button"
                                className="sf-btn sf-btn-ghost sf-btn-sm"
                                onClick={() => void inspectRun(r, false)}
                              >
                                {t('csMaptWorkbench.workbench.viewLogsBtn')}
                              </button>
                              <button
                                type="button"
                                className="sf-btn sf-btn-ghost sf-btn-sm"
                                onClick={() => toggleCompareBasket(r)}
                              >
                                {inBasket
                                  ? t('csMaptWorkbench.workbench.removeCompareBtn')
                                  : t('csMaptWorkbench.runs.addCompare')}
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  <div className="border border-line p-3 space-y-2">
                    <div className="flex items-center justify-between text-[12px]">
                      <span className="font-semibold text-ink">{t('csMaptWorkbench.runs.logTitle')}</span>
                      {runLog && (
                        <span className="font-code text-[11px] text-ink-3">
                          {runLog.record_id} · {t('csMaptWorkbench.runs.heartbeat')}{' '}
                          {runLog.heartbeat_age_s != null ? `${runLog.heartbeat_age_s}s` : '--'}
                        </span>
                      )}
                    </div>
                    {!runLog ? (
                      <p className="text-[12px] text-ink-3">{t('csMaptWorkbench.runs.logEmpty')}</p>
                    ) : (
                      <pre className="bg-surface-sunk border border-line-soft p-2.5 text-[11px] font-code text-ink overflow-x-auto max-h-64 whitespace-pre-wrap">
                        {runLog.lines.length > 0 ? runLog.lines.join('\n') : t('csMaptWorkbench.workbench.logEmptyLines')}
                      </pre>
                    )}
                  </div>
                </>
              )}

              {drawer === 'formulaDiff' && (
                <div className="space-y-3" data-testid="cs-factor-version-compare-table">
                  <div className="sf-notice" data-tone="warn">
                    <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                    <div className="text-[12px] leading-relaxed">
                      <div className="font-medium text-ink">{t('csMaptWorkbench.factorLab.isolationTitle')}</div>
                      <div className="text-ink-2 mt-0.5">{t('csMaptWorkbench.factorLab.isolationDesc')}</div>
                    </div>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[12px] font-medium text-ink">
                      {t('csMaptWorkbench.factorLab.drawerFormulaDiffTitle')}
                    </span>
                    <Tag tone="warn">{t('csMaptWorkbench.factorLab.diffBadge')}</Tag>
                  </div>
                  <div className="space-y-2">
                    {CS_FACTOR_DUAL_META.map(f => (
                      <div key={f.id} className="border border-line p-2.5 space-y-1 text-[11.5px]">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-code font-semibold text-ink">
                            {f.id} · {isEn ? f.currentNameEn : f.currentNameZh}
                          </span>
                          <Tag tone={f.driftStatus === 'IDENTICAL_BLOCKED' ? 'down' : 'warn'}>
                            {f.driftStatus}
                          </Tag>
                        </div>
                        <div className="font-code text-[11px] text-ink">
                          v1: {f.currentFormula}
                        </div>
                        <div className="font-code text-[11px] text-ink-3">
                          L1: {isEn ? f.archivedNameEn : f.archivedNameZh} — {f.archivedFormula}
                        </div>
                        <div className="text-ink-2">{isEn ? f.driftSummaryEn : f.driftSummaryZh}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {drawer === 'drafts' && (
                <>
                  <div className="border border-line p-3 space-y-2.5">
                    <div className="text-[12.5px] font-semibold text-ink">
                      {t('csMaptWorkbench.workbench.saveNewDraftTitle')}
                    </div>
                    <input
                      type="text"
                      className="sf-input w-full text-[12px]"
                      placeholder={t('csMaptWorkbench.params.newDraftPlaceholder')}
                      value={draftName}
                      onChange={e => setDraftName(e.target.value)}
                    />
                    <input
                      type="text"
                      className="sf-input w-full text-[12px]"
                      placeholder={t('csMaptWorkbench.params.notePlaceholder')}
                      value={draftNote}
                      onChange={e => setDraftNote(e.target.value)}
                    />
                    <button
                      type="button"
                      className="sf-btn sf-btn-action w-full justify-center"
                      disabled={busy}
                      onClick={handleSaveDraft}
                    >
                      <Save className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{t('csMaptWorkbench.workbench.saveNewDraftBtn')}</span>
                    </button>
                  </div>

                  <div className="border border-line p-3 space-y-2">
                    <div className="text-[12.5px] font-semibold text-ink">
                      {t('csMaptWorkbench.workbench.savedDraftsTitle', { count: drafts.length })}
                    </div>
                    {drafts.length === 0 ? (
                      <p className="text-[12px] text-ink-3">{t('csMaptWorkbench.workbench.noDrafts')}</p>
                    ) : (
                      <div className="space-y-1.5">
                        {drafts.map(d => (
                          <div
                            key={d.draft_id}
                            className={`border p-2 flex items-center justify-between gap-2 text-[12px] ${
                              selectedDraftId === d.draft_id ? 'border-sim bg-sim-soft/40' : 'border-line'
                            }`}
                          >
                            <div className="min-w-0">
                              <div className="font-medium text-ink truncate">{d.name}</div>
                              <div className="font-code text-[10.5px] text-ink-3">
                                v{d.latest_version} · {d.mode} · SHA {d.spec_sha256_short}
                              </div>
                            </div>
                            <button
                              type="button"
                              className="sf-btn sf-btn-secondary sf-btn-sm shrink-0"
                              onClick={() => loadDraftIntoForm(d.draft_id)}
                            >
                              {t('csMaptWorkbench.workbench.loadBtn')}
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {selectedDraftId && (
                    <div className="border border-line p-3 space-y-2.5">
                      <div className="text-[12.5px] font-semibold text-ink">{t('csMaptWorkbench.params.diffTitle')}</div>
                      <div className="grid grid-cols-2 gap-2">
                        <input
                          type="text"
                          className="sf-input font-code text-[12px]"
                          value={diffBase}
                          onChange={e => setDiffBase(e.target.value)}
                          placeholder="default / v1"
                        />
                        <input
                          type="text"
                          className="sf-input font-code text-[12px]"
                          value={diffTarget}
                          onChange={e => setDiffTarget(e.target.value)}
                          placeholder="v2"
                        />
                      </div>
                      <button
                        type="button"
                        className="sf-btn sf-btn-secondary sf-btn-sm"
                        onClick={() => void handleLoadDiff()}
                      >
                        {t('csMaptWorkbench.workbench.computeDiffBtn')}
                      </button>
                      {diffRows.length === 0 ? (
                        <p className="text-[12px] text-ink-3">{t('csMaptWorkbench.params.diffEmpty')}</p>
                      ) : (
                        <div className="space-y-1 text-[11.5px]">
                          {diffRows.map(d => (
                            <div key={d.param_id} className="border-b border-line-soft pb-1 flex justify-between gap-2">
                              <span className="text-ink-2">{isEn ? d.label_en : d.label_zh}</span>
                              <span className="font-code">
                                {JSON.stringify(d.before)} → <strong className="text-sim">{JSON.stringify(d.after)}</strong>
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
