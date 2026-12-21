import { fork } from 'node:child_process';
import { timingSafeEqual } from 'node:crypto';
import { readFileSync } from 'node:fs';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseEnv } from 'node:util';
import express, { type ErrorRequestHandler, type NextFunction, type Request, type Response } from 'express';

import { defaultHistoricalArchiveStore as archive, type ArchiveInterval } from './server/data/historicalArchiveStore';
import { ResearchExperimentRegistry, type ExperimentRegistryEntry } from './server/experimentRegistry';
import {
  buildFactorCatalogApiResponse, buildFactorDetailApiResponse, loadPersistedFactorStudy,
} from './server/factor/factorResearchEngine';
import {
  computeLiveMultiFactorScreener, getMultiFactorModelSpec, loadPersistedMultiFactorFusionStudy, MF_MODEL_CATALOG,
} from './server/factor/multiFactorFusionEngine';
import {
  loadPersistedM3PortfolioSuite, PRE_REGISTERED_M3_SUITE,
  type PortfolioBacktestConfig, type PortfolioConstructionMode, type PortfolioWeightingScheme,
} from './server/factor/portfolioBacktestEngine';
import { defaultResearchJobManager as jobs, type ResearchJobType } from './server/factor/researchJobManager';
import type { ResearchWork, WorkerReply, WorkResult } from './server/factor/researchWorker';
import { loadPersistedM4aValidation, PREREGISTRATION_DRAFT_PATH } from './server/factor/validationSuite';
import { computeMarketScreener } from './server/marketIntelligenceEngine';
import { PROSPECTIVE_HOLDOUT_LOCK_UTC } from './server/researchContracts';
import { mountObservationRoutes } from './server/observationRoutes';
import { mountStrategyBuilderRoutes } from './server/strategyBuilderRoutes';

const AUTHORITY = 'STANDALONE_NODE_EXPLORATORY';

const WORKER = fileURLToPath(new URL('./server/factor/researchWorker.ts', import.meta.url));
const JOB_LABELS: Record<ResearchJobType, string> = {
  m1r_factor_study: 'Funding-inclusive factor study',
  m2_fusion_eval: 'Multi-factor fusion evaluation',
  m3_portfolio_suite: 'Shared-capital portfolio suite',
  m4a_validation: 'Scientific validation',
};

function intervalParam(value: unknown): ArchiveInterval | null {
  if (value == null || value === '') return '1d';
  return value === '1d' || value === '4h' || value === '1h' ? value : null;
}

function studyInterval(value: unknown): '1d' | '4h' | null {
  const interval = intervalParam(value);
  return interval === '1d' || interval === '4h' ? interval : null;
}

function hasArchive(res: Response): boolean {
  if (archive.loadManifest() && archive.loadPitRegistry()) return true;
  res.status(503).json({
    error: 'HISTORICAL_ARCHIVE_NOT_BUILT',
    infrastructureReady: true,
    dataReady: false,
    researchReadyStatus: 'BLOCKED_ARCHIVE_ABSENT',
  });
  return false;
}

function runWork(work: ResearchWork, signal: AbortSignal): Promise<WorkResult> {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const child = fork(WORKER, [], { execArgv: ['--import', 'tsx'] });
    const stop = () => { child.kill(); };
    let reply: WorkerReply | undefined;
    signal.addEventListener('abort', stop, { once: true });
    child.once('message', (message: WorkerReply) => { reply = message; });
    child.once('error', reject);
    child.once('close', (code) => {
      signal.removeEventListener('abort', stop);
      if (signal.aborted) reject(signal.reason);
      else if (code !== 0 || !reply) reject(new Error('Research worker exited before returning a result'));
      else if ('error' in reply) reject(new Error(reply.error));
      else resolve(reply.result);
    });
    child.send(work, err => { if (err) { stop(); reject(err); } });
  });
}

function queueWork(type: ResearchJobType, interval: '1d' | '4h', res: Response): void {
  if (!hasArchive(res)) return;
  const active = jobs.listJobs(100).filter(job => job.status === 'QUEUED' || job.status === 'RUNNING');
  const existing = active.find(job => job.type === type && (type !== 'm1r_factor_study' || job.params.interval === interval));
  if (existing) {
    res.status(202).json({ accepted: true, job: existing });
    return;
  }
  if (active.length >= 8) {
    res.status(429).json({ error: 'RESEARCH_QUEUE_FULL' });
    return;
  }

  const job = jobs.enqueue({
    type,
    label: type === 'm1r_factor_study' ? JOB_LABELS[type] + ' (' + interval.toUpperCase() + ')' : JOB_LABELS[type],
    params: { interval },
    timeoutMs: 300_000,
    executor: ctx => {
      ctx.updateProgress(10, 'Running in research worker');
      return runWork({ type, interval }, ctx.signal);
    },
  });
  res.status(202).json({ accepted: true, job });
}

function projectExperiment(entry: ExperimentRegistryEntry) {
  // Existing local applet ledgers used alternate field names under the same schema version.
  const legacy = entry as ExperimentRegistryEntry & {
    outcomeReason?: string; datasetFingerprint?: string; snapshotId?: string;
    overallQualification?: string; metricsSummary?: { annualizedSharpe?: number; totalReturnPct?: number };
  };
  const { metricsSummary } = legacy;
  const recorded = new Date(entry.recordedAt);
  const evaluatedAt = Number.isFinite(recorded.getTime()) ? recorded.toISOString() : null;
  const trial = entry.runId || entry.experimentId;
  return {
    strategy_id: entry.specId || entry.experimentId,
    name: entry.specName,
    kind: entry.archetype === 'CROSS_SECTIONAL_PORTFOLIO' ? 'model' : 'weekly_book',
    spec: entry.engineVersion + ' (' + entry.timeframe + ')',
    spec_sha256: entry.specHash,
    declared_at: null,
    literature: [],
    evidence_file: entry.artifactPath ?? (legacy.snapshotId ? 'data_runs/research_factors/' + legacy.snapshotId : null),
    evaluated_at: evaluatedAt,
    nature: 'exploratory',
    spec_matches: null,
    decision: entry.outcome,
    decision_rule: entry.failureReason ?? legacy.outcomeReason ?? entry.executionFidelityTier,
    chosen_trial: trial,
    dataset: {
      fingerprint: entry.dataFingerprintSha256 ?? legacy.datasetFingerprint ?? null,
      timeframe: entry.timeframe,
      pit_status: entry.pitUniverseStatus,
      cost_model: entry.costModelVersion,
    },
    feature_factor_ids: [],
    samples: { weeks_with_rows: null, mean_symbols: null, oos_weeks: null, rows: entry.barCount ?? null },
    trials: [{
      trial,
      model: entry.engineVersion,
      role: legacy.overallQualification ?? entry.executionFidelityTier,
      summary: {
        sharpe_annualized: metricsSummary?.sharpe1x ?? metricsSummary?.annualizedSharpe ?? null,
        total_return_pct: metricsSummary?.totalReturn1xPct ?? metricsSummary?.totalReturnPct ?? null,
        max_drawdown_pct: metricsSummary?.maxDrawdownPct ?? null,
      },
      rank_ic_mean: null, rank_ic_weeks: null, per_year_net: null,
      correlation: null, importance_gain: null, retrainings: null, value_unit: 'return', series: [],
    }],
  };
}

export function createApp(apiKey = (process.env.SIGFORGE_API_KEY ?? '').trim()) {
  const app = express();
  app.disable('x-powered-by');
  app.use((_req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
    res.setHeader('X-SigForge-Kernel-Authority', AUTHORITY);
    next();
  });

  function requireApiKey(req: Request, res: Response, next: NextFunction): void {
    const authorization = req.get('Authorization') ?? '';
    const supplied = authorization.startsWith('Bearer ') ? authorization.slice(7) : req.get('X-API-Key') ?? '';
    const expected = Buffer.from(apiKey);
    const token = Buffer.from(supplied.trim());
    if (!expected.length || token.length !== expected.length || !timingSafeEqual(expected, token)) {
      res.status(401).json({ detail: 'Unauthorized' });
      return;
    }
    next();
  }

  const json = express.json({ limit: '32kb' });
  const strategyBacktestActive = mountStrategyBuilderRoutes(
    app, requireApiKey, json, runWork,
    () => jobs.listJobs(100).some(job => job.status === 'QUEUED' || job.status === 'RUNNING'),
  );
  let customRunActive = false;
  mountObservationRoutes(app);
  app.get('/api/research/node/health', (_req, res) => res.json({ status: 'ok', authority: AUTHORITY }));

  app.get('/api/market/multifactor-screener', async (req, res) => {
    const mode = typeof req.query.mode === 'string' ? req.query.mode.trim().toUpperCase() : 'LIVE_MARKET_OBSERVATION';
    if (mode === 'LOCKED_HOLDOUT') {
      res.setHeader('X-SigForge-Research-Mode', mode);
      res.status(403).json({ error: 'HOLDOUT_LOCKED_UNTOUCHED', holdoutLockDateUtc: PROSPECTIVE_HOLDOUT_LOCK_UTC });
      return;
    }
    if (mode !== 'HISTORICAL_RESEARCH_REPLAY' && mode !== 'LIVE_MARKET_OBSERVATION') {
      res.status(400).json({ error: 'INVALID_RESEARCH_MODE' });
      return;
    }
    res.setHeader('X-SigForge-Research-Mode', mode);
    const modelId = String(req.query.modelId ?? 'CRYPTO_NATIVE_RISK_MGD');
    if (!getMultiFactorModelSpec(modelId)) {
      res.status(400).json({ error: 'INVALID_MODEL_ID' });
      return;
    }
    if (!hasArchive(res)) return;

    const live = mode === 'LIVE_MARKET_OBSERVATION' ? await computeMarketScreener().catch(() => null) : null;
    const liveTickers = live?.rows.map(row => ({
      symbol: row.symbol,
      price: row.lastPrice,
      change24hPct: row.change24hPct,
      quoteVolume24hUsdt: row.volume24hUsdt,
      fundingRate: row.fundingRate,
    }));
    res.json(computeLiveMultiFactorScreener({ modelId, mode, liveTickers, totalMarketContracts: live?.rows.length }));
  });

  app.get('/api/research/archive/status', (_req, res) => {
    const manifest = archive.loadManifest();
    const pit = archive.loadPitRegistry();
    if (!manifest || !pit) { hasArchive(res); return; }
    res.json({
      runtimeMode: AUTHORITY,
      authoritativeKernelAttached: false,
      archiveId: manifest.archiveId,
      generatedAtUtc: manifest.generatedAtUtc,
      rootSha256: manifest.rootSha256,
      pitRegistrySha256: manifest.pitRegistrySha256,
      cutoffUtc: manifest.cutoffUtc,
      prospectiveHoldoutLockUtc: manifest.prospectiveHoldoutLockUtc,
      readiness: manifest.readiness,
      universeSummary: manifest.universeSummary,
      datasets: manifest.datasets,
      pitLimitationNote: pit.pitLimitationNote,
    });
  });

  app.get('/api/research/node/factors', (req, res) => {
    const interval = intervalParam(req.query.interval);
    if (!interval) { res.status(400).json({ error: 'INVALID_INTERVAL' }); return; }
    res.json(buildFactorCatalogApiResponse(interval));
  });
  app.get('/api/research/node/factors/:entryId', (req, res) => {
    const interval = intervalParam(req.query.interval);
    if (!interval) { res.status(400).json({ error: 'INVALID_INTERVAL' }); return; }
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(req.params.entryId)) {
      res.status(400).json({ error: 'INVALID_FACTOR_ID' });
      return;
    }
    const detail = buildFactorDetailApiResponse(req.params.entryId, interval);
    if (!detail) { res.status(404).json({ error: 'FACTOR_NOT_FOUND' }); return; }
    res.json(detail);
  });
  app.post('/api/research/factors/evaluate', requireApiKey, json, (req, res) => {
    const interval = studyInterval(req.body?.interval);
    if (!interval) { res.status(400).json({ error: 'INVALID_INTERVAL' }); return; }
    if (req.body?.async === false && req.body?.force !== true) {
      const report = loadPersistedFactorStudy(interval);
      if (report) { res.json({ cached: true, report }); return; }
    }
    if (strategyBacktestActive()) { res.status(429).json({ error: 'STRATEGY_BACKTEST_ACTIVE' }); return; }
    queueWork('m1r_factor_study', interval, res);
  });

  app.get('/api/research/multifactor/models', (_req, res) => res.json({
    catalog: MF_MODEL_CATALOG,
    study: loadPersistedMultiFactorFusionStudy(),
    runtime_mode: AUTHORITY,
    authoritative_kernel_attached: false,
    production_authority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY',
  }));
  app.get('/api/research/portfolio/suite', (req, res) => {
    const suite = loadPersistedM3PortfolioSuite();
    if (!suite || req.query.includeDaily === '1') {
      res.json({ available: Boolean(suite), templates: PRE_REGISTERED_M3_SUITE, suite });
      return;
    }
    res.json({
      available: true, templates: PRE_REGISTERED_M3_SUITE,
      suite: {
        ...suite,
        benchmarks: {
          btc: { ...suite.benchmarks.btc, dailyReturns: undefined },
          eth: { ...suite.benchmarks.eth, dailyReturns: undefined },
        },
        results: suite.results.map(result => ({ ...result, dailyReturns: undefined })),
      },
    });
  });

  app.post('/api/research/portfolio/run', requireApiKey, json, async (req, res) => {
    const body = req.body ?? {};
    const modelId = String(body.modelId ?? 'CRYPTO_NATIVE_RISK_MGD');
    const interval = studyInterval(body.interval);
    const construction = String(body.construction ?? 'LONG_SHORT') as PortfolioConstructionMode;
    const weighting = String(body.weighting ?? 'INVERSE_VOL') as PortfolioWeightingScheme;
    const constructions: PortfolioConstructionMode[] = ['LONG_ONLY', 'LONG_SHORT', 'BETA_NEUTRAL', 'VOL_TARGET'];
    const weightings: PortfolioWeightingScheme[] = ['EQUAL_WEIGHT', 'INVERSE_VOL', 'RISK_BUDGET_F08'];
    const rebalanceDays = Number(body.rebalanceDays ?? 7);
    const costBpsRoundTrip = Number(body.costBpsRoundTrip ?? 24);
    const executionDelayBars = Number(body.executionDelayBars ?? 1);
    const turnoverBufferPct = Number(body.turnoverBufferPct ?? 0.06);
    const error =
      !getMultiFactorModelSpec(modelId) ? 'INVALID_MODEL_ID' :
      !interval ? 'INVALID_INTERVAL' :
      !constructions.includes(construction) ? 'INVALID_CONSTRUCTION' :
      !weightings.includes(weighting) ? 'INVALID_WEIGHTING' : null;
    if (error || !interval) { res.status(400).json({ error }); return; }
    if (
      !Number.isInteger(rebalanceDays) || rebalanceDays < 1 || rebalanceDays > 30 ||
      !Number.isFinite(costBpsRoundTrip) || costBpsRoundTrip < 0 || costBpsRoundTrip > 200 ||
      !Number.isInteger(executionDelayBars) || executionDelayBars < 1 || executionDelayBars > 5 ||
      !Number.isFinite(turnoverBufferPct) || turnoverBufferPct < 0 || turnoverBufferPct > 0.25
    ) { res.status(400).json({ error: 'INVALID_PORTFOLIO_PARAMETERS' }); return; }
    if (!hasArchive(res)) return;
    if (customRunActive) { res.status(429).json({ error: 'PORTFOLIO_RUN_IN_PROGRESS' }); return; }
    const config: PortfolioBacktestConfig = {
      strategyId: 'CUSTOM_' + modelId + '_' + Date.now().toString(36),
      familyId: 'CAND-CS-MF-CRYPTO',
      label: 'Custom ' + modelId,
      modelId, interval, construction, weighting, rebalanceDays, costBpsRoundTrip, executionDelayBars, turnoverBufferPct,
    };
    const client = new AbortController();
    res.once('close', () => client.abort());
    customRunActive = true;
    try {
      const { resultSummary } = await runWork({ type: 'custom_portfolio', config }, AbortSignal.any([client.signal, AbortSignal.timeout(110_000)]));
      res.json(resultSummary);
    } catch (err) {
      if (!client.signal.aborted) throw err;
    } finally {
      customRunActive = false;
    }
  });

  app.get('/api/research/validation/cs-mf-crypto', async (_req, res) => {
    const validation = loadPersistedM4aValidation();
    const draft = await fs.readFile(PREREGISTRATION_DRAFT_PATH, 'utf8').catch((err: NodeJS.ErrnoException) => {
      if (err.code !== 'ENOENT') throw err;
      return null;
    });
    res.json({ available: Boolean(validation), validation, preregistrationDraft: draft === null ? null : JSON.parse(draft) });
  });

  app.get('/api/research/jobs', (req, res) => {
    const limit = Math.trunc(Number(req.query.limit ?? 30)) || 30;
    res.json({ jobs: jobs.listJobs(limit) });
  });
  app.post('/api/research/jobs', requireApiKey, json, (req, res) => {
    const type = String(req.body?.type ?? '') as ResearchJobType;
    if (!Object.hasOwn(JOB_LABELS, type)) { res.status(400).json({ error: 'INVALID_JOB_TYPE' }); return; }
    const interval = studyInterval(req.body?.interval);
    if (!interval) { res.status(400).json({ error: 'INVALID_INTERVAL' }); return; }
    if (strategyBacktestActive()) { res.status(429).json({ error: 'STRATEGY_BACKTEST_ACTIVE' }); return; }
    queueWork(type, interval, res);
  });
  app.post('/api/research/jobs/:jobId/cancel', requireApiKey, (req, res) => {
    const jobId = req.params.jobId;
    if (typeof jobId !== 'string' || !/^[A-Za-z0-9_-]{1,80}$/.test(jobId)) { res.status(400).json({ error: 'INVALID_JOB_ID' }); return; }
    const job = jobs.cancelJob(jobId);
    if (!job) { res.status(404).json({ error: 'JOB_NOT_FOUND' }); return; }
    res.json({ job });
  });

  app.get('/api/research/node/models/experiments', (_req, res) => {
    const registry = new ResearchExperimentRegistry();
    res.json({
      experiments: registry.listExperiments({ limit: 50 }).map(projectExperiment),
      volatility: null,
      stat_kind: 'EXPLORATORY_STANDALONE_NODE',
      source: 'sigforge.experiment_registry.v1',
      runtime_mode: AUTHORITY,
      authoritative_kernel_attached: false,
    });
  });

  app.get('/api/docs/development-log', async (_req, res) => {
    const file = new URL('./docs/development-log.md', import.meta.url);
    try {
      const [stat, content] = await Promise.all([fs.stat(file), fs.readFile(file, 'utf8')]);
      res.json({ path: 'docs/development-log.md', updatedAt: stat.mtime.toISOString(), bytes: stat.size, content });
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code !== 'ENOENT') throw err;
      res.status(404).json({ error: 'DEVELOPMENT_LOG_NOT_FOUND' });
    }
  });

  app.use((_req, res) => res.status(404).json({ error: 'NODE_ROUTE_NOT_FOUND' }));
  const errorHandler: ErrorRequestHandler = (err, req, res, next) => {
    if (res.headersSent) { next(err); return; }
    if (err.type === 'entity.parse.failed') { res.status(400).json({ error: 'INVALID_JSON' }); return; }
    if (err.type === 'entity.too.large') { res.status(413).json({ error: 'REQUEST_TOO_LARGE' }); return; }
    console.error('[sigforge-node]', req.method, req.path, err);
    res.status(500).json({ error: 'RESEARCH_OR_OBSERVATION_FAILED', detail: err instanceof Error ? err.message : String(err) });
  };
  app.use(errorHandler);
  return app;
}

if (process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url) {
  const port = Number(process.env.SIGFORGE_NODE_PORT ?? '3101');
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid SIGFORGE_NODE_PORT');
  let key = process.env.SIGFORGE_API_KEY;
  if (key === undefined) {
    try {
      key = parseEnv(readFileSync(new URL('./.env', import.meta.url), 'utf8')).SIGFORGE_API_KEY;
    } catch (err) {
      if ((err as NodeJS.ErrnoException).code !== 'ENOENT') throw err;
    }
  }
  createApp(key?.trim()).listen(port, '127.0.0.1', () => {
    console.log('[sigforge-node] Listening on http://127.0.0.1:' + port);
  });
}
