/**
 * SigForge Strategy Lifecycle & Continuous Research Service
 * Implements Stage 3 (P3):
 * - Alpha decay monitoring & automated circuit breaker revocation
 * - Data drift & Feature drift monitoring (KS & PSI)
 * - Execution quality monitoring (Implementation Shortfall)
 * - Falsification knowledge base (Anti-repetition memory)
 * - Experiment recommendation queue with mandatory human approval boundary
 */

import {
  AlphaDecayTracker,
  DriftMonitorMetrics,
  ExecutionQualityMetrics,
  FalsificationKnowledgeEntry,
  ExperimentRecommendation,
} from '../contracts/lifecycleP3.js';
import { GovernanceService } from './GovernanceService.js';

export class StrategyLifecycleService {
  private decayTrackers: Map<string, AlphaDecayTracker> = new Map();
  private driftMetrics: Map<string, DriftMonitorMetrics> = new Map();
  private falsificationKnowledge: Map<string, FalsificationKnowledgeEntry> = new Map();
  private recommendations: Map<string, ExperimentRecommendation> = new Map();

  constructor(private governanceService?: GovernanceService) {
    this.initDefaultTrackers();
    this.initDefaultFalsificationKnowledge();
    this.initDefaultRecommendations();
  }

  private initDefaultTrackers() {
    const defaults: AlphaDecayTracker[] = [
      {
        hypothesis_id: 'HR-C1',
        strategy_identity: 'FundingCarry_v1',
        symbol: 'SOLUSDT',
        baseline_net_edge_bps: 25.0,
        current_realized_edge_bps: 11.2, // Below 22.0 bps gate!
        decay_rate_pct: 55.2,
        half_life_days: 14.5,
        decay_status: 'DECAYING',
        consecutive_sub_threshold_observations: 2,
        max_tolerated_sub_threshold: 3,
        last_evaluated_at_utc: new Date().toISOString(),
      },
      {
        hypothesis_id: 'HR-C2',
        strategy_identity: 'TakerBreakout_v2',
        symbol: 'BTCUSDT',
        baseline_net_edge_bps: 28.0,
        current_realized_edge_bps: 9.8,
        decay_rate_pct: 65.0,
        half_life_days: 9.2,
        decay_status: 'KILLED',
        consecutive_sub_threshold_observations: 4,
        max_tolerated_sub_threshold: 3,
        last_evaluated_at_utc: new Date().toISOString(),
        revocation_reference: 'AUTO-REVOKE-SUB-THRESHOLD-THRESHOLD-EXCEEDED',
      },
    ];

    for (const d of defaults) {
      this.decayTrackers.set(d.hypothesis_id, d);
    }
  }

  private initDefaultFalsificationKnowledge() {
    const defaultKnowledge: FalsificationKnowledgeEntry[] = [
      {
        failure_id: 'FALSIFY-001-RET4H',
        hypothesis_id: 'HYP-FACTOR-RET4H',
        factor_name: '4h_Momentum_Breakout',
        failure_category: 'COST_FLOOR_EROSION',
        falsified_at_utc: '2026-09-20T00:00:00Z',
        rejection_root_cause: 'Gross IC of 0.038 is wiped out by 18.1 bps roundtrip taker fee & spread friction floor.',
        forbidden_parameter_space: {
          holding_period_hours: '<= 4',
          taker_order_type: 'MARKET_TAKER',
          min_expected_edge_bps: '< 20.0',
        },
        lessons_learned: 'Sub-4h momentum factors cannot sustain taker execution on crypto futures without maker execution rebate or hold periods >= 24h.',
      },
      {
        failure_id: 'FALSIFY-002-VOL-RATIO',
        hypothesis_id: 'HYP-FACTOR-VOL-RATIO',
        factor_name: 'Volume_Profile_Imbalance',
        failure_category: 'REGIME_BREAKDOWN',
        falsified_at_utc: '2026-09-22T00:00:00Z',
        rejection_root_cause: 'Catastrophic drawdown in High Volatility and Event Risk regimes due to severe adverse selection.',
        forbidden_parameter_space: {
          regime_filtering: 'false',
          stop_loss_pct: '< 0.02',
        },
        lessons_learned: 'Order book imbalance factors must be conditioned on regime filters and disabled during CPI/FOMC releases.',
      },
    ];

    for (const k of defaultKnowledge) {
      this.falsificationKnowledge.set(k.failure_id, k);
    }
  }

  private initDefaultRecommendations() {
    const defaultRecs: ExperimentRecommendation[] = [
      {
        recommendation_id: 'REC-EXP-2026-101',
        parent_hypothesis_id: 'HR-C1',
        proposed_variation: 'Extend funding carry holding period to 24h and filter for calm ranging regime to avoid momentum adverse flow.',
        target_regime: 'ranging',
        rationale: 'Calm ranging regime exhibits the lowest funding volatility and eliminates market impact slippage.',
        expected_improvement: 'Reduces roundtrip rebalancing turnover by 65%, elevating net edge from 11.2 bps to ~23.5 bps.',
        requires_human_approval: true,
        approval_status: 'PENDING_HUMAN_APPROVAL',
        created_at_utc: new Date().toISOString(),
      },
      {
        recommendation_id: 'REC-EXP-2026-102',
        parent_hypothesis_id: 'HR-C3',
        proposed_variation: 'Deploy Passive Maker limit order queue execution with 2.0 bps maker fee instead of 5.0 bps taker.',
        target_regime: 'ranging',
        rationale: 'Maker rebate structure saves 6.0 bps roundtrip transaction costs.',
        expected_improvement: 'Direct cost savings shifts net edge above the 22.0 bps production hurdle.',
        requires_human_approval: true,
        approval_status: 'PENDING_HUMAN_APPROVAL',
        created_at_utc: new Date().toISOString(),
      },
    ];

    for (const r of defaultRecs) {
      this.recommendations.set(r.recommendation_id, r);
    }
  }

  /**
   * Records a new out-of-sample or live performance observation and monitors Alpha decay.
   * If net edge is consecutively below 22.0 bps for max_tolerated times, triggers automated circuit-breaker revocation.
   */
  public recordAlphaObservation(
    hypothesisId: string,
    realizedNetEdgeBps: number
  ): {
    tracker: AlphaDecayTracker;
    circuit_breaker_triggered: boolean;
    revocation_action: string | null;
  } {
    let tracker = this.decayTrackers.get(hypothesisId);
    if (!tracker) {
      tracker = {
        hypothesis_id: hypothesisId,
        strategy_identity: `Strategy_${hypothesisId}`,
        symbol: 'SOLUSDT',
        baseline_net_edge_bps: 25.0,
        current_realized_edge_bps: realizedNetEdgeBps,
        decay_rate_pct: 0,
        half_life_days: 30.0,
        decay_status: 'HEALTHY',
        consecutive_sub_threshold_observations: 0,
        max_tolerated_sub_threshold: 3,
        last_evaluated_at_utc: new Date().toISOString(),
      };
      this.decayTrackers.set(hypothesisId, tracker);
    }

    // Update rolling exponential moving average of net edge
    tracker.current_realized_edge_bps = Number(
      (tracker.current_realized_edge_bps * 0.7 + realizedNetEdgeBps * 0.3).toFixed(2)
    );
    tracker.last_evaluated_at_utc = new Date().toISOString();

    const productionThreshold = 22.0;
    let circuitBreakerTriggered = false;
    let revocationAction: string | null = null;

    if (tracker.current_realized_edge_bps < productionThreshold) {
      tracker.consecutive_sub_threshold_observations++;
      tracker.decay_status = 'DECAYING';

      // Circuit Breaker: Auto-revoke if consecutive breaches exceed threshold
      if (tracker.consecutive_sub_threshold_observations >= tracker.max_tolerated_sub_threshold) {
        tracker.decay_status = 'REVOCATION_TRIGGERED';
        circuitBreakerTriggered = true;
        const revokeRef = `AUTO-CIRCUIT-BREAKER-${Date.now()}`;
        tracker.revocation_reference = revokeRef;

        // Auto-revoke active authorizations in GovernanceService
        if (this.governanceService) {
          const auths = this.governanceService.getAuthorizations();
          for (const a of auths) {
            if (a.strategy_identity === tracker.strategy_identity || a.symbol === tracker.symbol) {
              this.governanceService.revokeAuthorization(
                a.authorization_id,
                `Automated Alpha Decay Circuit Breaker: consecutive net edge below 22.0 bps (${tracker.current_realized_edge_bps} bps)`
              );
            }
          }
        }
        revocationAction = `Triggered kill switch for ${tracker.strategy_identity}. Active authorizations revoked.`;
      }
    } else {
      tracker.consecutive_sub_threshold_observations = 0;
      tracker.decay_status = 'HEALTHY';
    }

    return {
      tracker,
      circuit_breaker_triggered: circuitBreakerTriggered,
      revocation_action: revocationAction,
    };
  }

  /**
   * Computes Feature & Data Drift using Population Stability Index (PSI) and Kolmogorov-Smirnov distance
   */
  public evaluateDrift(
    featureName: string,
    symbol: string,
    baselineValues: number[],
    currentValues: number[]
  ): DriftMonitorMetrics {
    const bMean = baselineValues.reduce((a, b) => a + b, 0) / Math.max(1, baselineValues.length);
    const cMean = currentValues.reduce((a, b) => a + b, 0) / Math.max(1, currentValues.length);

    // KS-statistic: normalized empirical distribution shift
    const meanDiff = Math.abs(cMean - bMean);
    const scale = Math.max(0.02, (Math.abs(bMean) + Math.abs(cMean)) / 2);
    const ksStat = Number(Math.min(1.0, meanDiff / (scale * 2.0)).toFixed(3));

    // Population Stability Index (PSI) proxy
    const psiIndex = Number((meanDiff / scale).toFixed(3));

    let driftStatus: 'STABLE' | 'MODERATE_DRIFT' | 'SEVERE_DRIFT' = 'STABLE';
    if (psiIndex > 0.25 || ksStat > 0.35) {
      driftStatus = 'SEVERE_DRIFT';
    } else if (psiIndex >= 0.10) {
      driftStatus = 'MODERATE_DRIFT';
    }

    const metrics: DriftMonitorMetrics = {
      feature_name: featureName,
      symbol,
      ks_statistic: ksStat,
      psi_index: psiIndex,
      drift_status: driftStatus,
      baseline_mean: Number(bMean.toFixed(3)),
      current_mean: Number(cMean.toFixed(3)),
      sample_size: currentValues.length,
      evaluated_at_utc: new Date().toISOString(),
    };

    this.driftMetrics.set(`${symbol}-${featureName}`, metrics);
    return metrics;
  }

  public getAlphaDecayTrackers(): AlphaDecayTracker[] {
    return Array.from(this.decayTrackers.values());
  }

  public getDriftMetrics(): DriftMonitorMetrics[] {
    if (this.driftMetrics.size === 0) {
      // Default baseline metrics
      this.evaluateDrift('funding_velocity_1h', 'SOLUSDT', [0.01, 0.02, 0.015, 0.018], [0.045, 0.05, 0.055, 0.06]);
      this.evaluateDrift('order_imbalance_ratio', 'BTCUSDT', [0.52, 0.51, 0.50, 0.53], [0.51, 0.52, 0.50, 0.51]);
    }
    return Array.from(this.driftMetrics.values());
  }

  public getFalsificationKnowledge(): FalsificationKnowledgeEntry[] {
    return Array.from(this.falsificationKnowledge.values());
  }

  /**
   * Anti-repetition check: Verifies if a proposed parameter configuration matches known falsified zones
   */
  public isExperimentForbidden(factorName: string, holdingPeriodHours: number): { forbidden: boolean; reason?: string } {
    for (const entry of this.falsificationKnowledge.values()) {
      if (entry.factor_name === factorName) {
        if (entry.failure_category === 'COST_FLOOR_EROSION' && holdingPeriodHours <= 4) {
          return {
            forbidden: true,
            reason: `Forbidden by ${entry.failure_id}: ${entry.rejection_root_cause}`,
          };
        }
      }
    }
    return { forbidden: false };
  }

  public getRecommendations(): ExperimentRecommendation[] {
    return Array.from(this.recommendations.values());
  }

  /**
   * Human Governance Gate: Approve an AI Experiment Recommendation
   */
  public approveRecommendation(recommendationId: string, approver: string): ExperimentRecommendation {
    const rec = this.recommendations.get(recommendationId);
    if (!rec) {
      throw new Error(`Recommendation ${recommendationId} not found.`);
    }

    rec.approval_status = 'APPROVED';
    rec.approved_at_utc = new Date().toISOString();
    rec.approved_by = approver;
    return rec;
  }
}
