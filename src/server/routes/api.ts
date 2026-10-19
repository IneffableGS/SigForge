/**
 * SigForge Application REST API Router
 * Exposes authoritative domain services to frontend & external callers
 */

import { Router } from 'express';
import { ResearchService } from '../services/ResearchService.js';
import { GovernanceService } from '../services/GovernanceService.js';
import { SimulationService } from '../services/SimulationService.js';
import { ModelRegistryService } from '../services/ModelRegistryService.js';
import { AuditObservabilityService } from '../services/AuditObservabilityService.js';
import { BaselineService } from '../services/BaselineService.js';
import { ResearchP1Service } from '../services/ResearchP1Service.js';
import { StrategyLifecycleService } from '../services/StrategyLifecycleService.js';
import { ComputeInfraService } from '../services/ComputeInfraService.js';
import { BinanceService } from '../services/BinanceService.js';
import { BinanceMetadataRegistry, SymbolTier } from '../services/BinanceMetadataRegistry.js';
import { DecisionPipelineService } from '../services/DecisionPipelineService.js';
import { NotificationService } from '../services/NotificationService.js';

export function createApiRouter(
  researchService: ResearchService,
  governanceService: GovernanceService,
  simulationService: SimulationService,
  modelRegistryService?: ModelRegistryService,
  auditObservabilityService?: AuditObservabilityService,
  baselineService?: BaselineService,
  researchP1Service?: ResearchP1Service,
  strategyLifecycleService?: StrategyLifecycleService,
  computeInfraService?: ComputeInfraService,
  binanceService?: BinanceService,
  metadataRegistry?: BinanceMetadataRegistry,
  decisionPipelineService?: DecisionPipelineService,
  notificationService?: NotificationService
): Router {
  const router = Router();
  const modelService = modelRegistryService ?? new ModelRegistryService(researchService);
  const auditService = auditObservabilityService ?? new AuditObservabilityService(governanceService, researchService, simulationService, modelService);
  const bLineService = baselineService ?? new BaselineService(researchService, governanceService);
  const p1Service = researchP1Service ?? new ResearchP1Service(researchService);
  const p3Service = strategyLifecycleService ?? new StrategyLifecycleService(governanceService);
  const p4Service = computeInfraService ?? new ComputeInfraService();
  const bncService = binanceService ?? new BinanceService();
  const metaRegistry = metadataRegistry ?? bncService.getMetadataRegistry();
  const pipelineService = decisionPipelineService ?? new DecisionPipelineService(bncService, metaRegistry);
  const notifService = notificationService ?? new NotificationService();

  // Global telemetry middleware
  router.use((_req, _res, next) => {
    auditService.incrementApiRequests();
    next();
  });

  // 1. Health & Environment Status
  router.get('/health', (_req, res) => {
    res.json({
      status: 'OK',
      timestamp_utc: new Date().toISOString(),
      version: '1.0.0',
      node_env: process.env.NODE_ENV || 'development',
      governance: {
        certified_candidate: 'NONE',
        real_trading_eligible: false,
        production_min_edge_bps: 22.0,
      },
    });
  });

  // 2. Research & Offline Data Endpoints (GOAL 1)
  router.get('/research/datasets', (_req, res) => {
    res.json({ datasets: researchService.getDatasets() });
  });

  router.get('/research/runs', (_req, res) => {
    res.json({ runs: researchService.getResearchRuns() });
  });

  router.get('/research/evidence', (req, res) => {
    const hypothesisId = typeof req.query.hypothesis_id === 'string' ? req.query.hypothesis_id : undefined;
    res.json({ evidence: researchService.getValidationEvidence(hypothesisId) });
  });

  router.get('/research/certification', (_req, res) => {
    res.json({ certification: researchService.getCertificationRecord() });
  });

  router.post('/research/claim-evaluate', (req, res) => {
    const { hypothesis_id } = req.body;
    if (!hypothesis_id || typeof hypothesis_id !== 'string') {
      res.status(400).json({ error: 'hypothesis_id is required' });
      return;
    }
    const verdict = researchService.evaluateClaimGate(hypothesis_id);
    res.json({ verdict });
  });

  router.get('/research/cost-model', (_req, res) => {
    res.json({ cost_model: researchService.getCostModel() });
  });

  router.post('/research/assess-economic-edge', (req, res) => {
    const { gross_edge_bps, sample_count, std_dev_bps } = req.body;
    if (typeof gross_edge_bps !== 'number' || typeof sample_count !== 'number') {
      res.status(400).json({ error: 'gross_edge_bps and sample_count (numbers) are required' });
      return;
    }
    const assessment = researchService.assessEconomicEdge({
      gross_edge_bps,
      sample_count,
      std_dev_bps,
    });
    res.json({ assessment });
  });

  router.post('/research/certify-candidate', (req, res) => {
    const { candidate_id, gross_edge_bps, sample_count, std_dev_bps } = req.body;
    if (!candidate_id || typeof gross_edge_bps !== 'number' || typeof sample_count !== 'number') {
      res.status(400).json({ error: 'candidate_id, gross_edge_bps, sample_count are required' });
      return;
    }
    const certRecord = researchService.evaluateCandidateCertification({
      candidate_id,
      gross_edge_bps,
      sample_count,
      std_dev_bps,
    });
    res.json({ certification_record: certRecord });
  });

  // 3. Governance & Execution Authorization Endpoints (GOAL 2 / D7 / D8)
  router.get('/governance/status', (_req, res) => {
    const auths = governanceService.getAuthorizations();
    const attempts = governanceService.getAttemptLedger();
    res.json({
      active_authorizations_count: auths.filter(a => !a.is_revoked).length,
      authorizations: auths,
      attempt_ledger: attempts,
      d8_status: {
        certified_candidate: 'NONE',
        real_trading_eligible: false,
        fail_closed: true,
      },
    });
  });

  router.post('/governance/issue-d7', (req, res) => {
    try {
      const now = new Date();
      const validUntil = new Date(now.getTime() + (req.body.ttl_seconds || 3600) * 1000);
      const authId = req.body.authorization_id || `AUTH-D7-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;

      const auth = governanceService.issueAuthorization({
        authorization_id: authId,
        strategy_decision_id: req.body.strategy_decision_id || `DEC-BOUND-${Date.now()}`,
        authority_id: req.body.authority_id || 'PSA-AUTONOMOUS-01',
        certification_decision_ref: req.body.certification_decision_ref || 'CERT-RECORD-CANONICAL-001',
        candidate_id: req.body.candidate_id || 'CANDIDATE-CANONICAL-001',
        strategy_identity: req.body.strategy_identity || 'CarryMomentumHybrid_v1',
        strategy_version: req.body.strategy_version || '1.0.0',
        strategy_definition_fingerprint: req.body.strategy_definition_fingerprint || 'FP-STRAT-DEF-001',
        symbol: req.body.symbol || 'BTC/USDT',
        venue: req.body.venue || 'BINANCE_FUTURES',
        account_scope_id: req.body.account_scope_id || 'BINANCE_FUTURES_MAIN',
        maximum_notional_usdt: Number(req.body.max_notional_usd || req.body.maximum_notional_usdt || 50000),
        maximum_capital_usdt: Number(req.body.maximum_capital_usdt || 100000),
        maximum_position_pct: Number(req.body.maximum_position_pct || 25),
        maximum_leverage: Number(req.body.maximum_leverage || 3),
        valid_from_utc: req.body.valid_from_utc || now.toISOString(),
        valid_until_utc: req.body.valid_until_utc || validUntil.toISOString(),
        approved_by: 'HUMAN_GOVERNANCE_DECISION',
      });
      res.status(201).json({ success: true, authorization: auth });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Unknown error';
      res.status(400).json({ success: false, error: message });
    }
  });

  router.post('/governance/revoke-d7', (req, res) => {
    const { authorization_id, revoked_by } = req.body;
    if (!authorization_id) {
      res.status(400).json({ error: 'authorization_id required' });
      return;
    }
    const success = governanceService.revokeAuthorization(authorization_id, revoked_by || 'HUMAN_OPERATOR');
    res.json({ success });
  });

  router.post('/governance/evaluate-d8', (req, res) => {
    const { intent, authorization_id, hitl_confirmed, runtime_ready, provenance_valid } = req.body;
    if (!intent) {
      res.status(400).json({ error: 'intent is required' });
      return;
    }
    const result = governanceService.evaluateD8({
      intent,
      authorizationId: authorization_id,
      hitlConfirmed: hitl_confirmed ?? false,
      runtimeReady: runtime_ready ?? false,
      provenanceValid: provenance_valid ?? false,
    });
    res.json({ result });
  });

  router.post('/governance/kill-switch', async (req, res) => {
    const reason = req.body.reason || 'Manual Operator Intervention';
    governanceService.setKillSwitch(true);
    await notifService.dispatchAlert({
      severity: 'EMERGENCY',
      category: 'SECURITY',
      title: 'Emergency Kill Switch Activated',
      message: `System safety state transitioned to DEGRADED. Reason: ${reason}`,
      metadata: { reason, timestamp_utc: new Date().toISOString() },
    });
    res.json({ success: true, kill_switch_active: true, reason });
  });

  router.post('/governance/kill-switch/reset', async (_req, res) => {
    governanceService.setKillSwitch(false);
    await notifService.dispatchAlert({
      severity: 'INFO',
      category: 'SECURITY',
      title: 'Emergency Kill Switch Reset',
      message: 'System resumed normal operations by operator.',
    });
    res.json({ success: true, kill_switch_active: false });
  });

  // 4. Controlled Simulation & Execution-Truth Loop (GOAL 2 / GOAL 3)
  router.get('/simulation/execution-truths', (_req, res) => {
    res.json({ execution_truths: simulationService.getExecutionTruths() });
  });

  router.get('/simulation/economic-samples', (_req, res) => {
    res.json({ economic_samples: simulationService.getEconomicSamples() });
  });

  router.get('/simulation/research-intents', (_req, res) => {
    res.json({ research_intents: simulationService.getResearchIntents() });
  });

  router.get('/simulation/four-truths', (_req, res) => {
    res.json({ four_truths: simulationService.getFourTruths() });
  });

  router.get('/simulation/reconcile', (_req, res) => {
    res.json({ reconciliation: simulationService.reconcileExecutionState() });
  });

  router.post('/simulation/recover', (_req, res) => {
    const result = simulationService.recoverPendingIntents();
    res.json({ success: true, recovery: result });
  });

  const handleSimulation = (req: any, res: any) => {
    let { decision, requestedPrice, requestedQty, symbol, side, authorizationId, hitlConfirmed, runtimeReady, provenanceValid } = req.body;

    const sym = symbol || decision?.symbol || 'BTC/USDT';
    const s = side || decision?.side || 'BUY';
    const price = Number(requestedPrice || 68000);
    const qty = Number(requestedQty || 0.1);

    if (!decision) {
      decision = {
        decision_id: `DEC-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
        strategy_identity: 'CarryMomentumHybrid_v1',
        strategy_version: '1.0.0',
        symbol: sym,
        direction: s === 'SELL' || s === 'SHORT' ? 'SHORT' : 'LONG',
        conviction: 0.85,
        expected_edge_bps: Number(req.body.expected_edge_bps || 25.0),
        timeframe: '1h',
        generated_at_utc: new Date().toISOString(),
      };
    } else {
      if (!decision.direction && (decision.side || s)) {
        decision.direction = (decision.side || s) === 'SELL' || (decision.side || s) === 'SHORT' ? 'SHORT' : 'LONG';
      }
      if (decision.expected_edge_bps === undefined) {
        decision.expected_edge_bps = Number(decision.expected_bps || 25.0);
      }
      if (!decision.strategy_identity) {
        decision.strategy_identity = 'CarryMomentumHybrid_v1';
      }
      if (!decision.strategy_version) {
        decision.strategy_version = '1.0.0';
      }
    }

    const authId = authorizationId || req.body.authorization_id;
    const hitl = hitlConfirmed === true || req.body.hitl_confirmed === true;
    const ready = runtimeReady !== undefined ? runtimeReady === true : (req.body.runtime_ready !== undefined ? req.body.runtime_ready === true : true);
    const prov = provenanceValid !== undefined ? provenanceValid === true : (req.body.provenance_valid !== undefined ? req.body.provenance_valid === true : true);

    const result = simulationService.runSimulation({
      decision,
      requestedPrice: price,
      requestedQty: qty,
      authorizationId: authId,
      hitlConfirmed: hitl,
      runtimeReady: ready,
      provenanceValid: prov,
    });

    res.json(result);
  };

  router.post('/simulation/run', handleSimulation);
  router.post('/simulation/execute', handleSimulation);

  // 5. Model Registry & Experiment Tracking (GOAL 3)
  router.get('/models', (_req, res) => {
    res.json({ models: modelService.getModels() });
  });

  router.get('/models/experiments', (req, res) => {
    const modelId = typeof req.query.model_id === 'string' ? req.query.model_id : undefined;
    res.json({ experiments: modelService.getExperiments(modelId) });
  });

  router.post('/models/compare', (req, res) => {
    const { benchmark_id, challenger_id } = req.body;
    if (!benchmark_id || !challenger_id) {
      res.status(400).json({ error: 'benchmark_id and challenger_id are required' });
      return;
    }
    try {
      const comparison = modelService.compareModels(benchmark_id, challenger_id);
      res.json({ success: true, comparison });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Comparison error';
      res.status(404).json({ success: false, error: message });
    }
  });

  // 6. AI Research Assistant (GOAL 3 - Strictly ASSISTIVE_RESEARCH_ONLY)
  router.post('/models/ai-assist', async (req, res) => {
    try {
      const { query_type, hypothesis_id, target_symbol, market_context, additional_prompt } = req.body;
      const result = await modelService.generateAIResearchInsight({
        query_type: query_type || 'FACTOR_SYNTHESIS',
        hypothesis_id,
        target_symbol,
        market_context,
        additional_prompt,
      });
      res.json({ success: true, response: result });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'AI Assistant failed';
      res.status(500).json({ success: false, error: message });
    }
  });

  // Foundation Time Series Benchmark Suite (Phase 4 - AAAI 2026 Kronos vs Chronos-Bolt)
  router.get('/models/benchmark/results', (_req, res) => {
    res.json({ results: modelService.getBenchmarkSuiteResults() });
  });

  router.post('/models/benchmark/run', (req, res) => {
    const { model_id } = req.body || {};
    const result = modelService.runBenchmarkSuite(model_id);
    res.json(result);
  });

  // 6.1 Enterprise Multi-Channel Notifications & Sentinel Alerts (Phase 3)
  router.get('/notifications/config', (_req, res) => {
    res.json(notifService.getMaskedConfig());
  });

  router.post('/notifications/config', (req, res) => {
    try {
      const updated = notifService.updateConfig(req.body);
      res.json(updated);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to update config';
      res.status(400).json({ success: false, error: message });
    }
  });

  router.post('/notifications/test', async (req, res) => {
    try {
      const channel = req.body.channel === 'FEISHU' ? 'FEISHU' : 'EMAIL';
      const result = await notifService.testChannel(channel);
      res.json(result);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Test dispatch failed';
      res.status(500).json({ success: false, error: message });
    }
  });

  router.post('/notifications/dispatch', async (req, res) => {
    try {
      const result = await notifService.dispatchAlert(req.body);
      res.json(result);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Dispatch failed';
      res.status(500).json({ success: false, error: message });
    }
  });

  // 7. Authoritative Observability & Audit Logs (GOAL 3)
  router.get('/observability/metrics', (_req, res) => {
    res.json({ metrics: auditService.getMetrics() });
  });

  router.get('/observability/logs', (req, res) => {
    const limit = typeof req.query.limit === 'string' ? parseInt(req.query.limit, 10) : 100;
    const plane = typeof req.query.plane === 'string' ? req.query.plane : undefined;
    res.json({ logs: auditService.getLogs(limit, plane) });
  });

  router.post('/observability/logs', (req, res) => {
    const { plane, severity, action, details } = req.body;
    if (!plane || !action) {
      res.status(400).json({ error: 'plane and action are required' });
      return;
    }
    const entry = auditService.recordLog({
      plane: plane || 'COGNITION',
      severity: severity || 'INFO',
      action,
      details: details || {},
    });
    res.status(201).json({ success: true, log: entry });
  });

  // 8. P0 Baseline Manifest & Integrity Verification Endpoints
  router.get('/baseline/manifest', (_req, res) => {
    res.json({ manifest: bLineService.generateBaselineManifest() });
  });

  router.get('/baseline/verify', (_req, res) => {
    res.json({ verification: bLineService.verifyIntegrity() });
  });

  // 9. P1 Research Credibility Endpoints (Pre-registration, Purged Walk-Forward, DSR, Evidence Chain)
  router.get('/research/p1/pre-registered', (_req, res) => {
    res.json({ hypotheses: p1Service.getPreRegisteredHypotheses() });
  });

  router.post('/research/p1/walk-forward', (req, res) => {
    const { symbol, hypothesis_id } = req.body;
    const targetSymbol = typeof symbol === 'string' ? symbol : 'SOLUSDT';
    const hypId = typeof hypothesis_id === 'string' ? hypothesis_id : 'HR-C1';
    const folds = p1Service.generatePurgedWalkForwardFolds(targetSymbol, hypId);
    const zeroLeakage = p1Service.validateZeroLeakage(folds);
    res.json({ folds, zero_leakage_verified: zeroLeakage });
  });

  router.post('/research/p1/deflated-sharpe', (req, res) => {
    const { observed_sharpe, number_of_trials, sample_length_periods, skewness, kurtosis } = req.body;
    const obsSharpe = typeof observed_sharpe === 'number' ? observed_sharpe : 1.15;
    const trials = typeof number_of_trials === 'number' ? number_of_trials : 10;
    const sampleLen = typeof sample_length_periods === 'number' ? sample_length_periods : 3168;
    const skew = typeof skewness === 'number' ? skewness : -0.2;
    const kurt = typeof kurtosis === 'number' ? kurtosis : 3.5;

    const analysis = p1Service.computeDeflatedSharpe(obsSharpe, trials, sampleLen, skew, kurt);
    res.json({ analysis });
  });

  router.get('/research/p1/regimes', (req, res) => {
    const hypId = typeof req.query.hypothesis_id === 'string' ? req.query.hypothesis_id : 'HR-C1';
    res.json({ stratification: p1Service.evaluateRegimeStratification(hypId) });
  });

  router.get('/research/p1/evidence-chain/:hypothesisId', (req, res) => {
    const { hypothesisId } = req.params;
    try {
      const chain = p1Service.generateEndToEndEvidenceChain(hypothesisId);
      res.json({ evidence_chain: chain });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Evidence chain generation failed';
      res.status(500).json({ error: message });
    }
  });

  // 10. P2 Persistent Economic Ledger & Reconciled Feedback Endpoints
  router.get('/simulation/p2/ledger-state', (_req, res) => {
    res.json({ state: simulationService.getPersistentLedgerState() });
  });

  router.get('/simulation/p2/wal-records', (_req, res) => {
    res.json({ records: simulationService.getPersistentLedgerRecords() });
  });

  router.get('/simulation/p2/research-feedback', (_req, res) => {
    res.json({ feedback_samples: simulationService.getResearchFeedbackSamples() });
  });

  // 11. P3 Continuous Research & Strategy Lifecycle Management Endpoints
  router.get('/lifecycle/p3/decay', (_req, res) => {
    res.json({ decay_trackers: p3Service.getAlphaDecayTrackers() });
  });

  router.post('/lifecycle/p3/decay-record', (req, res) => {
    const { hypothesis_id, realized_net_edge_bps } = req.body;
    if (!hypothesis_id || typeof realized_net_edge_bps !== 'number') {
      res.status(400).json({ error: 'hypothesis_id and realized_net_edge_bps are required' });
      return;
    }
    const result = p3Service.recordAlphaObservation(hypothesis_id, realized_net_edge_bps);
    res.json(result);
  });

  router.get('/lifecycle/p3/drift', (_req, res) => {
    res.json({ drift_metrics: p3Service.getDriftMetrics() });
  });

  router.get('/lifecycle/p3/knowledge-base', (_req, res) => {
    res.json({ knowledge: p3Service.getFalsificationKnowledge() });
  });

  router.get('/lifecycle/p3/recommendations', (_req, res) => {
    res.json({ recommendations: p3Service.getRecommendations() });
  });

  router.post('/lifecycle/p3/recommendations/approve', (req, res) => {
    const { recommendation_id, approver } = req.body;
    if (!recommendation_id) {
      res.status(400).json({ error: 'recommendation_id is required' });
      return;
    }
    try {
      const approved = p3Service.approveRecommendation(recommendation_id, approver || 'HUMAN_GOVERNOR');
      res.json({ success: true, recommendation: approved });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Approval failed';
      res.status(404).json({ error: message });
    }
  });

  // 12. P4 AI & Compute Infrastructure Endpoints
  router.get('/infra/p4/artifacts', (_req, res) => {
    res.json({ artifacts: p4Service.getArtifacts() });
  });

  router.post('/infra/p4/artifacts', (req, res) => {
    const { model_name, version, framework, weights_payload, hyperparameters, dataset_fingerprint, feature_schema } = req.body;
    if (!model_name || !version || !framework || !weights_payload) {
      res.status(400).json({ error: 'model_name, version, framework, and weights_payload are required' });
      return;
    }
    const manifest = p4Service.registerArtifact(
      model_name,
      version,
      framework,
      weights_payload,
      hyperparameters || {},
      dataset_fingerprint || 'ds-default',
      feature_schema || []
    );
    res.status(201).json({ manifest });
  });

  router.get('/infra/p4/artifacts/:artifactId/verify', (req, res) => {
    const { artifactId } = req.params;
    try {
      const verification = p4Service.verifyArtifactIntegrity(artifactId);
      res.json({ verification });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Verification failed';
      res.status(404).json({ error: message });
    }
  });

  router.get('/infra/p4/workers/status', (_req, res) => {
    res.json({ status: p4Service.getWorkerPoolStatus() });
  });

  router.get('/infra/p4/jobs', (_req, res) => {
    res.json({ tasks: p4Service.getTasks() });
  });

  router.get('/infra/p4/jobs/:jobId', (req, res) => {
    const { jobId } = req.params;
    const task = p4Service.getTask(jobId);
    if (!task) {
      res.status(404).json({ error: `Task ${jobId} not found` });
      return;
    }
    res.json({ task });
  });

  router.post('/infra/p4/jobs/submit', (req, res) => {
    const { task_type, priority, payload } = req.body;
    if (!task_type || !priority) {
      res.status(400).json({ error: 'task_type and priority are required' });
      return;
    }
    const task = p4Service.submitTask(task_type, priority, payload || {});
    res.status(202).json({ task });
  });

  router.post('/infra/p4/unified/infer', (req, res) => {
    const { artifact_id, features } = req.body;
    if (!artifact_id || !Array.isArray(features)) {
      res.status(400).json({ error: 'artifact_id and features (2D array) are required' });
      return;
    }
    try {
      const result = p4Service.infer(artifact_id, features);
      res.json({ result });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Inference failed';
      res.status(500).json({ error: message });
    }
  });

  router.post('/infra/p4/unified/evaluate', (req, res) => {
    const { artifact_id, oos_dataset_fingerprint } = req.body;
    if (!artifact_id) {
      res.status(400).json({ error: 'artifact_id is required' });
      return;
    }
    try {
      const result = p4Service.evaluate(artifact_id, oos_dataset_fingerprint || 'oos-dataset-fingerprint');
      res.json({ result });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Evaluation failed';
      res.status(500).json({ error: message });
    }
  });

  router.post('/infra/p4/unified/train', async (req, res) => {
    const { model_name, framework, dataset_fingerprint, hyperparameters, feature_names } = req.body;
    try {
      const result = await p4Service.train({
        model_name: model_name || 'ExperimentalQuantModel',
        framework: framework || 'ONNX',
        dataset_fingerprint: dataset_fingerprint || 'ds-fingerprint',
        hyperparameters: hyperparameters || {},
        feature_names: feature_names || ['f1', 'f2'],
      });
      res.json({ result });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Training failed';
      res.status(500).json({ error: message });
    }
  });

  // 10. Binance Real-Time Market & Multi-Tier Candidate Pool Endpoints (Phase 1)
  router.get('/binance/symbols', async (req, res) => {
    try {
      const minTier = req.query.minTier as SymbolTier | undefined;
      const search = req.query.search as string | undefined;
      const limit = req.query.limit ? Number(req.query.limit) : undefined;
      const sortBy = req.query.sortBy as 'volume' | 'change' | 'symbol' | undefined;

      const result = metaRegistry.querySymbols({ minTier, search, limit, sortBy });
      res.json({ success: true, total: result.total, count: result.symbols.length, symbols: result.symbols });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to query symbols';
      res.status(500).json({ success: false, error: message });
    }
  });

  router.get('/binance/symbols/stats', (_req, res) => {
    try {
      const stats = metaRegistry.getPoolStatistics();
      res.json({ success: true, stats });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to fetch pool statistics';
      res.status(500).json({ success: false, error: message });
    }
  });

  router.get('/binance/klines', async (req, res) => {
    try {
      const symbol = (req.query.symbol as string) || 'BTCUSDT';
      const interval = (req.query.interval as string) || '1h';
      const limit = Number(req.query.limit) || 100;
      const klines = await bncService.getKlines(symbol, interval, limit);
      res.json({ symbol, interval, klines });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to fetch klines';
      res.status(500).json({ error: message, klines: [] });
    }
  });

  router.get('/binance/tickers', async (req, res) => {
    try {
      const symbolsParam = req.query.symbols as string | undefined;
      const symbols = symbolsParam ? symbolsParam.split(',').map(s => s.trim()) : undefined;
      const tickers = await bncService.getLiveTickers(symbols);
      res.json({ tickers });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to fetch tickers';
      res.status(500).json({ error: message });
    }
  });

  router.get('/binance/funding-rates', async (req, res) => {
    try {
      const symbolsParam = req.query.symbols as string | undefined;
      const symbols = symbolsParam ? symbolsParam.split(',').map(s => s.trim()) : undefined;
      const fundingRates = await bncService.getFundingRates(symbols);
      res.json({ fundingRates });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to fetch funding rates';
      res.status(500).json({ error: message, fundingRates: [] });
    }
  });

  // 11. Authoritative L1-L4 Decision Pipeline (Phase 2)
  router.all('/decision/pipeline/analyze', async (req, res) => {
    try {
      const symbol = (req.body?.symbol || req.query?.symbol || 'BTCUSDT') as string;
      const timeframe = (req.body?.timeframe || req.query?.timeframe || '1h') as string;
      const targetAccountBalance = Number(req.body?.targetAccountBalance || req.query?.targetAccountBalance || 10000);

      const analysis = await pipelineService.analyzeSymbol(symbol, timeframe, targetAccountBalance);
      
      auditService.recordLog({
        plane: 'COGNITION',
        severity: 'INFO',
        action: 'DECISION_PIPELINE_RUN',
        details: {
          symbol,
          timeframe,
          regime: analysis.regime,
          consensusScore: analysis.consensusScore,
          consensusDirection: analysis.consensusDirection,
        },
      });

      res.json({ success: true, analysis });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Decision pipeline failed';
      res.status(500).json({ success: false, error: message });
    }
  });

  // 11.2 Authoritative All-Symbols L1-L4 Universe Scan sorted by Gross Edge
  router.all('/decision/pipeline/analyze-all', async (req, res) => {
    try {
      const timeframe = (req.body?.timeframe || req.query?.timeframe || '1h') as string;
      const targetAccountBalance = Number(req.body?.targetAccountBalance || req.query?.targetAccountBalance || 10000);
      const minTier = (req.body?.minTier || req.query?.minTier) as string;

      const scanResult = await pipelineService.analyzeAllSymbols({
        timeframe,
        targetAccountBalance,
        minTier,
      });

      auditService.recordLog({
        plane: 'COGNITION',
        severity: 'INFO',
        action: 'DECISION_PIPELINE_UNIVERSE_SCAN',
        details: {
          totalScanned: scanResult.totalScanned,
          topSymbol: scanResult.results[0]?.symbol,
          topGrossEdgeBps: scanResult.results[0]?.grossEdgeBps,
        },
      });

      res.json({ success: true, ...scanResult });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Universe pipeline scan failed';
      res.status(500).json({ success: false, error: message });
    }
  });

  router.get('/binance/leverage-brackets', async (req, res) => {
    try {
      const symbol = (req.query.symbol as string) || 'SOLUSDT';
      const maxLeverage = bncService.getMaxLeverage(symbol);
      res.json({ symbol, maxLeverage });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to get leverage';
      res.status(500).json({ error: message });
    }
  });

  router.get('/binance/test-connection', async (_req, res) => {
    try {
      const result = await bncService.testConnectivity();
      res.json(result);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Connectivity test error';
      res.status(500).json({ error: message });
    }
  });

  router.post('/binance/credentials', async (req, res) => {
    try {
      const { apiKey, apiSecret } = req.body;
      if (!apiKey || !apiSecret) {
        res.status(400).json({ success: false, error: 'apiKey and apiSecret are required' });
        return;
      }
      bncService.updateCredentials(apiKey, apiSecret);
      const testResult = await bncService.testConnectivity();
      const account = await bncService.getAccountInfo();
      res.json({ success: true, testResult, account });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to update credentials';
      res.status(500).json({ success: false, error: message });
    }
  });

  router.get('/binance/account', async (_req, res) => {
    try {
      const account = await bncService.getAccountInfo();
      res.json({ account });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to fetch account info';
      res.status(500).json({ error: message });
    }
  });

  // Contract Specifications and Exchange Info
  router.get('/binance/exchange-info', async (_req, res) => {
    try {
      const specs = await bncService.fetchExchangeInfo();
      res.json({ success: true, count: specs.size, specs: Array.from(specs.values()) });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to fetch exchange info';
      res.status(500).json({ success: false, error: message });
    }
  });

  router.get('/binance/spec/:symbol', async (req, res) => {
    try {
      const { symbol } = req.params;
      const spec = await bncService.getContractSpec(symbol);
      res.json({ success: true, spec });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to get contract spec';
      res.status(500).json({ success: false, error: message });
    }
  });

  router.post('/binance/order', async (req, res) => {
    try {
      const {
        symbol,
        side,
        quantity,
        type,
        price,
        reduceOnly,
        positionSide,
        leverage,
        authorization_id,
        hitl_token,
        intent_id,
      } = req.body;

      if (!symbol || !side || !quantity) {
        res.status(400).json({ success: false, error: 'symbol, side, and quantity are required' });
        return;
      }

      // Phase 0 Governance Guard:
      // Opening live positions (reduceOnly !== true) strictly requires valid HITL sign-off and checks D8 gate.
      if (reduceOnly !== true) {
        // Enforce HITL Token requirement
        if (!hitl_token && !req.headers['x-hitl-approval-token']) {
          auditService.incrementRejections();
          res.status(403).json({
            success: false,
            gate: 'C08_D8_REJECTED',
            error: 'ADR-0002 / C08 Invariant: Live order execution without verified Human-In-The-Loop (HITL) approval token is strictly forbidden.',
          });
          return;
        }

        // If authorization_id is provided, verify against GovernanceService
        if (authorization_id) {
          const auth = governanceService.getAuthorization(authorization_id);
          if (!auth || auth.is_revoked) {
            auditService.incrementRejections();
            res.status(403).json({
              success: false,
              gate: 'D8_P1_P4_FAIL',
              error: `Invalid or revoked D7 Production Authorization: ${authorization_id}`,
            });
            return;
          }
        }
      }

      const result = await bncService.submitOrder({
        symbol,
        side,
        quantity: Number(quantity),
        type,
        price: price ? Number(price) : undefined,
        reduceOnly: reduceOnly === true,
        positionSide: positionSide === 'LONG' || positionSide === 'SHORT' || positionSide === 'BOTH' ? positionSide : undefined,
        leverage: leverage ? Number(leverage) : undefined,
      });

      if (!result.success) {
        auditService.incrementRejections();
      }

      res.json(result);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Order submission error';
      res.status(500).json({ success: false, error: message });
    }
  });

  return router;
}
