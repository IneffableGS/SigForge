import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FilePlus2,
  Info,
  Play,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import { useI18n } from '../../i18n';
import {
  diagnoseStrategyRun,
  fetchStrategyCatalog,
  getStrategySession,
  listStrategySessions,
  modifyStrategyWithNl,
  parseNaturalLanguage,
  runStrategyBacktest,
  validateStrategyDraft,
  type BacktestDiagnosisResponse,
  type BacktestRunResult,
  type StrategyBuilderCatalog,
  type StrategySessionRecord,
  type StrategySessionSummary,
  type StrategySpecV1,
  type ValidationReport,
} from '../../utils/strategyBuilderApi';
import {
  buildResearchPromptFromHandoff,
  clearResearchHandoff,
  readLatestResearchHandoff,
  type ResearchHandoffPayload,
} from '../../utils/marketWorkbench';
import { StrategySpecEditor } from '../strategy-builder/StrategySpecEditor';
import { StrategyBacktestResults } from '../strategy-builder/StrategyBacktestResults';


function fmtSignedPct(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  const sign = v > 0 ? '+' : '';
  return `${sign}${v.toFixed(2)}%`;
}

function fmtMdd(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  return v === 0 ? '0.00%' : `-${Math.abs(v).toFixed(2)}%`;
}

export const StrategyInterview: React.FC = () => {
  const { t, locale } = useI18n();
  const [catalog, setCatalog] = useState<StrategyBuilderCatalog | null>(null);
  const [sessions, setSessions] = useState<StrategySessionSummary[]>([]);
  const [session, setSession] = useState<StrategySessionRecord | null>(null);
  const [selectedVersionNum, setSelectedVersionNum] = useState<number>(1);
  const [draftSpec, setDraftSpec] = useState<StrategySpecV1 | null>(null);
  const [dirty, setDirty] = useState(false);
  const [liveValidation, setLiveValidation] = useState<ValidationReport | null>(null);

  const [promptMode, setPromptMode] = useState<'create' | 'modify'>('create');
  const [promptInput, setPromptInput] = useState('');
  const [busyParse, setBusyParse] = useState(false);
  const [busySave, setBusySave] = useState(false);
  const [busyBacktest, setBusyBacktest] = useState(false);
  const [busyDiagnose, setBusyDiagnose] = useState(false);
  const [applyingSuggestionId, setApplyingSuggestionId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [optCost2x, setOptCost2x] = useState(true);
  const [optParamSens, setOptParamSens] = useState(true);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [pendingHandoff, setPendingHandoff] = useState<ResearchHandoffPayload | null>(() => readLatestResearchHandoff());

  useEffect(() => {
    const syncHandoff = () => {
      setPendingHandoff(readLatestResearchHandoff());
    };
    window.addEventListener('hashchange', syncHandoff);
    return () => window.removeEventListener('hashchange', syncHandoff);
  }, []);

  const syncSessionState = useCallback((loaded: StrategySessionRecord) => {
    setSession(loaded);
    const ver =
      loaded.versions.find(v => v.versionNumber === loaded.activeVersion) ??
      loaded.versions[loaded.versions.length - 1];
    if (ver) {
      setSelectedVersionNum(ver.versionNumber);
      setDraftSpec(JSON.parse(JSON.stringify(ver.spec)) as StrategySpecV1);
      setLiveValidation(ver.validation);
      setDirty(false);
    }
    setActiveRunId(loaded.runs[0]?.runId ?? null);
    setPromptMode('modify');
  }, []);

  const refreshSessionsList = useCallback(async () => {
    try {
      const { sessions: list } = await listStrategySessions();
      setSessions(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const [cat, sessRes] = await Promise.all([fetchStrategyCatalog(), listStrategySessions()]);
        if (!alive) return;
        setCatalog(cat);
        setSessions(sessRes.sessions);
        if (sessRes.sessions.length > 0) {
          const { session: first } = await getStrategySession(sessRes.sessions[0].sessionId);
          if (alive) syncSessionState(first);
        }
      } catch (err) {
        if (alive) setErrorMsg(err instanceof Error ? err.message : String(err));
      }
    })();
    return () => {
      alive = false;
    };
  }, [syncSessionState]);

  const activeVersionRecord = useMemo(() => {
    if (!session) return null;
    return (
      session.versions.find(v => v.versionNumber === selectedVersionNum) ??
      session.versions[session.versions.length - 1] ??
      null
    );
  }, [session, selectedVersionNum]);

  const activeRun: BacktestRunResult | null = useMemo(() => {
    if (!session || session.runs.length === 0) return null;
    return session.runs.find(r => r.runId === activeRunId) ?? session.runs[0];
  }, [session, activeRunId]);

  const activeDiagnosis: BacktestDiagnosisResponse | null = useMemo(() => {
    if (!session || !activeRun) return null;
    return session.diagnoses[activeRun.runId] ?? null;
  }, [session, activeRun]);

  const templates = useMemo(
    () => [
      { id: 'trend', label: t('strategyBuilder.prompt.tplTrendLabel'), prompt: t('strategyBuilder.prompt.tplTrendPrompt') },
      { id: 'meanrev', label: t('strategyBuilder.prompt.tplMeanRevLabel'), prompt: t('strategyBuilder.prompt.tplMeanRevPrompt') },
      { id: 'vol', label: t('strategyBuilder.prompt.tplVolSizingLabel'), prompt: t('strategyBuilder.prompt.tplVolSizingPrompt') },
      { id: 'mf', label: t('strategyBuilder.prompt.tplMultiFactorLabel'), prompt: t('strategyBuilder.prompt.tplMultiFactorPrompt') },
      { id: 'ambig', label: t('strategyBuilder.prompt.tplAmbiguousLabel'), prompt: t('strategyBuilder.prompt.tplAmbiguousPrompt') },
      { id: 'unsup', label: t('strategyBuilder.prompt.tplUnsupportedLabel'), prompt: t('strategyBuilder.prompt.tplUnsupportedPrompt') },
    ],
    [t],
  );

  const csMfTemplates = useMemo(
    () => [
      { id: 'csmf_bn', label: t('multifactor.interview.tplBnLabel'), prompt: t('multifactor.interview.tplBnPrompt') },
      { id: 'csmf_4h', label: t('multifactor.interview.tpl4hLabel'), prompt: t('multifactor.interview.tpl4hPrompt') },
      { id: 'csmf_icir', label: t('multifactor.interview.tplIcirLabel'), prompt: t('multifactor.interview.tplIcirPrompt') },
    ],
    [t],
  );

  const handleSelectSession = async (sessionId: string) => {
    if (!sessionId) return;
    setErrorMsg(null);
    try {
      const { session: loaded } = await getStrategySession(sessionId);
      syncSessionState(loaded);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    }
  };

  const handleStartBlank = () => {
    setSession(null);
    setDraftSpec(null);
    setLiveValidation(null);
    setActiveRunId(null);
    setDirty(false);
    setPromptMode('create');
    setPromptInput('');
    setErrorMsg(null);
  };

  const handleSelectVersion = (verNum: number) => {
    if (!session) return;
    const ver = session.versions.find(v => v.versionNumber === verNum);
    if (!ver) return;
    setSelectedVersionNum(ver.versionNumber);
    setDraftSpec(JSON.parse(JSON.stringify(ver.spec)) as StrategySpecV1);
    setLiveValidation(ver.validation);
    setDirty(false);
  };

  const handleParseOrModify = async (overrideText?: string, forceMode?: 'create' | 'modify') => {
    const text = (overrideText ?? promptInput).trim();
    if (!text) return;
    const mode = forceMode ?? (session && promptMode === 'modify' ? 'modify' : 'create');
    setBusyParse(true);
    setErrorMsg(null);
    try {
      if (mode === 'create' || !session) {
        const res = await parseNaturalLanguage(text);
        syncSessionState(res.session);
        setPromptInput('');
        void refreshSessionsList();
      } else {
        const res = await modifyStrategyWithNl(session.sessionId, text, draftSpec ?? undefined);
        if (res.session) {
          syncSessionState(res.session);
        }
        setPromptInput('');
        void refreshSessionsList();
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyParse(false);
    }
  };

  const handleDraftChange = async (next: StrategySpecV1) => {
    setDraftSpec(next);
    setDirty(true);
    try {
      const res = await validateStrategyDraft({ spec: next });
      setLiveValidation(res.validation);
    } catch {
      // Keep previous validation until next valid check
    }
  };

  const handleSaveManualVersion = async () => {
    if (!draftSpec || !session) return;
    setBusySave(true);
    setErrorMsg(null);
    try {
      const res = await validateStrategyDraft({
        spec: draftSpec,
        sessionId: session.sessionId,
        saveVersion: true,
      });
      setLiveValidation(res.validation);
      if (res.session) {
        syncSessionState(res.session);
        void refreshSessionsList();
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusySave(false);
    }
  };

  const handleResetDraft = () => {
    if (!activeVersionRecord) return;
    setDraftSpec(JSON.parse(JSON.stringify(activeVersionRecord.spec)) as StrategySpecV1);
    setLiveValidation(activeVersionRecord.validation);
    setDirty(false);
  };

  const handleRunBacktest = async () => {
    if (!session || !draftSpec || !liveValidation?.canBacktest) return;
    setBusyBacktest(true);
    setErrorMsg(null);
    try {
      let targetSession = session;
      let verNum = selectedVersionNum;

      if (dirty && session) {
        const saved = await validateStrategyDraft({
          spec: draftSpec,
          sessionId: session.sessionId,
          saveVersion: true,
        });
        if (saved.session) {
          targetSession = saved.session;
          verNum = saved.session.activeVersion;
        }
      }

      const res = await runStrategyBacktest({
        spec: draftSpec,
        sessionId: targetSession.sessionId,
        versionNumber: verNum,
        runCostStress2x: optCost2x,
        runParamSensitivity: optParamSens,
      });

      if (res.session) {
        setSession(res.session);
        setActiveRunId(res.run.runId);
        setDirty(false);
        void refreshSessionsList();
      }

      // Auto-run evidence-grounded diagnosis right after backtest completes
      if (res.session) {
        setBusyDiagnose(true);
        try {
          const diagRes = await diagnoseStrategyRun({
            sessionId: res.session.sessionId,
            runId: res.run.runId,
          });
          if (diagRes.session) setSession(diagRes.session);
        } catch {
          // Non-fatal; user can still click diagnosis manually
        } finally {
          setBusyDiagnose(false);
        }
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyBacktest(false);
    }
  };

  const handleRequestDiagnosis = async (run: BacktestRunResult) => {
    if (!session) return;
    setBusyDiagnose(true);
    setErrorMsg(null);
    try {
      const res = await diagnoseStrategyRun({ sessionId: session.sessionId, runId: run.runId });
      if (res.session) setSession(res.session);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyDiagnose(false);
    }
  };

  const handleApplySuggestion = async (suggestionId: string, instruction: string) => {
    if (!session) return;
    setApplyingSuggestionId(suggestionId);
    setErrorMsg(null);
    try {
      const res = await modifyStrategyWithNl(session.sessionId, instruction, draftSpec ?? undefined);
      if (res.session) {
        syncSessionState(res.session);
        void refreshSessionsList();
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setApplyingSuggestionId(null);
    }
  };

  const validation = liveValidation;
  const canRunBacktest = Boolean(draftSpec && validation?.canBacktest && !busyBacktest && !busyParse);

  return (
    <div className="space-y-4">
      {/* Top Governance, Parser Transparency & Session Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 border border-line bg-surface-2 px-3 py-2 text-[12px]">
        <div className="flex flex-wrap items-center gap-3 min-w-0">
          <span className="inline-flex items-center gap-1.5 font-medium text-ink">
            <ShieldCheck className="w-3.5 h-3.5 text-up shrink-0" aria-hidden="true" />
            <span>{t('strategyBuilder.header.offlineNotice')}</span>
          </span>
          <span className="text-ink-3 font-code text-[11px]">
            {catalog?.llmConfigured
              ? t('strategyBuilder.header.parserGemini')
              : t('strategyBuilder.header.parserLocal')}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-1.5 text-[11px] text-ink-3">
            <span>{t('strategyBuilder.header.sessionLabel')}</span>
            <select
              className="sf-input text-[11px] font-code py-1 px-2 max-w-[240px]"
              value={session?.sessionId ?? ''}
              onChange={e => void handleSelectSession(e.target.value)}
            >
              {sessions.length === 0 && <option value="">{t('strategyBuilder.header.noSessions')}</option>}
              {sessions.map(s => (
                <option key={s.sessionId} value={s.sessionId}>
                  {s.title} (v{s.versionCount} · {s.runCount} runs)
                </option>
              ))}
            </select>
          </label>

          {session && (
            <label className="inline-flex items-center gap-1.5 text-[11px] text-ink-3">
              <span>{t('strategyBuilder.header.versionLabel')}</span>
              <select
                className="sf-input text-[11px] font-code py-1 px-2"
                value={selectedVersionNum}
                onChange={e => handleSelectVersion(Number(e.target.value))}
              >
                {session.versions.map(v => (
                  <option key={v.versionNumber} value={v.versionNumber}>
                    v{v.versionNumber} · {v.sourceAction}
                  </option>
                ))}
              </select>
            </label>
          )}

          {validation?.specHash && (
            <span className="text-[11px] font-code text-ink-3" title={validation.specHash}>
              {t('strategyBuilder.header.specHash')}: #{validation.specHash.slice(0, 10)}
            </span>
          )}

          <button
            type="button"
            onClick={handleStartBlank}
            className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
          >
            <FilePlus2 className="w-3 h-3" aria-hidden="true" />
            <span>{t('strategyBuilder.header.newSession')}</span>
          </button>

        </div>
      </div>

      {pendingHandoff && (
        <div
          className="border border-tide/40 bg-tide/5 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-3 text-[12px]"
          data-testid="research-handoff-banner"
        >
          <div className="space-y-0.5 min-w-0">
            <div className="text-[10px] font-code font-semibold text-tide">
              {t('strategyBuilder.handoff.badge')}
            </div>
            <div className="font-medium text-ink">
              {t('strategyBuilder.handoff.title', {
                symbol: pendingHandoff.secondarySymbol
                  ? `${pendingHandoff.symbol} × ${pendingHandoff.secondarySymbol}`
                  : pendingHandoff.symbol,
                view: pendingHandoff.originView,
              })}
            </div>
            <div className="text-[11px] text-ink-3">
              {t('strategyBuilder.handoff.meta', {
                view: pendingHandoff.originView,
                tf: pendingHandoff.interval ?? '1h',
                reason: pendingHandoff.reason,
              })}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => {
                const text = buildResearchPromptFromHandoff(pendingHandoff, locale);
                setPromptMode('create');
                setPromptInput(text);
                clearResearchHandoff();
                setPendingHandoff(null);
              }}
              className="sf-btn sf-btn-sm sf-btn-action whitespace-nowrap"
            >
              <span>{t('strategyBuilder.handoff.prefillBtn')}</span>
            </button>
            <button
              type="button"
              onClick={() => {
                clearResearchHandoff();
                setPendingHandoff(null);
              }}
              className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
            >
              <span>{t('strategyBuilder.handoff.dismissBtn')}</span>
            </button>
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="sf-notice" data-tone="down" role="alert">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
          <span className="min-w-0 break-words">
            {t('strategyBuilder.errors.prefix')}
            {errorMsg}
          </span>
        </div>
      )}

      {/* Main 12-Column Research Workbench */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        {/* LEFT 7 COLS: Natural Language Studio + Intent/Assumptions + DSL Editor */}
        <div className="xl:col-span-7 space-y-4 min-w-0">
          {/* Prompt Studio */}
          <div className="border border-line bg-surface p-3.5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5" role="tablist">
                <button
                  type="button"
                  role="tab"
                  aria-selected={promptMode === 'create'}
                  onClick={() => setPromptMode('create')}
                  className={`sf-btn sf-btn-sm whitespace-nowrap ${promptMode === 'create' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                >
                  {t('strategyBuilder.prompt.modeCreate')}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={promptMode === 'modify'}
                  disabled={!session}
                  onClick={() => setPromptMode('modify')}
                  className={`sf-btn sf-btn-sm whitespace-nowrap ${promptMode === 'modify' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
                >
                  {t('strategyBuilder.prompt.modeModify')}
                </button>
              </div>
              <span className="text-[11px] text-ink-3">{t('strategyBuilder.prompt.templatesLabel')}</span>
            </div>

            {/* Canonical Quantitative Starters */}
            <div className="flex flex-wrap gap-1.5">
              {templates.map(tpl => (
                <button
                  key={tpl.id}
                  type="button"
                  disabled={busyParse}
                  onClick={() => {
                    setPromptMode('create');
                    setPromptInput(tpl.prompt);
                    void handleParseOrModify(tpl.prompt, 'create');
                  }}
                  className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
                >
                  {tpl.label}
                </button>
              ))}
            </div>

            {/* CS-MF-CRYPTO Empirical Candidate Templates (M3) */}
            <div className="border-t border-line pt-2.5 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <span className="font-medium text-ink">{t('multifactor.interview.csSectionTitle')}</span>
                <a href="#/models/experiments" className="text-tide hover:underline whitespace-nowrap">
                  {t('multifactor.interview.openPortfolioSuite')} →
                </a>
              </div>
              <p className="text-[11px] text-ink-4">{t('multifactor.interview.csSectionNote')}</p>
              <div className="flex flex-wrap gap-1.5">
                {csMfTemplates.map(tpl => (
                  <button
                    key={tpl.id}
                    type="button"
                    disabled={busyParse}
                    onClick={() => {
                      setPromptMode('create');
                      setPromptInput(tpl.prompt);
                      void handleParseOrModify(tpl.prompt, 'create');
                    }}
                    className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
                  >
                    {tpl.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <textarea
                rows={3}
                className="sf-input w-full text-[13px] leading-relaxed"
                value={promptInput}
                onChange={e => setPromptInput(e.target.value)}
                onKeyDown={e => {
                  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
                    e.preventDefault();
                    void handleParseOrModify();
                  }
                }}
                placeholder={
                  promptMode === 'modify' && session
                    ? t('strategyBuilder.prompt.placeholderModify')
                    : t('strategyBuilder.prompt.placeholderCreate')
                }
              />
              <div className="flex flex-wrap items-center justify-end gap-2">
                <button
                  type="button"
                  disabled={busyParse || !promptInput.trim()}
                  onClick={() => void handleParseOrModify()}
                  className="sf-btn sf-btn-action whitespace-nowrap"
                >
                  <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>
                    {busyParse
                      ? t('strategyBuilder.prompt.submitting')
                      : promptMode === 'modify' && session
                        ? t('strategyBuilder.prompt.submitModify')
                        : t('strategyBuilder.prompt.submitCreate')}
                  </span>
                </button>
              </div>
            </div>
          </div>

          {/* Provenance: Intent, Hypothesis, Explicit Assumptions, Clarifications & Unsupported Requests */}
          {draftSpec && (
            <div className="border border-line bg-surface p-3.5 space-y-3">
              <div className="text-[12px] font-semibold text-ink border-b border-line pb-1.5">
                {t('strategyBuilder.provenance.title')}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-[12px]">
                <div className="space-y-1">
                  <div className="text-[11px] text-ink-3">{t('strategyBuilder.provenance.intent')}</div>
                  <p className="text-ink leading-relaxed">
                    {locale === 'zh-CN' ? draftSpec.provenance.intentSummaryZh : draftSpec.provenance.intentSummaryEn}
                  </p>
                </div>
                <div className="space-y-1">
                  <div className="text-[11px] text-ink-3">{t('strategyBuilder.provenance.hypothesis')}</div>
                  <p className="text-ink-2 leading-relaxed">
                    {locale === 'zh-CN' ? draftSpec.provenance.hypothesisZh : draftSpec.provenance.hypothesisEn}
                  </p>
                </div>
              </div>

              {/* Unsupported Requests (Honest Boundary Disclosure) */}
              {draftSpec.provenance.unsupportedRequests.length > 0 && (
                <div className="border border-down/40 bg-down/5 p-2.5 space-y-1.5">
                  <div className="text-[12px] font-medium text-down flex items-center gap-1.5">
                    <ShieldAlert className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                    <span>{t('strategyBuilder.provenance.unsupportedTitle')}</span>
                  </div>
                  <ul className="space-y-1 text-[12px] text-ink-2">
                    {draftSpec.provenance.unsupportedRequests.map((u, idx) => (
                      <li key={idx} className="flex flex-wrap items-baseline gap-2">
                        <span className="font-code text-[11px] text-down font-medium">
                          [{u.blocking ? t('strategyBuilder.provenance.blockingTag') : t('strategyBuilder.provenance.advisoryTag')}]
                        </span>
                        <span className="font-medium text-ink">{u.clause}:</span>
                        <span>{locale === 'zh-CN' ? u.reasonZh : u.reasonEn}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Clarification Questions */}
              {draftSpec.provenance.clarificationQuestions.length > 0 && (
                <div className="border border-warn/40 bg-warn/5 p-2.5 space-y-2">
                  <div className="text-[12px] font-medium text-ink">
                    {t('strategyBuilder.provenance.clarificationsTitle')}
                  </div>
                  <div className="space-y-2">
                    {draftSpec.provenance.clarificationQuestions.map(q => (
                      <div key={q.id} className="space-y-1">
                        <div className="text-[12px] text-ink-2">
                          {locale === 'zh-CN' ? q.questionZh : q.questionEn}
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {q.suggestions.map((sug, i) => (
                            <button
                              key={i}
                              type="button"
                              disabled={busyParse || !session}
                              onClick={() => void handleParseOrModify(sug, 'modify')}
                              className="sf-btn sf-btn-sm sf-btn-secondary whitespace-nowrap"
                            >
                              {sug}
                            </button>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Explicit Default Assumptions */}
              <div className="space-y-1">
                <div className="text-[11px] text-ink-3">{t('strategyBuilder.provenance.assumptionsTitle')}</div>
                {draftSpec.provenance.explicitAssumptions.length === 0 ? (
                  <p className="text-[12px] text-ink-3">{t('strategyBuilder.provenance.assumptionsEmpty')}</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-[11px] border-collapse">
                      <tbody>
                        {draftSpec.provenance.explicitAssumptions.map((a, idx) => (
                          <tr key={idx} className="border-t border-line/60">
                            <td className="py-1 pr-2 font-code text-ink-3 whitespace-nowrap">{a.field}</td>
                            <td className="py-1 pr-2 font-code text-ink font-medium whitespace-nowrap">{a.value}</td>
                            <td className="py-1 text-ink-2">{locale === 'zh-CN' ? a.reasonZh : a.reasonEn}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Structured Visual Strategy DSL Editor */}
          {draftSpec && (
            <StrategySpecEditor
              draft={draftSpec}
              dirty={dirty}
              saving={busySave}
              catalogIndicators={catalog?.indicators ?? []}
              supportedSymbols={catalog?.symbols ?? ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT', 'DOGEUSDT', 'AVAXUSDT', 'LINKUSDT']}
              supportedTimeframes={catalog?.timeframes ?? ['15m', '1h', '4h', '1d']}
              diffsFromPrev={activeVersionRecord?.diffsFromPrev ?? []}
              onChange={next => void handleDraftChange(next)}
              onSaveVersion={() => void handleSaveManualVersion()}
              onResetDraft={handleResetDraft}
            />
          )}
        </div>

        {/* RIGHT 5 COLS: Pre-Backtest Diagnostic Gate + Execution Console + Version Table */}
        <div className="xl:col-span-5 space-y-4 min-w-0">
          {/* Validation Gate */}
          <div className="border border-line bg-surface p-3.5 space-y-3">
            <div className="flex items-center justify-between gap-2 border-b border-line pb-2">
              <div className="text-[12px] font-semibold text-ink flex items-center gap-1.5">
                <SlidersHorizontal className="w-3.5 h-3.5 text-ink-3" aria-hidden="true" />
                <span>{t('strategyBuilder.validation.title')}</span>
              </div>
              {validation && (
                <span
                  className={`text-[11px] font-medium font-code ${
                    !validation.canBacktest
                      ? 'text-down'
                      : validation.warnings.length > 0
                        ? 'text-warn'
                        : 'text-up'
                  }`}
                >
                  {!validation.canBacktest
                    ? t('strategyBuilder.validation.blocked')
                    : validation.warnings.length > 0
                      ? t('strategyBuilder.validation.warn')
                      : t('strategyBuilder.validation.pass')}
                </span>
              )}
            </div>

            {validation ? (
              <div className="space-y-3">
                {/* Key Gate Numbers */}
                <div className="grid grid-cols-2 gap-2 text-[12px] font-code tabular-nums">
                  <div className="border border-line bg-paper p-2">
                    <div className="text-[10px] font-sans text-ink-3">{t('strategyBuilder.validation.warmup')}</div>
                    <div className="text-ink font-medium">{validation.warmupBars} bars</div>
                  </div>
                  <div className="border border-line bg-paper p-2">
                    <div className="text-[10px] font-sans text-ink-3">{t('strategyBuilder.validation.effectiveSample')}</div>
                    <div className="text-ink font-medium">{validation.effectiveSampleBars} bars</div>
                  </div>
                  <div className="border border-line bg-paper p-2">
                    <div className="text-[10px] font-sans text-ink-3">{t('strategyBuilder.validation.clauses')}</div>
                    <div className="text-ink font-medium">
                      {validation.clauseCount} / depth {validation.astDepth}
                    </div>
                  </div>
                  <div className="border border-line bg-paper p-2">
                    <div className="text-[10px] font-sans text-ink-3">{t('strategyBuilder.validation.lookaheadSafe')}</div>
                    <div className={validation.lookaheadSafe ? 'text-up font-medium text-[11px] font-sans' : 'text-down font-medium text-[11px] font-sans'}>
                      {validation.lookaheadSafe
                        ? t('strategyBuilder.validation.safeLabel')
                        : t('strategyBuilder.validation.unsafeLabel')}
                    </div>
                  </div>
                </div>

                {/* Blocking Errors */}
                {validation.errors.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-semibold text-down">
                      {t('strategyBuilder.validation.errorsTitle')} ({validation.errors.length})
                    </div>
                    {validation.errors.map((iss, i) => (
                      <div key={i} className="border border-down/40 bg-down/5 p-2 text-[12px] space-y-0.5">
                        <div className="font-medium text-down flex items-start gap-1.5">
                          <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />
                          <span>{locale === 'zh-CN' ? iss.messageZh : iss.messageEn}</span>
                        </div>
                        <div className="text-[11px] text-ink-2">
                          {t('strategyBuilder.validation.impactPrefix')}
                          {iss.impactZh}
                        </div>
                        <div className="text-[11px] text-ink-3">
                          {t('strategyBuilder.validation.suggestionPrefix')}
                          {iss.suggestionZh}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Warnings */}
                {validation.warnings.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-semibold text-warn">
                      {t('strategyBuilder.validation.warningsTitle')} ({validation.warnings.length})
                    </div>
                    {validation.warnings.map((iss, i) => (
                      <div key={i} className="border border-warn/40 bg-warn/5 p-2 text-[12px] space-y-0.5">
                        <div className="font-medium text-ink flex items-start gap-1.5">
                          <AlertTriangle className="w-3.5 h-3.5 text-warn shrink-0 mt-0.5" aria-hidden="true" />
                          <span>{locale === 'zh-CN' ? iss.messageZh : iss.messageEn}</span>
                        </div>
                        <div className="text-[11px] text-ink-3">
                          {t('strategyBuilder.validation.suggestionPrefix')}
                          {iss.suggestionZh}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Passed Checks (INFO) */}
                {validation.infos.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[11px] font-medium text-ink-3">
                      {t('strategyBuilder.validation.infosTitle')}
                    </div>
                    {validation.infos.map((iss, i) => (
                      <div key={i} className="flex items-start gap-1.5 text-[11px] text-ink-2">
                        {iss.code.includes('NO_LOOKAHEAD') ? (
                          <CheckCircle2 className="w-3.5 h-3.5 text-up shrink-0 mt-0.5" aria-hidden="true" />
                        ) : (
                          <Info className="w-3.5 h-3.5 text-ink-3 shrink-0 mt-0.5" aria-hidden="true" />
                        )}
                        <span>{locale === 'zh-CN' ? iss.messageZh : iss.messageEn}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <p className="text-[12px] text-ink-3">{t('strategyBuilder.prompt.placeholderCreate')}</p>
            )}
          </div>

          {/* Live Historical Backtest Execution Console */}
          {draftSpec && (
            <div className="border border-line bg-surface p-3.5 space-y-3">
              <div className="text-[12px] font-semibold text-ink border-b border-line pb-1.5">
                {t('strategyBuilder.validation.runSectionTitle')}
              </div>

              <div className="space-y-1.5 text-[12px] text-ink-2">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={optCost2x} onChange={e => setOptCost2x(e.target.checked)} />
                  <span>{t('strategyBuilder.validation.optCost2x')}</span>
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={optParamSens} onChange={e => setOptParamSens(e.target.checked)} />
                  <span>{t('strategyBuilder.validation.optParamSens')}</span>
                </label>
              </div>

              <button
                type="button"
                disabled={!canRunBacktest}
                onClick={() => void handleRunBacktest()}
                className="sf-btn sf-btn-action w-full justify-center whitespace-nowrap"
              >
                <Play className="w-3.5 h-3.5" aria-hidden="true" />
                <span>
                  {busyBacktest
                    ? t('strategyBuilder.validation.runningBtn')
                    : t('strategyBuilder.validation.runBtn')}
                </span>
              </button>

              <p className="text-[11px] text-ink-3 leading-relaxed">
                {t('strategyBuilder.validation.runDisclaimer')}
              </p>
            </div>
          )}

          {/* Version History & Run Comparison Mini-Table */}
          {session && session.versions.length > 0 && (
            <div className="border border-line bg-surface p-3.5 space-y-2">
              <div className="text-[12px] font-semibold text-ink">
                {t('strategyBuilder.validation.versionHistoryTitle')}
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-[11px] border-collapse font-code tabular-nums">
                  <thead>
                    <tr className="border-b border-line text-left text-ink-3">
                      <th className="py-1 pr-2 font-normal">{t('strategyBuilder.validation.colVer')}</th>
                      <th className="py-1 pr-2 font-normal">{t('strategyBuilder.validation.colAction')}</th>
                      <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.validation.colReturn')}</th>
                      <th className="py-1 pr-2 font-normal text-right">{t('strategyBuilder.validation.colSharpe')}</th>
                      <th className="py-1 font-normal text-right">{t('strategyBuilder.validation.colMdd')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {session.versions.map(v => {
                      const matchedRun = session.runs.find(r => r.versionNumber === v.versionNumber);
                      const isSelected = v.versionNumber === selectedVersionNum;
                      return (
                        <tr
                          key={v.versionNumber}
                          onClick={() => handleSelectVersion(v.versionNumber)}
                          className={`border-b border-line/60 cursor-pointer ${isSelected ? 'bg-surface-2' : 'hover:bg-paper'}`}
                        >
                          <td className="py-1.5 pr-2 font-medium text-ink">v{v.versionNumber}</td>
                          <td className="py-1.5 pr-2 font-sans text-ink-2 max-w-[140px] truncate" title={v.noteZh}>
                            {v.noteZh}
                          </td>
                          <td
                            className={`py-1.5 pr-2 text-right ${
                              matchedRun
                                ? matchedRun.metrics1x.totalReturnPct >= 0
                                  ? 'text-up'
                                  : 'text-down'
                                : 'text-ink-3'
                            }`}
                          >
                            {matchedRun ? fmtSignedPct(matchedRun.metrics1x.totalReturnPct) : '--'}
                          </td>
                          <td className="py-1.5 pr-2 text-right text-ink">
                            {matchedRun ? matchedRun.metrics1x.sharpe.toFixed(2) : '--'}
                          </td>
                          <td className="py-1.5 text-right text-down">
                            {matchedRun ? fmtMdd(matchedRun.metrics1x.maxDrawdownPct) : '--'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* FULL-WIDTH BOTTOM: Multi-Dimensional Backtest Results & Evidence-Grounded Diagnosis */}
      {session && session.runs.length > 0 && (
        <StrategyBacktestResults
          sessionId={session.sessionId}
          runs={session.runs}
          activeRunId={activeRun?.runId ?? null}
          onSelectRun={setActiveRunId}
          diagnosis={activeDiagnosis}
          diagnosing={busyDiagnose}
          applyingSuggestionId={applyingSuggestionId}
          onRequestDiagnosis={r => void handleRequestDiagnosis(r)}
          onApplySuggestion={(sid, instr) => void handleApplySuggestion(sid, instr)}
        />
      )}
    </div>
  );
};
