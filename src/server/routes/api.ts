/**
 * SigForge Application REST API Router
 * Exposes authoritative domain services to frontend & external callers
 */

import { Router } from 'express';
import { ResearchService } from '../services/ResearchService.js';
import { GovernanceService } from '../services/GovernanceService.js';
import { SimulationService } from '../services/SimulationService.js';

export function createApiRouter(
  researchService: ResearchService,
  governanceService: GovernanceService,
  simulationService: SimulationService
): Router {
  const router = Router();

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

  return router;
}
