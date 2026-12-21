import type { Express, Request, RequestHandler, Response } from 'express';
import { ResearchExperimentRegistry } from './experimentRegistry';
import type { ResearchWork, WorkResult } from './factor/researchWorker';
import { PROSPECTIVE_HOLDOUT_LOCK_UTC } from './researchContracts';
import { BACKTEST_ENGINE_VERSION, COST_MODEL_VERSION, type BacktestRunResult, type LoadedSymbolData } from './strategyBacktestEngine';
import { defaultStrategyBuilderStore as store, type StrategySessionRecord } from './strategyBuilderStore';
import { diagnoseBacktestWithEvidence, modifyNaturalLanguageStrategy, parseNaturalLanguageStrategy, type BacktestDiagnosisInput } from './strategyNlParser';
import {
  computeSpecDiff, computeSpecHash, INDICATOR_CATALOG, STRATEGY_SPEC_SCHEMA_VERSION, SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES, validateStrategySpec, type StrategySpecV1,
} from './strategySpecDsl';

const prefix = '/api/strategy-builder';
const holdoutMs = Date.parse(PROSPECTIVE_HOLDOUT_LOCK_UTC);

function safeSpec(value: unknown) {
  if (!value || typeof value !== 'object') return null;
  const spec = value as StrategySpecV1;
  if (
    spec.schemaVersion !== STRATEGY_SPEC_SCHEMA_VERSION || typeof spec.id !== 'string' ||
    typeof spec.name !== 'string' || spec.market !== 'BINANCE_USDT_PERP' ||
    (spec.archetype !== 'SINGLE_ASSET_RULES' && spec.archetype !== 'CROSS_SECTIONAL_PORTFOLIO') ||
    !Array.isArray(spec.symbols) || !spec.symbols.every(symbol => typeof symbol === 'string') ||
    !Array.isArray(spec.indicators) || !spec.risk || !spec.sizing || !spec.execution || !spec.provenance
  ) return null;
  try {
    return { spec, validation: validateStrategySpec(spec) };
  } catch {
    return null;
  }
}

function sessionFor(value: unknown, res: Response): StrategySessionRecord | null {
  if (typeof value !== 'string' || !/^[a-zA-Z0-9_-]{1,64}$/.test(value)) {
    res.status(400).json({ error: 'INVALID_SESSION_ID' });
    return null;
  }
  const session = store.getSession(value);
  if (!session) res.status(404).json({ error: 'SESSION_NOT_FOUND' });
  return session;
}

function storedRun(req: Request, res: Response) {
  const session = sessionFor(req.body?.sessionId, res);
  if (!session) return null;
  const runId: unknown = req.body?.runId;
  const run = session.runs.find(item => item.runId === runId);
  if (!run) { res.status(404).json({ error: 'RUN_NOT_FOUND' }); return null; }
  const version = session.versions.find(v => v.versionNumber === run.versionNumber && v.specHash === run.specHash);
  if (!version || computeSpecHash(version.spec) !== run.specHash) {
    res.status(409).json({ error: 'SPEC_VERSION_UNVERIFIABLE' });
    return null;
  }
  return { session, run, version };
}

function trials(run: BacktestRunResult): number {
  return run.paramSensitivityGrid ? run.paramSensitivityGrid.cells.length : 1 + run.paramSensitivity.length;
}

function recordExperiment(session: StrategySessionRecord, spec: StrategySpecV1, run: BacktestRunResult) {
  const fundingBlocked = run.qualificationStatus === 'BLOCKED_FUNDING_UNAVAILABLE';
  new ResearchExperimentRegistry().recordExperiment({
    sessionId: session.sessionId,
    runId: run.runId,
    specId: run.specId,
    specName: spec.name,
    specHash: run.specHash,
    versionNumber: run.versionNumber,
    parentVersionNumber: session.versions.find(v => v.versionNumber === run.versionNumber)?.parentVersionNumber ?? null,
    archetype: spec.archetype,
    symbols: run.dataSnapshot.symbols,
    timeframe: run.dataSnapshot.timeframe,
    outcome: fundingBlocked ? 'FUNDING_BLOCKED' : 'SUCCEEDED',
    failureReason: fundingBlocked ? run.qualificationReasonsZh[0] ?? 'BLOCKED_FUNDING_UNAVAILABLE' : null,
    engineVersion: run.engineVersion,
    costModelVersion: run.costModelVersion,
    executionFidelityTier: run.executionFidelityTier,
    dataTier: run.dataTier,
    pitUniverseStatus: run.dataSnapshot.pitUniverseStatus,
    dataFingerprintSha256: run.dataSnapshot.dataFingerprintSha256,
    barCount: run.dataSnapshot.barCount,
    trialsEvaluatedInRun: trials(run),
    sampleSplitPolicy: 'PURGED_70_30_PLUS_4FOLD_' + run.walkForwardMeta.evaluationMode,
    metricsSummary: {
      totalReturn1xPct: run.metrics1x.totalReturnPct,
      totalReturn15xPct: run.metrics15x?.totalReturnPct ?? null,
      totalReturn2xPct: run.metrics2x?.totalReturnPct ?? null,
      delay1BarReturnPct: run.delayStress1Bar?.totalReturnPct ?? null,
      sharpe1x: run.metrics1x.sharpe,
      maxDrawdownPct: run.metrics1x.maxDrawdownPct,
      tradeCount: run.metrics1x.tradeCount,
      oosHacPValue: run.isOos?.oosStats?.hacPValueOneSided ?? null,
      oosBlockBootstrapPValue: run.isOos?.oosStats?.blockBootstrapPValue ?? null,
      dsrProbability: run.isOos?.oosStats?.dsrProbability ?? null,
    },
    qualificationBreakdown: run.qualificationBreakdown,
  });
}

export function mountStrategyBuilderRoutes(
  app: Express,
  requireKey: RequestHandler,
  json: RequestHandler,
  runWork: (work: ResearchWork, signal: AbortSignal) => Promise<WorkResult>,
  factorQueueActive: () => boolean,
): () => boolean {
  let backtestActive = false;
  app.use(prefix, requireKey);

  app.get(prefix + '/catalog', (_req, res) => res.json({
    schemaVersion: STRATEGY_SPEC_SCHEMA_VERSION,
    executionAuthority: 'OFFLINE_RESEARCH_ONLY',
    llmConfigured: false,
    parserDefaultMode: 'deterministic_local_parser',
    indicators: Object.values(INDICATOR_CATALOG),
    symbols: [...SUPPORTED_SYMBOLS],
    timeframes: [...SUPPORTED_TIMEFRAMES],
    storeMeta: store.getMeta(),
  }));

  app.get(prefix + '/sessions', (_req, res) => res.json({ sessions: store.listSessions(), storeMeta: store.getMeta() }));
  app.get(prefix + '/sessions/:id', (req, res) => {
    const session = sessionFor(req.params.id, res);
    if (session) res.json({ session });
  });

  app.post(prefix + '/parse', json, async (req, res) => {
    const prompt = typeof req.body?.prompt === 'string' ? req.body.prompt.trim() : '';
    if (prompt.length < 4 || prompt.length > 2000) { res.status(400).json({ error: 'INVALID_PROMPT_LENGTH' }); return; }
    const parseResult = await parseNaturalLanguageStrategy(prompt, false);
    const session = store.createSession({
      prompt, spec: parseResult.spec, validation: parseResult.validation, parserMode: parseResult.parserMode,
      assistantSummary: parseResult.validation.summaryZh,
    });
    res.json({ session, parseResult });
  });

  app.post(prefix + '/modify', json, async (req, res) => {
    const instruction = typeof req.body?.instruction === 'string' ? req.body.instruction.trim() : '';
    if (instruction.length < 2 || instruction.length > 1200) { res.status(400).json({ error: 'INVALID_INSTRUCTION' }); return; }
    const session = sessionFor(req.body?.sessionId, res);
    if (!session) return;
    const base = safeSpec(req.body.spec ?? session.versions.find(v => v.versionNumber === session.activeVersion)?.spec);
    if (!base) { res.status(400).json({ error: 'INVALID_SPEC' }); return; }
    const modifyResult = await modifyNaturalLanguageStrategy(base.spec, instruction, false);
    const active = session.versions.find(v => v.versionNumber === session.activeVersion);
    if (modifyResult.diffs.length === 0) { res.json({ session, modifyResult }); return; }
    const saved = store.appendVersion(session.sessionId, {
      sourceAction: 'MODIFY_NL', noteZh: modifyResult.changeSummaryZh, parserMode: modifyResult.parserMode,
      spec: modifyResult.spec, diffsFromPrev: active ? computeSpecDiff(active.spec, modifyResult.spec) : modifyResult.diffs,
      validation: modifyResult.validation, userMessage: instruction, assistantMessage: modifyResult.validation.summaryZh,
    });
    res.json({ session: saved, modifyResult });
  });

  app.post(prefix + '/validate', json, (req, res) => {
    const checked = safeSpec(req.body?.spec);
    if (!checked) { res.status(400).json({ error: 'INVALID_SPEC' }); return; }
    const { spec, validation } = checked;
    if (req.body.sessionId === undefined && !req.body.saveVersion) {
      res.json({ validation, diffs: [], session: null });
      return;
    }
    const session = sessionFor(req.body.sessionId, res);
    if (!session) return;
    const latest = session.versions.find(v => v.versionNumber === session.activeVersion);
    const diffs = latest ? computeSpecDiff(latest.spec, spec) : [];
    const saved = req.body.saveVersion === true
      ? store.appendVersion(session.sessionId, {
          sourceAction: 'MANUAL_EDIT', noteZh: typeof req.body.noteZh === 'string' ? req.body.noteZh.trim().slice(0, 200) : '',
          parserMode: 'manual', spec, diffsFromPrev: diffs, validation,
        })
      : session;
    res.json({ validation, diffs, session: saved });
  });

  app.post(prefix + '/backtest', json, async (req, res) => {
    const session = sessionFor(req.body?.sessionId, res);
    if (!session) return;
    const version = session.versions.find(v => v.versionNumber === (req.body.versionNumber ?? session.activeVersion));
    if (!version) { res.status(404).json({ error: 'SPEC_VERSION_NOT_FOUND' }); return; }
    const checked = safeSpec(version.spec);
    const submitted = req.body.spec === undefined ? checked : safeSpec(req.body.spec);
    if (!checked || !submitted) { res.status(400).json({ error: 'INVALID_SPEC' }); return; }
    if (computeSpecHash(checked.spec) !== version.specHash || computeSpecHash(submitted.spec) !== version.specHash) {
      res.status(409).json({ error: 'SPEC_VERSION_MISMATCH' });
      return;
    }
    if (!checked.validation.canBacktest) {
      res.status(422).json({ error: 'VALIDATION_BLOCKED', detail: checked.validation.summaryZh, validation: checked.validation });
      return;
    }
    if (backtestActive || factorQueueActive()) { res.status(429).json({ error: 'RESEARCH_WORKER_BUSY' }); return; }

    backtestActive = true;
    const client = new AbortController();
    res.once('close', () => client.abort());
    try {
      const registry = new ResearchExperimentRegistry();
      const signal = AbortSignal.any([client.signal, AbortSignal.timeout(90_000)]);
      const { resultSummary } = await runWork({
        type: 'bounded_strategy_backtest', spec: checked.spec,
        options: {
          versionNumber: version.versionNumber, runCostStress15x: true, runDelayStress: true,
          runCostStress2x: req.body.runCostStress2x !== false, runParamSensitivity: req.body.runParamSensitivity !== false,
          priorTrialsCount: registry.getCumulativeTrials(session.sessionId, version.specHash),
        },
      }, signal);
      const run = resultSummary.run as BacktestRunResult;
      const datasets = resultSummary.datasets as LoadedSymbolData[];
      const saved = store.recordRun(session.sessionId, run, datasets);
      if (!saved) throw new Error('SESSION_NOT_FOUND');
      recordExperiment(saved, checked.spec, run);
      res.json({ run, validation: checked.validation, session: saved });
    } catch (err) {
      if (client.signal.aborted) return;
      const detail = err instanceof Error ? err.message : String(err);
      const status = err instanceof Error && err.name === 'TimeoutError' ? 504 : detail.includes('NO_HISTORICAL_DATA') ? 503 : 500;
      res.status(status).json({ error: 'BACKTEST_FAILED', detail });
    } finally {
      backtestActive = false;
    }
  });

  app.post(prefix + '/diagnose', json, async (req, res) => {
    const found = storedRun(req, res);
    if (!found) return;
    const previous = found.session.diagnoses[found.run.runId];
    if (previous) { res.json({ diagnosis: previous, session: found.session }); return; }
    const diagnosis = await diagnoseBacktestWithEvidence(found.version.spec, buildDiagnosisInput(found.run));
    store.recordDiagnosis(found.session.sessionId, found.run.runId, diagnosis);
    res.json({ diagnosis, session: store.getSession(found.session.sessionId) });
  });

  app.post(prefix + '/reproduce', json, async (req, res) => {
    const found = storedRun(req, res);
    if (!found) return;
    const { run: original, version } = found;
    if (original.engineVersion !== BACKTEST_ENGINE_VERSION || original.costModelVersion !== COST_MODEL_VERSION) {
      res.status(409).json({ error: 'ENGINE_OR_COST_VERSION_MISMATCH' });
      return;
    }
    if (!Number.isFinite(original.dataSnapshot.endTs) || original.dataSnapshot.endTs >= holdoutMs) {
      res.status(403).json({ error: 'HOLDOUT_LOCKED_UNTOUCHED' });
      return;
    }
    if (original.dataSnapshot.pitUniverseStatus !== 'NON_PIT_PUBLIC_REST_UNIVERSE') {
      res.status(409).json({ error: 'UNVERIFIABLE_UNIVERSE_PROVENANCE' });
      return;
    }
    if (backtestActive) { res.status(429).json({ error: 'RESEARCH_WORKER_BUSY' }); return; }
    const fingerprint = original.dataSnapshot.dataFingerprintSha256;
    const datasets = store.loadDataSnapshot(fingerprint);
    if (!datasets) { res.status(404).json({ error: 'SNAPSHOT_MISSING_OR_CORRUPT' }); return; }
    if (datasets.some(d => [...d.bars, ...Object.values(d.htfBars).flat()].some(b => b.closeTime >= holdoutMs) ||
      d.funding.some(point => point.fundingTime >= holdoutMs))) {
      res.status(403).json({ error: 'HOLDOUT_LOCKED_UNTOUCHED' });
      return;
    }

    backtestActive = true;
    const client = new AbortController();
    res.once('close', () => client.abort());
    try {
      const { resultSummary } = await runWork({
        type: 'snapshot_strategy_backtest', spec: version.spec, datasets,
        options: {
          versionNumber: version.versionNumber, pitUniverseStatus: original.dataSnapshot.pitUniverseStatus,
          runCostStress15x: Boolean(original.metrics15x), runCostStress2x: Boolean(original.metrics2x),
          runDelayStress: Boolean(original.delayStress1Bar), runParamSensitivity: original.paramSensitivity.length > 0,
          priorTrialsCount: Math.max(0, (original.isOos?.oosStats?.effectiveTrialsCount ?? 1) - trials(original)),
        },
      }, AbortSignal.any([client.signal, AbortSignal.timeout(90_000)]));
      const reproduced = resultSummary.run as BacktestRunResult;
      const fields = [
        'specHash', 'dataSnapshot', 'metrics1x', 'metrics15x', 'metrics2x', 'trades', 'equityCurve',
        'delayStress1Bar', 'fundingAudit', 'isOos', 'walkForward', 'paramSensitivityGrid', 'qualificationBreakdown',
      ] as const;
      const diffFields = fields.filter(field => JSON.stringify(original[field]) !== JSON.stringify(reproduced[field]));
      res.json({
        exactMatch: diffFields.length === 0, diffFields, originalRunId: original.runId, reproducedRunId: reproduced.runId,
        specHash: reproduced.specHash, dataFingerprintSha256: reproduced.dataSnapshot.dataFingerprintSha256,
        engineVersion: reproduced.engineVersion, verifiedAt: Date.now(),
      });
    } catch (err) {
      if (!client.signal.aborted) throw err;
    } finally {
      backtestActive = false;
    }
  });

  return () => backtestActive;
}

function buildDiagnosisInput(run: BacktestRunResult): BacktestDiagnosisInput {
  const wfPositiveFolds = run.walkForward.filter(f => f.returnPct > 0).length;
  let paramRange: number | null = null;
  if (run.paramSensitivity.length >= 2) {
    const rets = run.paramSensitivity.map(p => p.totalReturnPct);
    paramRange = Number((Math.max(...rets) - Math.min(...rets)).toFixed(2));
  }
  const sortedRegimes = [...run.regimeBreakdown].filter(r => r.bars >= 10).sort((a, b) => a.returnPct - b.returnPct);
  const worstRegime = sortedRegimes[0] ?? null;
  const bestRegime = sortedRegimes[sortedRegimes.length - 1] ?? null;

  return {
    runId: run.runId,
    specHash: run.specHash,
    totalReturnPct: run.metrics1x.totalReturnPct,
    annualizedReturnPct: run.metrics1x.annualizedReturnPct,
    benchmarkReturnPct: run.metrics1x.benchmarkReturnPct,
    excessReturnPct: run.metrics1x.excessReturnPct,
    maxDrawdownPct: run.metrics1x.maxDrawdownPct,
    sharpe: run.metrics1x.sharpe,
    sortino: run.metrics1x.sortino,
    calmar: run.metrics1x.calmar,
    tradeCount: run.metrics1x.tradeCount,
    winRatePct: run.metrics1x.winRatePct,
    payoffRatio: run.metrics1x.payoffRatio,
    profitFactor: run.metrics1x.profitFactor,
    avgHoldingBars: run.metrics1x.avgHoldingBars,
    turnoverRatio: run.metrics1x.turnoverRatio,
    costDragPctOfGross: run.metrics1x.costDragPctOfGross,
    totalFeeUsdt: run.metrics1x.totalFeeUsdt,
    totalSlippageUsdt: run.metrics1x.totalSlippageUsdt,
    netFundingUsdt: run.metrics1x.netFundingUsdt,
    liquidationCount: run.metrics1x.liquidationCount,
    cost2xReturnPct: run.metrics2x?.totalReturnPct ?? null,
    cost2xSharpe: run.metrics2x?.sharpe ?? null,
    isReturnPct: run.isOos?.inSample.returnPct ?? null,
    oosReturnPct: run.isOos?.outOfSample.returnPct ?? null,
    isSharpe: run.isOos?.inSample.sharpe ?? null,
    oosSharpe: run.isOos?.outOfSample.sharpe ?? null,
    wfPositiveFolds,
    wfTotalFolds: run.walkForward.length,
    paramSensitivityRangePct: paramRange,
    worstRegimeName: worstRegime?.labelZh ?? null,
    worstRegimeReturnPct: worstRegime?.returnPct ?? null,
    bestRegimeName: bestRegime?.labelZh ?? null,
    bestRegimeReturnPct: bestRegime?.returnPct ?? null,
  };
}
