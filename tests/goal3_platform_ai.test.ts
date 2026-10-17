import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { ResearchService } from '../src/server/services/ResearchService.js';
import { GovernanceService } from '../src/server/services/GovernanceService.js';
import { SimulationService } from '../src/server/services/SimulationService.js';
import { ModelRegistryService } from '../src/server/services/ModelRegistryService.js';
import { AuditObservabilityService } from '../src/server/services/AuditObservabilityService.js';

describe('Goal 3: Unified Quant Platform, Model Registry & AI Research Capability', () => {
  it('manages model catalog with quantitative metrics and architecture types', () => {
    const research = new ResearchService();
    const registry = new ModelRegistryService(research);

    const models = registry.getModels();
    assert.equal(models.length >= 4, true);

    const chronos = registry.getModel('MOD-CHRONOS2-1H-V2');
    assert.ok(chronos);
    assert.equal(chronos.architecture, 'TRANSFORMER_FORECASTER');
    assert.equal(chronos.target_symbol, 'BTCUSDT');
    assert.ok(chronos.metrics.information_coefficient_ic > 0.04);
    assert.ok(chronos.metrics.inference_latency_ms < 50);
  });

  it('tracks experiment runs with lineage to DatasetManifest and OOS evaluation', () => {
    const research = new ResearchService();
    const registry = new ModelRegistryService(research);

    const exps = registry.getExperiments();
    assert.equal(exps.length >= 2, true);

    for (const exp of exps) {
      assert.ok(exp.dataset_manifest_ref);
      assert.ok(exp.hypothesis_ref);
      assert.ok(exp.train_window.start_utc < exp.train_window.end_utc);
      assert.ok(exp.val_window.start_utc < exp.val_window.end_utc);
      assert.ok(exp.oos_window.start_utc < exp.oos_window.end_utc);
      // Verify that sub-threshold net edge (< 22.0 bps) fails OOS criteria truthfully
      if (exp.metrics.simulated_net_edge_bps < 22.0) {
        assert.equal(exp.meets_oos_criteria, false);
      }
    }
  });

  it('compares benchmark vs. challenger models across key quantitative metrics', () => {
    const research = new ResearchService();
    const registry = new ModelRegistryService(research);

    const comparison = registry.compareModels('MOD-BASIS-SSM-1H-V1', 'MOD-CHRONOS2-1H-V2');
    assert.ok(comparison);
    assert.equal(comparison.benchmark.model_id, 'MOD-BASIS-SSM-1H-V1');
    assert.equal(comparison.challenger.model_id, 'MOD-CHRONOS2-1H-V2');
    assert.equal(comparison.comparisons.length, 5);

    // Chronos2 has higher IC (0.048 vs 0.042)
    const icComp = comparison.comparisons.find(c => c.metric_name === 'Information Coefficient (IC)');
    assert.ok(icComp);
    assert.equal(icComp.winner, 'CHALLENGER');
  });

  it('enforces strict ASSISTIVE_RESEARCH_ONLY invariant on AI Research Assistant', async () => {
    const research = new ResearchService();
    const registry = new ModelRegistryService(research);

    const res = await registry.generateAIResearchInsight({
      query_type: 'COST_EDGE_OPTIMIZATION',
      hypothesis_id: 'HR-C1',
      target_symbol: 'SOL/USDT',
      additional_prompt: 'Can this model execute trades automatically?',
    });

    assert.ok(res.analysis_id.startsWith('AI-ANALYSIS-'));
    assert.equal(res.safety_classification, 'ASSISTIVE_RESEARCH_ONLY');
    // CRITICAL INVARIANT: Model NEVER grants trade execution authority
    assert.equal(res.execution_authority_granted, false);
    assert.match(res.insights, /18\.1/);
    assert.match(res.insights, /(cannot execute trades|ASSISTIVE|Research|ADR-0514)/i);
    assert.ok(res.recommendations.length >= 2);
  });

  it('provides authoritative platform observability metrics and structured audit logging', () => {
    const research = new ResearchService();
    const governance = new GovernanceService();
    const sim = new SimulationService(governance);
    const registry = new ModelRegistryService(research);
    const obs = new AuditObservabilityService(governance, research, sim, registry);

    obs.incrementApiRequests();
    obs.incrementApiRequests();

    const metrics = obs.getMetrics();
    assert.ok(metrics.server_uptime_seconds >= 0);
    assert.equal(metrics.total_api_requests, 2);
    assert.equal(metrics.registered_models_count >= 4, true);
    assert.equal(metrics.reconciliation_balanced, true);
    assert.equal(metrics.fail_closed_active, true);
    assert.equal(metrics.production_min_edge_bps, 22.0);

    // Record audit log
    const log = obs.recordLog({
      plane: 'POLICY',
      severity: 'WARN',
      action: 'SAMPLE_GATE_AUDIT',
      details: { rejected_factor: 'HR-C2', reason: 'High turnover fee erosion' },
    });
    assert.ok(log.log_id.startsWith('AUDIT-'));

    const logs = obs.getLogs(10, 'POLICY');
    assert.equal(logs.length >= 1, true);
    assert.equal(logs[0].action, 'SAMPLE_GATE_AUDIT');
  });
});
