import type { Express, Request, RequestHandler, Response } from 'express';
import type { BacktestRunResult } from './strategyBacktestEngine';
import { defaultStrategyBuilderStore as store, type StrategySessionRecord } from './strategyBuilderStore';
import { diagnoseBacktestWithEvidence, modifyNaturalLanguageStrategy, parseNaturalLanguageStrategy, type BacktestDiagnosisInput } from './strategyNlParser';
import {
  computeSpecDiff, computeSpecHash, INDICATOR_CATALOG, STRATEGY_SPEC_SCHEMA_VERSION, SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES, validateStrategySpec, type StrategySpecV1,
} from './strategySpecDsl';

const prefix = '/api/strategy-builder';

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

export function mountStrategyBuilderRoutes(
  app: Express,
  requireKey: RequestHandler,
  json: RequestHandler,
): void {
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

  app.post(prefix + '/diagnose', json, async (req, res) => {
    const found = storedRun(req, res);
    if (!found) return;
    const previous = found.session.diagnoses[found.run.runId];
    if (previous) { res.json({ diagnosis: previous, session: found.session }); return; }
    const diagnosis = await diagnoseBacktestWithEvidence(found.version.spec, buildDiagnosisInput(found.run));
    store.recordDiagnosis(found.session.sessionId, found.run.runId, diagnosis);
    res.json({ diagnosis, session: store.getSession(found.session.sessionId) });
  });

  // The legacy Node worker is deliberately absent from this research service.
  // Existing callers get a migration response with the Python entry point.
  for (const action of ['backtest', 'reproduce']) {
    app.post(prefix + '/' + action, (_req, res) => {
      res.status(409).json({
        error: 'PYTHON_RESEARCH_AUTHORIZATION_REQUIRED',
        detail: 'Use the Python research proposal and owner approval workflow.',
        research_entry: '/api/research/strategy-specs',
      });
    });
  }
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
