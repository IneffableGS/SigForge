/**
 * Layer 2B / M2: Unified Multi-Factor Fusion Engine & Live Market Screener (`sigforge.multifactor_fusion.v1`).
 *
 * Built strictly on top of `factorLibrary.ts`, `statsPrimitives.ts`, and `factorResearchEngine.ts`
 * (zero duplicate factor definitions or math primitives).
 *
 * Supports:
 * - 15 versioned candidate fusion models (Original 8F baseline, Crypto 8F EW, 4-Stage Layered,
 *   Single-Factor ablations, Dual Flow+Crowding, Crypto-Native 3F, Risk-Managed, Reversal-Blended,
 *   Strictly Causal ICIR Shrinkage, and Symmetric Löwdin Orthogonal Blend).
 * - Funding-inclusive all-phase historical model comparison & ablation vs baseline.
 * - Low-latency Live Cross-Sectional Multi-Factor Screener & Market Regime Telemetry (scores ONLY
 *   the latest cross-section + 14-day score evolution; strictly isolates post-2026-12-01 live data
 *   from historical model selection and Holdout).
 *
 * Strictly OFFLINE_RESEARCH_ONLY / OBSERVATION_ONLY: never grants execution authority.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  defaultHistoricalArchiveStore,
  type ArchiveInterval,
  type HistoricalArchiveStore,
  type UnbalancedPanel,
} from '../data/historicalArchiveStore';
import {
  computeFactorPanel,
  getFactorPitTaxonomyStatus,
  loadFactorResearchContract,
  type ComputedFactorPanel,
  type PitTaxonomyStatus,
} from './factorLibrary';
import {
  computeCausalMarketRegimes,
  computeTradableForwardReturnsAndFunding,
  DEFAULT_RESEARCH_ARTIFACTS_DIR,
} from './factorResearchEngine';
import {
  benjaminiHochbergQValues,
  computeNeweyWestHac,
  computeSpearman,
  mean,
  median,
  normalCdf,
  robustCrossSectionalZScore,
  sampleStd,
  symmetricOrthogonalize,
} from '../math/statsPrimitives';
import { defaultExperimentRegistry } from '../experimentRegistry';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..', '..');

export const MULTIFACTOR_FUSION_VERSION = 'sigforge.multifactor_fusion.v1.0-m2';

export type FusionScheme = 'STATIC_WEIGHTED' | 'LAYERED_RISK_MANAGED' | 'CAUSAL_ICIR_SHRINKAGE' | 'LOWDIN_ORTHO';

export interface ModelFactorComponent {
  factorId: string;
  /** +1 for higher-is-better (long), -1 for lower-is-better (short/reversal/crowding/risk). */
  sign: 1 | -1;
  weight: number;
  role: 'ALPHA' | 'CONFIRMATION' | 'RISK_PENALTY';
}

export interface MultiFactorModelSpec {
  modelId: string;
  version: string;
  name: string;
  family: 'BASELINE_8F' | 'SINGLE_FACTOR_ABLATION' | 'CRYPTO_NATIVE' | 'ADAPTIVE_ORTHO';
  scheme: FusionScheme;
  description: string;
  components: ModelFactorComponent[];
  /** Optional asymmetric F08 volatility/crash risk penalty multiplier (penalizes only z_F08 > 0). */
  f08PenaltyScale?: number;
  /** Uses curated static sector taxonomy? Explicitly surfaced for PIT honesty. */
  usesCuratedStaticSector: boolean;
}

export const MF_MODEL_CATALOG: MultiFactorModelSpec[] = [
  {
    modelId: 'ORIG_8F_APPROX',
    version: '1.0.0',
    name: 'Original 8-Factor Equity Approx Baseline',
    family: 'BASELINE_8F',
    scheme: 'STATIC_WEIGHTED',
    description:
      'Control baseline approximating the original 8-factor equity momentum weighting (25/20/15/10/5/10/10/5) mapped onto Crypto perpetuals.',
    components: [
      { factorId: 'F01B_MOM_VOLADJ_5D_RAW', sign: 1, weight: 0.25, role: 'ALPHA' },
      { factorId: 'F02_MOM_ACCEL', sign: 1, weight: 0.2, role: 'CONFIRMATION' },
      { factorId: 'ORIG_F03_RS_VS_BTC', sign: 1, weight: 0.15, role: 'ALPHA' },
      { factorId: 'F04_SECTOR_MOM_BREADTH', sign: 1, weight: 0.1, role: 'ALPHA' },
      { factorId: 'F05_MOM_3M_TREND', sign: 1, weight: 0.05, role: 'ALPHA' },
      { factorId: 'F06_VOL_CONFIRM', sign: 1, weight: 0.1, role: 'CONFIRMATION' },
      { factorId: 'F07_TREND_QUALITY', sign: 1, weight: 0.1, role: 'CONFIRMATION' },
      { factorId: 'F08_VOL_STABILITY_RISK', sign: -1, weight: 0.05, role: 'RISK_PENALTY' },
    ],
    usesCuratedStaticSector: true,
  },
  {
    modelId: 'CRYPTO_8F_EW',
    version: '1.0.0',
    name: 'Crypto-Adapted 8-Factor Equal Weight',
    family: 'BASELINE_8F',
    scheme: 'STATIC_WEIGHTED',
    description: 'Equal-weighted combination of the 8 crypto-adapted momentum/trend/risk factors (F01..F08).',
    components: [
      { factorId: 'F01_MOM_VOLADJ', sign: 1, weight: 0.125, role: 'ALPHA' },
      { factorId: 'F02_MOM_ACCEL', sign: 1, weight: 0.125, role: 'CONFIRMATION' },
      { factorId: 'F03_RESID_MOM_1M', sign: 1, weight: 0.125, role: 'ALPHA' },
      { factorId: 'F04_SECTOR_MOM_BREADTH', sign: 1, weight: 0.125, role: 'ALPHA' },
      { factorId: 'F05_MOM_3M_TREND', sign: 1, weight: 0.125, role: 'ALPHA' },
      { factorId: 'F06_VOL_CONFIRM', sign: 1, weight: 0.125, role: 'CONFIRMATION' },
      { factorId: 'F07_TREND_QUALITY', sign: 1, weight: 0.125, role: 'CONFIRMATION' },
      { factorId: 'F08_VOL_STABILITY_RISK', sign: -1, weight: 0.125, role: 'RISK_PENALTY' },
    ],
    usesCuratedStaticSector: true,
  },
  {
    modelId: 'CRYPTO_LAYERED_4STAGE',
    version: '1.0.0',
    name: '4-Stage Layered Momentum & Risk Architecture',
    family: 'BASELINE_8F',
    scheme: 'LAYERED_RISK_MANAGED',
    description:
      'E05 liquidity gate -> Alpha core (F01/F03/F04/F05) -> Confirmation overlay (F02/F06/F07) -> Asymmetric F08 downside-vol risk penalty.',
    components: [
      { factorId: 'F01_MOM_VOLADJ', sign: 1, weight: 0.2, role: 'ALPHA' },
      { factorId: 'F03_RESID_MOM_1M', sign: 1, weight: 0.25, role: 'ALPHA' },
      { factorId: 'F04_SECTOR_MOM_BREADTH', sign: 1, weight: 0.2, role: 'ALPHA' },
      { factorId: 'F05_MOM_3M_TREND', sign: 1, weight: 0.15, role: 'ALPHA' },
      { factorId: 'F02_MOM_ACCEL', sign: 1, weight: 0.07, role: 'CONFIRMATION' },
      { factorId: 'F06_VOL_CONFIRM', sign: 1, weight: 0.06, role: 'CONFIRMATION' },
      { factorId: 'F07_TREND_QUALITY', sign: 1, weight: 0.07, role: 'CONFIRMATION' },
    ],
    f08PenaltyScale: 0.3,
    usesCuratedStaticSector: true,
  },
  {
    modelId: 'SINGLE_FLOW_E01',
    version: '1.0.0',
    name: 'Single Factor: Bar-CVD Taker Flow (E01)',
    family: 'SINGLE_FACTOR_ABLATION',
    scheme: 'STATIC_WEIGHTED',
    description: 'Standalone taker-buy volume imbalance EMA flow benchmark.',
    components: [{ factorId: 'E01_BAR_CVD_FLOW', sign: 1, weight: 1.0, role: 'ALPHA' }],
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'SINGLE_CROWD_E02',
    version: '1.0.0',
    name: 'Single Factor: Funding Crowding Carry (E02)',
    family: 'SINGLE_FACTOR_ABLATION',
    scheme: 'STATIC_WEIGHTED',
    description: 'Standalone contrarian funding crowding factor (long uncrowded/negative funding, short crowded positive funding).',
    components: [{ factorId: 'E02_FUNDING_CROWDING', sign: -1, weight: 1.0, role: 'ALPHA' }],
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'SINGLE_SECTOR_F04',
    version: '1.0.0',
    name: 'Single Factor: Curated Sector Breadth (F04)',
    family: 'SINGLE_FACTOR_ABLATION',
    scheme: 'STATIC_WEIGHTED',
    description: 'Standalone leave-one-out sector momentum & breadth (CURATED_STATIC_TAXONOMY_PARTIAL_PIT).',
    components: [{ factorId: 'F04_SECTOR_MOM_BREADTH', sign: 1, weight: 1.0, role: 'ALPHA' }],
    usesCuratedStaticSector: true,
  },
  {
    modelId: 'SINGLE_CLUSTER_F04B',
    version: '1.0.0',
    name: 'Single Factor: Causal Cluster Breadth (F04B)',
    family: 'SINGLE_FACTOR_ABLATION',
    scheme: 'STATIC_WEIGHTED',
    description: 'Standalone unsupervised causal 60d correlation-cluster momentum & breadth proxy.',
    components: [{ factorId: 'F04B_CLUSTER_MOM_BREADTH', sign: 1, weight: 1.0, role: 'ALPHA' }],
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'SINGLE_REV_SHORT_F01B',
    version: '1.0.0',
    name: 'Single Factor: 5D Short-Term Reversal (-F01B)',
    family: 'SINGLE_FACTOR_ABLATION',
    scheme: 'STATIC_WEIGHTED',
    description: 'Standalone 5-day vol-adjusted short-term reversal hypothesis.',
    components: [{ factorId: 'F01B_MOM_VOLADJ_5D_RAW', sign: -1, weight: 1.0, role: 'ALPHA' }],
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'SINGLE_REV_RESID_F03',
    version: '1.0.0',
    name: 'Single Factor: 1M Idiosyncratic Reversal (-F03)',
    family: 'SINGLE_FACTOR_ABLATION',
    scheme: 'STATIC_WEIGHTED',
    description: 'Standalone 30-day beta-hedged residual reversal hypothesis.',
    components: [{ factorId: 'F03_RESID_MOM_1M', sign: -1, weight: 1.0, role: 'ALPHA' }],
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'DUAL_FLOW_CROWD',
    version: '1.0.0',
    name: 'Dual Crypto-Native Core: Flow + Crowding (E01 + E02)',
    family: 'CRYPTO_NATIVE',
    scheme: 'STATIC_WEIGHTED',
    description: 'Simple 2-factor crypto perpetual core combining taker flow (50%) and contrarian funding crowding (50%).',
    components: [
      { factorId: 'E01_BAR_CVD_FLOW', sign: 1, weight: 0.5, role: 'ALPHA' },
      { factorId: 'E02_FUNDING_CROWDING', sign: -1, weight: 0.5, role: 'ALPHA' },
    ],
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'CRYPTO_NATIVE_3F',
    version: '1.0.0',
    name: 'CS-MF-CRYPTO 3F Core (Flow + Crowding + Causal Cluster)',
    family: 'CRYPTO_NATIVE',
    scheme: 'STATIC_WEIGHTED',
    description:
      'Pure market-data-derived 3-factor crypto composite: E02 crowding (45%) + E01 taker flow (35%) + F04B causal cluster breadth (20%).',
    components: [
      { factorId: 'E02_FUNDING_CROWDING', sign: -1, weight: 0.45, role: 'ALPHA' },
      { factorId: 'E01_BAR_CVD_FLOW', sign: 1, weight: 0.35, role: 'ALPHA' },
      { factorId: 'F04B_CLUSTER_MOM_BREADTH', sign: 1, weight: 0.2, role: 'ALPHA' },
    ],
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    version: '1.0.0',
    name: 'CS-MF-CRYPTO Risk-Managed (+Basis & F08 Penalty)',
    family: 'CRYPTO_NATIVE',
    scheme: 'LAYERED_RISK_MANAGED',
    description:
      'E02 crowding (40%) + E01 flow (30%) + F04B causal cluster (15%) + E03 basis carry (15%), overlaid with asymmetric F08 tail-volatility penalty.',
    components: [
      { factorId: 'E02_FUNDING_CROWDING', sign: -1, weight: 0.4, role: 'ALPHA' },
      { factorId: 'E01_BAR_CVD_FLOW', sign: 1, weight: 0.3, role: 'ALPHA' },
      { factorId: 'F04B_CLUSTER_MOM_BREADTH', sign: 1, weight: 0.15, role: 'ALPHA' },
      { factorId: 'E03_BASIS_TERM', sign: -1, weight: 0.15, role: 'CONFIRMATION' },
    ],
    f08PenaltyScale: 0.25,
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'CRYPTO_NATIVE_PLUS_REV',
    version: '1.0.0',
    name: 'CS-MF-CRYPTO + Residual Reversal Blend',
    family: 'CRYPTO_NATIVE',
    scheme: 'LAYERED_RISK_MANAGED',
    description:
      'Blends crypto-native E02/E01/F04B with 15% idiosyncratic residual reversal (-F03) and F08 tail-risk penalty.',
    components: [
      { factorId: 'E02_FUNDING_CROWDING', sign: -1, weight: 0.4, role: 'ALPHA' },
      { factorId: 'E01_BAR_CVD_FLOW', sign: 1, weight: 0.3, role: 'ALPHA' },
      { factorId: 'F04B_CLUSTER_MOM_BREADTH', sign: 1, weight: 0.15, role: 'ALPHA' },
      { factorId: 'F03_RESID_MOM_1M', sign: -1, weight: 0.15, role: 'ALPHA' },
    ],
    f08PenaltyScale: 0.2,
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'CAUSAL_ICIR_SHRINKAGE',
    version: '1.0.0',
    name: 'Causal Rolling 180D ICIR Shrinkage Fusion',
    family: 'ADAPTIVE_ORTHO',
    scheme: 'CAUSAL_ICIR_SHRINKAGE',
    description:
      'Strictly causal trailing 180d ICIR weights (50% shrunk toward equal weight, embargoed by horizon H) over [E02, E01, E03, F04B, F05].',
    components: [
      { factorId: 'E02_FUNDING_CROWDING', sign: -1, weight: 0.2, role: 'ALPHA' },
      { factorId: 'E01_BAR_CVD_FLOW', sign: 1, weight: 0.2, role: 'ALPHA' },
      { factorId: 'E03_BASIS_TERM', sign: -1, weight: 0.2, role: 'CONFIRMATION' },
      { factorId: 'F04B_CLUSTER_MOM_BREADTH', sign: 1, weight: 0.2, role: 'ALPHA' },
      { factorId: 'F05_MOM_3M_TREND', sign: 1, weight: 0.2, role: 'ALPHA' },
    ],
    f08PenaltyScale: 0.2,
    usesCuratedStaticSector: false,
  },
  {
    modelId: 'LOWDIN_ORTHO_BLEND',
    version: '1.0.0',
    name: 'Symmetric Löwdin Orthogonalized Crypto Blend',
    family: 'ADAPTIVE_ORTHO',
    scheme: 'LOWDIN_ORTHO',
    description:
      'Per-bar symmetric Löwdin orthogonalization (S^-1/2) of [E02, E01, E03, F04B, F08_risk] eliminating cross-factor collinearity with equal orthogonal weights.',
    components: [
      { factorId: 'E02_FUNDING_CROWDING', sign: -1, weight: 0.25, role: 'ALPHA' },
      { factorId: 'E01_BAR_CVD_FLOW', sign: 1, weight: 0.25, role: 'ALPHA' },
      { factorId: 'E03_BASIS_TERM', sign: -1, weight: 0.2, role: 'CONFIRMATION' },
      { factorId: 'F04B_CLUSTER_MOM_BREADTH', sign: 1, weight: 0.2, role: 'ALPHA' },
      { factorId: 'F08_VOL_STABILITY_RISK', sign: -1, weight: 0.1, role: 'RISK_PENALTY' },
    ],
    usesCuratedStaticSector: false,
  },
];

export function getMultiFactorModelSpec(modelId: string): MultiFactorModelSpec | null {
  return MF_MODEL_CATALOG.find(m => m.modelId === modelId) ?? null;
}

export interface AssetFactorContribution {
  factorId: string;
  sign: 1 | -1;
  role: 'ALPHA' | 'CONFIRMATION' | 'RISK_PENALTY';
  rawValue: number | null;
  zScore: number | null;
  effectiveWeight: number;
  contribution: number;
}

export interface ComputedMultiFactorPanel {
  modelId: string;
  spec: MultiFactorModelSpec;
  symbols: string[];
  timestamps: number[];
  scores: Array<Array<number | null>>;
  riskPenalties: Array<Array<number>>;
  /** Latest effective component weights per factorId (useful for causal ICIR models). */
  latestWeights: Record<string, number>;
}

/**
 * Compute strictly causal cross-sectional multi-factor composite scores at every bar t.
 */
export function computeMultiFactorModelPanel(
  spec: MultiFactorModelSpec,
  computed: ComputedFactorPanel,
  panel: UnbalancedPanel,
  causalFwdTotalLong?: Array<Array<number | null>>,
  embargoBars = 7,
): ComputedMultiFactorPanel {
  const T = panel.timestamps.length;
  const S = panel.symbols.length;
  const B = panel.barsPerDay;
  const scores: Array<Array<number | null>> = Array.from({ length: T }, () => new Array<number | null>(S).fill(null));
  const riskPenalties: Array<Array<number>> = Array.from({ length: T }, () => new Array<number>(S).fill(0));

  const K = spec.components.length;
  const f08Mat = spec.f08PenaltyScale && spec.f08PenaltyScale > 0 ? computed.values.F08_VOL_STABILITY_RISK : undefined;

  // Precompute cross-sectional Z-scores for all required components once
  const compZ: Array<Array<Array<number | null>>> = spec.components.map(c => {
    const mat = computed.values[c.factorId];
    const zMat: Array<Array<number | null>> = new Array(T);
    for (let t = 0; t < T; t++) {
      if (!mat) {
        zMat[t] = new Array<number | null>(S).fill(null);
      } else {
        const z = robustCrossSectionalZScore(mat[t]);
        if (c.sign === -1) {
          for (let s = 0; s < S; s++) {
            if (z[s] !== null) z[s] = -z[s]!;
          }
        }
        zMat[t] = z;
      }
    }
    return zMat;
  });

  const f08Z: Array<Array<number | null>> | null = f08Mat
    ? Array.from({ length: T }, (_, t) => robustCrossSectionalZScore(f08Mat[t]))
    : null;

  // Causal rolling 180d ICIR weights (strictly embargoed by embargoBars so zero lookahead!)
  const dynamicWeights: number[][] | null =
    spec.scheme === 'CAUSAL_ICIR_SHRINKAGE' && causalFwdTotalLong
      ? Array.from({ length: T }, () => spec.components.map(c => c.weight))
      : null;

  if (dynamicWeights && causalFwdTotalLong) {
    const winBars = 180 * B;
    const stepBars = 7 * B; // re-estimate weekly causally
    // Precompute daily/bar signed Rank IC for each component
    const compIcs: Float64Array[] = spec.components.map(() => new Float64Array(T).fill(NaN));
    const xs: number[] = [];
    const ys: number[] = [];
    const icSampleStep = Math.max(1, B); // daily sample for speed on 4H
    for (let k = 0; k < K; k++) {
      const zMat = compZ[k];
      const icArr = compIcs[k];
      for (let t = 0; t < T; t += icSampleStep) {
        xs.length = 0;
        ys.length = 0;
        const zr = zMat[t];
        const fr = causalFwdTotalLong[t];
        for (let s = 0; s < S; s++) {
          const zv = zr[s];
          const fv = fr[s];
          if (zv !== null && fv !== null && Number.isFinite(zv) && Number.isFinite(fv)) {
            xs.push(zv);
            ys.push(fv);
          }
        }
        if (xs.length >= 12) {
          const r = computeSpearman(xs, ys);
          if (r !== null) icArr[t] = r;
        }
      }
    }

    let curW = spec.components.map(() => 1 / K);
    const eqW = 1 / K;
    for (let t = 0; t < T; t++) {
      if (t >= winBars + embargoBars && (t - winBars) % stepBars === 0) {
        const endIncl = t - embargoBars - 1;
        const startIncl = Math.max(0, endIncl - winBars + 1);
        const rawScores = new Array<number>(K).fill(0);
        for (let k = 0; k < K; k++) {
          const arr = compIcs[k];
          const vals: number[] = [];
          for (let j = startIncl; j <= endIncl; j += icSampleStep) {
            if (Number.isFinite(arr[j])) vals.push(arr[j]);
          }
          if (vals.length >= 20) {
            const m = mean(vals);
            const sd = sampleStd(vals);
            const icir = sd > 1e-6 ? m / sd : 0;
            // Non-negative clipped ICIR (never shorting a positive-declared alpha arbitrarily)
            rawScores[k] = Math.max(0, icir);
          }
        }
        const sumRaw = rawScores.reduce((a, b) => a + b, 0);
        if (sumRaw > 1e-6) {
          // 50% shrinkage toward equal weight for stability
          curW = rawScores.map(r => 0.5 * (r / sumRaw) + 0.5 * eqW);
        } else {
          curW = spec.components.map(() => eqW);
        }
      }
      dynamicWeights[t] = curW;
    }
  }

  for (let t = 0; t < T; t++) {
    const eligRow = computed.eligibility[t];
    const wVec = dynamicWeights ? dynamicWeights[t] : spec.components.map(c => c.weight);

    if (spec.scheme === 'LOWDIN_ORTHO') {
      // Gather eligible assets that have all K components present
      const validSyms: number[] = [];
      const matRows: number[][] = [];
      for (let s = 0; s < S; s++) {
        if (!eligRow[s]) continue;
        const row: number[] = [];
        let ok = true;
        for (let k = 0; k < K; k++) {
          const zv = compZ[k][t][s];
          if (zv === null || !Number.isFinite(zv)) {
            ok = false;
            break;
          }
          row.push(zv);
        }
        if (ok) {
          validSyms.push(s);
          matRows.push(row);
        }
      }
      if (validSyms.length >= Math.max(10, K + 3)) {
        const ortho = symmetricOrthogonalize(matRows);
        const wSum = wVec.reduce((a, b) => a + Math.abs(b), 0) || 1;
        for (let i = 0; i < validSyms.length; i++) {
          const s = validSyms[i];
          let sc = 0;
          for (let k = 0; k < K; k++) sc += (wVec[k] / wSum) * ortho[i][k];
          scores[t][s] = Number.isFinite(sc) ? sc : null;
        }
      }
      continue;
    }

    const totalTargetW = wVec.reduce((a, b) => a + Math.abs(b), 0) || 1;
    for (let s = 0; s < S; s++) {
      if (!eligRow[s]) continue;
      let acc = 0;
      let covW = 0;
      for (let k = 0; k < K; k++) {
        const zv = compZ[k][t][s];
        if (zv !== null && Number.isFinite(zv)) {
          acc += wVec[k] * zv;
          covW += Math.abs(wVec[k]);
        }
      }
      if (covW < totalTargetW * 0.6) continue;
      let composite = acc / covW;

      if (f08Z && spec.f08PenaltyScale && spec.f08PenaltyScale > 0) {
        const zRisk = f08Z[t][s];
        if (zRisk !== null && zRisk > 0) {
          const pen = spec.f08PenaltyScale * zRisk;
          riskPenalties[t][s] = pen;
          composite -= pen;
        }
      }
      if (Number.isFinite(composite)) scores[t][s] = composite;
    }
  }

  const latestWeights: Record<string, number> = {};
  const lastW = dynamicWeights && T > 0 ? dynamicWeights[T - 1] : spec.components.map(c => c.weight);
  spec.components.forEach((c, idx) => {
    latestWeights[c.factorId] = Number((lastW[idx] ?? c.weight).toFixed(4));
  });

  return {
    modelId: spec.modelId,
    spec,
    symbols: panel.symbols,
    timestamps: panel.timestamps,
    scores,
    riskPenalties,
    latestWeights,
  };
}

export interface MultiFactorModelEvalResult {
  modelId: string;
  name: string;
  family: MultiFactorModelSpec['family'];
  scheme: FusionScheme;
  description: string;
  usesCuratedStaticSector: boolean;
  interval: ArchiveInterval;
  horizonBars: number;
  horizonDays: number;
  validPeriods: number;
  nonOverlappingPeriodsPerPhase: number;
  signedRankIcMean: number | null;
  hacTStat: number | null;
  hacPValue: number | null;
  bhFdrQValue: number | null;
  nonOverlappingIcirAnn: number | null;
  priceSpreadBps: number | null;
  fundingSpreadBps: number | null;
  grossEconomicSpreadBps: number | null;
  netEconomicSpreadBps: number | null;
  meanTurnover: number | null;
  positivePhaseShare: number | null;
  phaseNetMinBps: number | null;
  phaseNetMaxBps: number | null;
  quintileBucketsBps: Array<number | null>;
  quantileMonotonicity: number | null;
  deltaVsOrig8fNetBps: number | null;
  deltaVsDualCoreNetBps: number | null;
  exploratoryNetBps: number | null;
  internalOosNetBps: number | null;
  latestWeights: Record<string, number>;
  verdict: 'OUTPERFORMS_BASELINE' | 'POSITIVE_NET_EXPLORATORY' | 'NEGATIVE_NET_FAIL' | 'INSUFFICIENT_DATA';
}

export interface MultiFactorFusionStudyReport {
  schemaVersion: 'sigforge.multifactor_fusion_study.v1';
  engineVersion: string;
  generatedAtUtc: string;
  elapsedMs: number;
  runtimeMode: 'STANDALONE_NODE_EXPLORATORY';
  authoritativeKernelAttached: false;
  productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY';
  archiveRootSha256: string;
  pitStatus: string;
  prospectiveHoldoutLockUtc: string;
  results1d: MultiFactorModelEvalResult[];
  results4h: MultiFactorModelEvalResult[];
  bestModel1d: string | null;
  bestModel4h: string | null;
  ablationSummary: string;
}

function roundOrNull(v: number | null | undefined, digits = 6): number | null {
  if (v === null || v === undefined || !Number.isFinite(v)) return null;
  const f = 10 ** digits;
  return Math.round(v * f) / f;
}

function evaluateCompositeScores(
  modelPanel: ComputedMultiFactorPanel,
  panel: UnbalancedPanel,
  horizonBars: number,
  minN: number,
  costBpsRoundTrip: number,
  oosStartMs: number,
): Omit<MultiFactorModelEvalResult, 'bhFdrQValue' | 'deltaVsOrig8fNetBps' | 'deltaVsDualCoreNetBps' | 'verdict'> {
  const fwd = computeTradableForwardReturnsAndFunding(panel, horizonBars);
  const T = panel.timestamps.length;
  const S = panel.symbols.length;
  const B = panel.barsPerDay;
  const step = Math.max(1, horizonBars);
  const periodsPerYear = (365 * B) / step;

  const overlappingIcs: number[] = [];
  const barValid = new Uint8Array(T);
  const barRic = new Float64Array(T);
  const barPriceBps = new Float64Array(T);
  const barFundBps = new Float64Array(T);
  const barLongSyms: Array<Int16Array | null> = new Array(T).fill(null);
  const barShortSyms: Array<Int16Array | null> = new Array(T).fill(null);
  let firstValidT = T;

  const items: Array<{ s: number; f: number; pRet: number; fSum: number; tot: number }> = [];
  const fVec: number[] = [];
  const rVec: number[] = [];

  for (let t = 0; t < T; t++) {
    items.length = 0;
    const sRow = modelPanel.scores[t];
    const pRow = fwd.priceRet[t];
    const fnRow = fwd.fundingSum[t];
    const totRow = fwd.totalLongRet[t];
    for (let s = 0; s < S; s++) {
      const sv = sRow[s];
      const pr = pRow[s];
      const fn = fnRow[s];
      const tot = totRow[s];
      if (sv !== null && pr !== null && fn !== null && tot !== null && Number.isFinite(sv) && Number.isFinite(tot)) {
        items.push({ s, f: sv, pRet: pr, fSum: fn, tot });
      }
    }
    const n = items.length;
    if (n < minN) continue;
    items.sort((a, b) => a.f - b.f);
    fVec.length = n;
    rVec.length = n;
    for (let i = 0; i < n; i++) {
      fVec[i] = items[i].f;
      rVec[i] = items[i].tot;
    }
    const ric = computeSpearman(fVec, rVec);
    if (ric === null) continue;
    if (firstValidT === T) firstValidT = t;
    overlappingIcs.push(ric);

    const qSize = Math.max(1, Math.floor(n / 5));
    let lP = 0;
    let lF = 0;
    let sP = 0;
    let sF = 0;
    const lSyms = new Int16Array(qSize);
    const sSyms = new Int16Array(qSize);
    for (let i = 0; i < qSize; i++) {
      const top = items[n - qSize + i];
      const bot = items[i];
      lP += top.pRet;
      lF += top.fSum;
      lSyms[i] = top.s;
      sP += bot.pRet;
      sF += bot.fSum;
      sSyms[i] = bot.s;
    }
    barValid[t] = 1;
    barRic[t] = ric;
    barPriceBps[t] = 0.5 * (lP / qSize - sP / qSize) * 10_000;
    barFundBps[t] = 0.5 * (sF / qSize - lF / qSize) * 10_000;
    barLongSyms[t] = lSyms;
    barShortSyms[t] = sSyms;
  }

  const phasePrice: number[] = [];
  const phaseFund: number[] = [];
  const phaseGross: number[] = [];
  const phaseNet: number[] = [];
  const phaseTurn: number[] = [];
  const phaseIcir: number[] = [];
  const phaseCounts: number[] = [];
  const qSums = [0, 0, 0, 0, 0];
  const qCnts = [0, 0, 0, 0, 0];
  const trainNet: number[] = [];
  const oosNet: number[] = [];

  const prevW = new Float64Array(S);
  const curW = new Float64Array(S);
  const touchedPrev: number[] = [];
  const touchedCur: number[] = [];

  for (let p = 0; p < step; p++) {
    prevW.fill(0);
    touchedPrev.length = 0;
    let hasPrev = false;
    const pIcs: number[] = [];
    let sP = 0;
    let sF = 0;
    let sG = 0;
    let sN = 0;
    let sT = 0;

    for (let t = firstValidT + p; t < T; t += step) {
      if (!barValid[t]) continue;
      const lSyms = barLongSyms[t]!;
      const sSyms = barShortSyms[t]!;
      const qSize = lSyms.length;
      const wL = 0.5 / qSize;
      const wS = -0.5 / qSize;
      touchedCur.length = 0;
      for (let i = 0; i < qSize; i++) {
        curW[lSyms[i]] = wL;
        touchedCur.push(lSyms[i]);
        curW[sSyms[i]] = wS;
        touchedCur.push(sSyms[i]);
      }
      let turn = 1.0;
      if (hasPrev) {
        let l1 = 0;
        for (let i = 0; i < touchedCur.length; i++) l1 += Math.abs(curW[touchedCur[i]] - prevW[touchedCur[i]]);
        for (let i = 0; i < touchedPrev.length; i++) {
          if (curW[touchedPrev[i]] === 0) l1 += Math.abs(prevW[touchedPrev[i]]);
        }
        turn = 0.5 * l1;
      }
      for (let i = 0; i < touchedPrev.length; i++) prevW[touchedPrev[i]] = 0;
      touchedPrev.length = 0;
      for (let i = 0; i < touchedCur.length; i++) {
        prevW[touchedCur[i]] = curW[touchedCur[i]];
        curW[touchedCur[i]] = 0;
        touchedPrev.push(touchedCur[i]);
      }
      hasPrev = true;

      const gross = barPriceBps[t] + barFundBps[t];
      const net = gross - turn * costBpsRoundTrip;
      pIcs.push(barRic[t]);
      sP += barPriceBps[t];
      sF += barFundBps[t];
      sG += gross;
      sN += net;
      sT += turn;

      if (p === 0) {
        if (panel.timestamps[t] < oosStartMs) trainNet.push(net);
        else oosNet.push(net);

        items.length = 0;
        const sRow = modelPanel.scores[t];
        const totRow = fwd.totalLongRet[t];
        for (let s = 0; s < S; s++) {
          const sv = sRow[s];
          const tot = totRow[s];
          if (sv !== null && tot !== null && Number.isFinite(sv) && Number.isFinite(tot)) {
            items.push({ s, f: sv, pRet: 0, fSum: 0, tot });
          }
        }
        items.sort((a, b) => a.f - b.f);
        const n = items.length;
        for (let q = 0; q < 5; q++) {
          const lo = q === 0 ? 0 : Math.floor((q * n) / 5);
          const hi = q === 4 ? n : Math.floor(((q + 1) * n) / 5);
          let sumQ = 0;
          for (let i = lo; i < hi; i++) sumQ += items[i].tot;
          if (hi > lo) {
            qSums[q] += (sumQ / (hi - lo)) * 10_000;
            qCnts[q]++;
          }
        }
      }
    }

    const cnt = pIcs.length;
    if (cnt > 0) {
      phaseCounts.push(cnt);
      phasePrice.push(sP / cnt);
      phaseFund.push(sF / cnt);
      phaseGross.push(sG / cnt);
      phaseNet.push(sN / cnt);
      phaseTurn.push(sT / cnt);
      if (cnt >= 3) {
        const sd = sampleStd(pIcs);
        if (sd > 1e-9) phaseIcir.push((mean(pIcs) / sd) * Math.sqrt(periodsPerYear));
      }
    }
  }

  const neweyLag = Math.max(horizonBars, Math.floor(4 * Math.pow(Math.max(1, overlappingIcs.length) / 100, 2 / 9)));
  const hac = overlappingIcs.length >= 10 ? computeNeweyWestHac(overlappingIcs, neweyLag) : null;
  const hacT = hac && Number.isFinite(hac.hacTStat) ? hac.hacTStat : null;
  const hacP = hacT !== null ? Math.max(0, Math.min(1, 2 * (1 - normalCdf(Math.abs(hacT))))) : null;
  const qBuckets = qSums.map((s, i) => (qCnts[i] > 0 ? roundOrNull(s / qCnts[i], 2) : null));
  const mono = qBuckets.every(v => v !== null) ? roundOrNull(computeSpearman([1, 2, 3, 4, 5], qBuckets as number[]), 4) : null;

  return {
    modelId: modelPanel.modelId,
    name: modelPanel.spec.name,
    family: modelPanel.spec.family,
    scheme: modelPanel.spec.scheme,
    description: modelPanel.spec.description,
    usesCuratedStaticSector: modelPanel.spec.usesCuratedStaticSector,
    interval: panel.interval,
    horizonBars,
    horizonDays: Number((horizonBars / B).toFixed(2)),
    validPeriods: overlappingIcs.length,
    nonOverlappingPeriodsPerPhase: phaseCounts.length > 0 ? Math.round(mean(phaseCounts)) : 0,
    signedRankIcMean: overlappingIcs.length > 0 ? roundOrNull(mean(overlappingIcs), 5) : null,
    hacTStat: roundOrNull(hacT, 3),
    hacPValue: roundOrNull(hacP, 6),
    nonOverlappingIcirAnn: phaseIcir.length > 0 ? roundOrNull(mean(phaseIcir), 3) : null,
    priceSpreadBps: phasePrice.length > 0 ? roundOrNull(mean(phasePrice), 2) : null,
    fundingSpreadBps: phaseFund.length > 0 ? roundOrNull(mean(phaseFund), 2) : null,
    grossEconomicSpreadBps: phaseGross.length > 0 ? roundOrNull(mean(phaseGross), 2) : null,
    netEconomicSpreadBps: phaseNet.length > 0 ? roundOrNull(mean(phaseNet), 2) : null,
    meanTurnover: phaseTurn.length > 0 ? roundOrNull(mean(phaseTurn), 4) : null,
    positivePhaseShare:
      phaseNet.length > 0 ? roundOrNull(phaseNet.filter(v => v > 0).length / phaseNet.length, 3) : null,
    phaseNetMinBps: phaseNet.length > 0 ? roundOrNull(Math.min(...phaseNet), 2) : null,
    phaseNetMaxBps: phaseNet.length > 0 ? roundOrNull(Math.max(...phaseNet), 2) : null,
    quintileBucketsBps: qBuckets,
    quantileMonotonicity: mono,
    exploratoryNetBps: trainNet.length > 0 ? roundOrNull(mean(trainNet), 2) : null,
    internalOosNetBps: oosNet.length > 0 ? roundOrNull(mean(oosNet), 2) : null,
    latestWeights: modelPanel.latestWeights,
  };
}

/**
 * Run M2 Multi-Factor Fusion & Ablation Study across all 15 models on real 1D and 4H archives.
 */
export function runMultiFactorFusionStudy(options?: {
  archiveStore?: HistoricalArchiveStore;
  intervals?: ArchiveInterval[];
  persistArtifact?: boolean;
  recordInExperimentRegistry?: boolean;
  artifactsDir?: string;
}): MultiFactorFusionStudyReport {
  const t0 = performance.now();
  const store = options?.archiveStore ?? defaultHistoricalArchiveStore;
  const contract = loadFactorResearchContract();
  const intervals = options?.intervals ?? ['1d', '4h'];
  const minN = contract.marketAndExecutionAlignment.minCrossSectionSize;
  const costBps = contract.marketAndExecutionAlignment.annualization.roundTripCostBpsReference;
  const oosStartMs = Date.parse(
    contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.internalTemporalOosStartUtc,
  );

  const evalInterval = (interval: ArchiveInterval): MultiFactorModelEvalResult[] => {
    const panel = store.loadUnbalancedPanel(interval);
    const allFactorIds = contract.factorCatalog.map(f => f.id);
    const cacheKey = `${interval}:${panel.archiveRootSha256}:${allFactorIds.join(',')}`;
    const computed = computeFactorPanel(panel, { factorIds: allFactorIds, cacheKey });
    const horizonBars = contract.marketAndExecutionAlignment.primaryHorizonByTimeframe[interval] ?? (interval === '1d' ? 7 : 18);
    const fwd = computeTradableForwardReturnsAndFunding(panel, horizonBars);

    const rawList = MF_MODEL_CATALOG.map(spec => {
      const mp = computeMultiFactorModelPanel(spec, computed, panel, fwd.totalLongRet, horizonBars);
      return evaluateCompositeScores(mp, panel, horizonBars, minN, costBps, oosStartMs);
    });

    const qVals = benjaminiHochbergQValues(rawList.map(r => r.hacPValue));
    const orig8Net = rawList.find(r => r.modelId === 'ORIG_8F_APPROX')?.netEconomicSpreadBps ?? null;
    const dualNet = rawList.find(r => r.modelId === 'DUAL_FLOW_CROWD')?.netEconomicSpreadBps ?? null;

    return rawList.map((r, i) => {
      const q = qVals[i];
      const deltaOrig = orig8Net !== null && r.netEconomicSpreadBps !== null ? roundOrNull(r.netEconomicSpreadBps - orig8Net, 2) : null;
      const deltaDual = dualNet !== null && r.netEconomicSpreadBps !== null ? roundOrNull(r.netEconomicSpreadBps - dualNet, 2) : null;
      let verdict: MultiFactorModelEvalResult['verdict'] = 'NEGATIVE_NET_FAIL';
      if (r.validPeriods < 60) verdict = 'INSUFFICIENT_DATA';
      else if (
        (r.netEconomicSpreadBps ?? -1) > 0 &&
        (r.hacTStat ?? 0) >= 2.0 &&
        (q ?? 1) <= 0.1 &&
        (r.positivePhaseShare ?? 0) >= 0.7 &&
        (deltaDual ?? -1) >= 0
      ) {
        verdict = 'OUTPERFORMS_BASELINE';
      } else if ((r.netEconomicSpreadBps ?? -1) > 0) {
        verdict = 'POSITIVE_NET_EXPLORATORY';
      }
      return {
        ...r,
        bhFdrQValue: q,
        deltaVsOrig8fNetBps: deltaOrig,
        deltaVsDualCoreNetBps: deltaDual,
        verdict,
      };
    });
  };

  const results1d = intervals.includes('1d') ? evalInterval('1d') : [];
  const results4h = intervals.includes('4h') ? evalInterval('4h') : [];

  const pickBest = (list: MultiFactorModelEvalResult[]): string | null => {
    const valid = list.filter(x => x.netEconomicSpreadBps !== null && x.validPeriods >= 60);
    if (valid.length === 0) return null;
    valid.sort((a, b) => (b.netEconomicSpreadBps ?? -999) - (a.netEconomicSpreadBps ?? -999));
    return valid[0].modelId;
  };

  const best1d = pickBest(results1d);
  const best4h = pickBest(results4h);
  const manifest = store.loadManifest();
  const elapsedMs = Number((performance.now() - t0).toFixed(1));

  const orig1d = results1d.find(r => r.modelId === 'ORIG_8F_APPROX');
  const dual1d = results1d.find(r => r.modelId === 'DUAL_FLOW_CROWD');
  const best1dRec = results1d.find(r => r.modelId === best1d);

  const report: MultiFactorFusionStudyReport = {
    schemaVersion: 'sigforge.multifactor_fusion_study.v1',
    engineVersion: MULTIFACTOR_FUSION_VERSION,
    generatedAtUtc: new Date().toISOString(),
    elapsedMs,
    runtimeMode: 'STANDALONE_NODE_EXPLORATORY',
    authoritativeKernelAttached: false,
    productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY',
    archiveRootSha256: manifest?.rootSha256 ?? '',
    pitStatus: manifest?.readiness.researchReadyStatus ?? 'PARTIAL_PIT',
    prospectiveHoldoutLockUtc: contract.dataUsageAndHoldoutGovernance.prospectiveHoldoutLockStartUtc,
    results1d,
    results4h,
    bestModel1d: best1d,
    bestModel4h: best4h,
    ablationSummary: `1D (7d hold, funding-inclusive @ 24bps RT): ORIG_8F_APPROX net=${orig1d?.netEconomicSpreadBps ?? '--'} bps vs DUAL_FLOW_CROWD net=${dual1d?.netEconomicSpreadBps ?? '--'} bps vs Best (${best1d ?? '--'}) net=${best1dRec?.netEconomicSpreadBps ?? '--'} bps.`,
  };

  if (options?.persistArtifact !== false) {
    const outDir = path.resolve(options?.artifactsDir ?? DEFAULT_RESEARCH_ARTIFACTS_DIR);
    fs.mkdirSync(outDir, { recursive: true });
    const outPath = path.join(outDir, 'm2_fusion_study.latest.json');
    const tmp = `${outPath}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(report, null, 2), 'utf-8');
    fs.renameSync(tmp, outPath);
  }

  if (options?.recordInExperimentRegistry !== false) {
    const hash = crypto
      .createHash('sha256')
      .update(JSON.stringify({ best1d, best4h, n1: results1d.length, n4: results4h.length }))
      .digest('hex');
    defaultExperimentRegistry.recordArchiveExperiment({
      runId: hash.slice(0, 16),
      sessionId: 'm2-multifactor-fusion',
      specId: 'CS-MF-CRYPTO-M2-FUSION-SUITE',
      specName: 'Multi-Factor Fusion & Ablation',
      specHash: hash.slice(0, 16),
      timeframe: '1d+4h',
      symbols: [],
      outcome: 'SUCCEEDED',
      failureReason: null,
      dataFingerprintSha256: report.archiveRootSha256,
      artifactPath: options?.persistArtifact !== false ? 'data_runs/research_factors/m2_fusion_study.latest.json' : undefined,
      barCount: null,
      trialsEvaluatedInRun: results1d.length + results4h.length,
      engineVersion: MULTIFACTOR_FUSION_VERSION,
      costModelVersion: 'round_trip_' + costBps + 'bps_plus_settled_funding',
    });
  }

  return report;
}

export function loadPersistedMultiFactorFusionStudy(
  artifactsDir = DEFAULT_RESEARCH_ARTIFACTS_DIR,
): MultiFactorFusionStudyReport | null {
  const safeBase = path.resolve(artifactsDir);
  const filePath = path.resolve(safeBase, 'm2_fusion_study.latest.json');
  if (!filePath.startsWith(safeBase + path.sep) || !fs.existsSync(filePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf-8')) as MultiFactorFusionStudyReport;
  } catch {
    return null;
  }
}

// ── Live Cross-Sectional Multi-Factor Screener & Market Regime Telemetry ───────────────────────

export interface LiveTickerOverlay {
  symbol: string;
  price: number;
  change24hPct: number;
  quoteVolume24hUsdt: number;
  fundingRate: number | null;
}

export interface LiveScreenerRow {
  symbol: string;
  sector: string;
  sectorPitStatus: PitTaxonomyStatus;
  rank: number;
  rankDelta7d: number | null;
  percentile: number;
  compositeScore: number;
  signalBucket: 'LONG_CANDIDATE' | 'NEUTRAL' | 'SHORT_CANDIDATE';
  riskPenalty: number;
  e05LiquidityGatePassed: boolean;
  adv14Usdt: number | null;
  closedBarClose: number | null;
  livePrice: number | null;
  liveChange24hPct: number | null;
  liveFundingRateBps: number | null;
  contributions: AssetFactorContribution[];
  scoreHistory14d: Array<{ ts: string; score: number | null; rank: number | null }>;
}

export interface SectorBreadthItem {
  sector: string;
  count: number;
  meanCompositeScore: number;
  breadthAbove20dEmaPct: number;
  meanFundingBps: number | null;
  topSymbol: string;
  pitTaxonomyStatus: 'CURATED_STATIC_TAXONOMY_PARTIAL_PIT';
}

export interface LiveMultiFactorScreenerResponse {
  schemaVersion: 'sigforge.live_multifactor_screener.v1';
  runtimeMode: 'STANDALONE_NODE_EXPLORATORY';
  authoritativeKernelAttached: false;
  productionAuthority: 'FORBIDDEN_OBSERVATION_ONLY';
  dataFreshnessSeparation: {
    factorScoreSource: 'LAST_CLOSED_BAR';
    factorScoreBarCloseUtc: string | null;
    liveOverlaySource: 'UNCLOSED_OBSERVATION_ONLY';
    liveOverlayUpdatedUtc: string | null;
    holdoutIsolationNotice: string;
  };
  coverage: {
    scoredContracts: number;
    eligibleContracts: number;
    archivedContracts: number;
    totalMarketContracts: number;
    coverageNote: string;
  };
  activeModel: MultiFactorModelSpec;
  availableModels: Array<{
    modelId: string;
    name: string;
    family: MultiFactorModelSpec['family'];
    scheme: FusionScheme;
    usesCuratedStaticSector: boolean;
  }>;
  latestWeights: Record<string, number>;
  regimeSummary: {
    btcRegime: 'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL';
    crossSectionDispersion: number | null;
    flowBreadthPositivePct: number | null;
    crowdingMeanFunding7dBps: number | null;
    crowdingExtremeSharePct: number | null;
    volStressSharePct: number | null;
    trendBreadthAbove20dPct: number | null;
    longCandidatesCount: number;
    shortCandidatesCount: number;
  };
  sectorBreadth: SectorBreadthItem[];
  rows: LiveScreenerRow[];
  runtimeBoundary: {
    activeMode: 'HISTORICAL_RESEARCH_REPLAY' | 'LIVE_MARKET_OBSERVATION';
    availableModes: ['HISTORICAL_RESEARCH_REPLAY', 'LIVE_MARKET_OBSERVATION', 'LOCKED_HOLDOUT'];
    holdoutLockDateUtc: '2026-12-01T00:00:00Z';
    holdoutLockStatus: 'LOCKED_UNTOUCHED';
    holdoutFirewallActive: true;
    liveFeedbackIntoResearchForbidden: true;
    modeDescription: string;
  };
}

const screenerCache = new Map<string, { expiresAt: number; payload: LiveMultiFactorScreenerResponse }>();

export function clearLiveScreenerCache(): void {
  screenerCache.clear();
}

/**
 * Build the real cross-sectional multi-factor screener & regime view.
 * Uses cached computed 1D factor panel (never re-runs 4y study on refresh!) and strictly separates
 * HISTORICAL_RESEARCH_REPLAY (< 2026-12-01 frozen archive), LIVE_MARKET_OBSERVATION (unclosed live overlay),
 * and LOCKED_HOLDOUT (>= 2026-12-01 untouched).
 */
export function computeLiveMultiFactorScreener(options?: {
  modelId?: string;
  mode?: 'HISTORICAL_RESEARCH_REPLAY' | 'LIVE_MARKET_OBSERVATION';
  liveTickers?: LiveTickerOverlay[];
  totalMarketContracts?: number;
  archiveStore?: HistoricalArchiveStore;
}): LiveMultiFactorScreenerResponse {
  const modelId = options?.modelId ?? 'CRYPTO_NATIVE_RISK_MGD';
  const spec = getMultiFactorModelSpec(modelId) ?? getMultiFactorModelSpec('CRYPTO_NATIVE_RISK_MGD')!;
  const requestedMode = options?.mode ?? 'LIVE_MARKET_OBSERVATION';
  const activeMode: 'HISTORICAL_RESEARCH_REPLAY' | 'LIVE_MARKET_OBSERVATION' =
    requestedMode === 'HISTORICAL_RESEARCH_REPLAY' ? 'HISTORICAL_RESEARCH_REPLAY' : 'LIVE_MARKET_OBSERVATION';
  const effectiveLiveTickers = activeMode === 'LIVE_MARKET_OBSERVATION' ? (options?.liveTickers ?? []) : [];
  const hasLive = effectiveLiveTickers.length > 0;
  const cacheKey = `${spec.modelId}:${activeMode}:${hasLive ? 'live' : 'offline'}:${options?.totalMarketContracts ?? 0}`;
  const cached = screenerCache.get(cacheKey);
  if (cached && cached.expiresAt > Date.now()) return cached.payload;

  const store = options?.archiveStore ?? defaultHistoricalArchiveStore;
  const contract = loadFactorResearchContract();
  const panel = store.loadUnbalancedPanel('1d');
  const allFactorIds = contract.factorCatalog.map(f => f.id);
  const panelCacheKey = `1d:${panel.archiveRootSha256}:${allFactorIds.join(',')}`;
  const computed = computeFactorPanel(panel, { factorIds: allFactorIds, cacheKey: panelCacheKey });

  const T = panel.timestamps.length;
  const S = panel.symbols.length;
  const lastT = T - 1;

  // Only pass forward matrix if causal ICIR model requested
  const fwdForIcir =
    spec.scheme === 'CAUSAL_ICIR_SHRINKAGE'
      ? computeTradableForwardReturnsAndFunding(panel, 7).totalLongRet
      : undefined;
  const mp = computeMultiFactorModelPanel(spec, computed, panel, fwdForIcir, 7);

  const liveMap = new Map<string, LiveTickerOverlay>();
  for (const lt of effectiveLiveTickers) {
    liveMap.set(lt.symbol.toUpperCase(), lt);
  }

  // Compute ranks for last 14 bars for score evolution + 7d rank delta
  const histLen = Math.min(14, T);
  const histStart = T - histLen;
  const ranksByBar: Array<Map<number, number>> = [];
  for (let t = histStart; t < T; t++) {
    const scoredBar: Array<{ s: number; score: number }> = [];
    for (let s = 0; s < S; s++) {
      const sc = mp.scores[t][s];
      if (sc !== null && Number.isFinite(sc)) scoredBar.push({ s, score: sc });
    }
    scoredBar.sort((a, b) => b.score - a.score);
    const rMap = new Map<number, number>();
    scoredBar.forEach((x, idx) => rMap.set(x.s, idx + 1));
    ranksByBar.push(rMap);
  }
  const rank7dMap = ranksByBar[Math.max(0, ranksByBar.length - 8)] ?? new Map<number, number>();

  // Precompute cross-sectional Z-scores at lastT for per-asset waterfall contributions
  const compZLast = spec.components.map(c => {
    const rawRow = computed.values[c.factorId]?.[lastT] ?? new Array<number | null>(S).fill(null);
    const zRow = robustCrossSectionalZScore(rawRow);
    return { comp: c, rawRow, zRow };
  });
  const f08ZLast =
    spec.f08PenaltyScale && spec.f08PenaltyScale > 0 && computed.values.F08_VOL_STABILITY_RISK
      ? robustCrossSectionalZScore(computed.values.F08_VOL_STABILITY_RISK[lastT])
      : null;

  // Compute 20d EMA trend status at lastT for breadth & sector rotation
  const aboveEma20 = new Array<boolean | null>(S).fill(null);
  const adv14BySym = new Array<number | null>(S).fill(null);
  const alpha20 = 2 / 21;
  for (let s = 0; s < S; s++) {
    const bars = panel.barsBySymbol[panel.symbols[s]];
    let ema: number | null = null;
    const startEma = Math.max(0, lastT - 60);
    for (let t = startEma; t <= lastT; t++) {
      const c = bars[t]?.close;
      if (c && c > 0) ema = ema === null ? c : alpha20 * c + (1 - alpha20) * ema;
    }
    const lastC = bars[lastT]?.close;
    if (lastC && ema) aboveEma20[s] = lastC > ema;

    const qvs: number[] = [];
    for (let t = Math.max(0, lastT - 13); t <= lastT; t++) {
      const q = bars[t]?.quoteVolume;
      if (q && q > 0) qvs.push(q);
    }
    if (qvs.length >= 5) adv14BySym[s] = median(qvs);
  }

  const scoredIndices: Array<{ s: number; score: number }> = [];
  for (let s = 0; s < S; s++) {
    const sc = mp.scores[lastT][s];
    if (sc !== null && Number.isFinite(sc)) scoredIndices.push({ s, score: sc });
  }
  scoredIndices.sort((a, b) => b.score - a.score);
  const totalScored = scoredIndices.length;
  const qCut = Math.max(1, Math.floor(totalScored / 5));

  const rows: LiveScreenerRow[] = scoredIndices.map(({ s, score }, idx) => {
    const sym = panel.symbols[s];
    const rank = idx + 1;
    const prevRank = rank7dMap.get(s) ?? null;
    const rankDelta7d = prevRank !== null ? prevRank - rank : null; // positive = moved up in rank
    const percentile = totalScored > 1 ? Number((((totalScored - rank) / (totalScored - 1)) * 100).toFixed(1)) : 50;
    const signalBucket: LiveScreenerRow['signalBucket'] =
      idx < qCut ? 'LONG_CANDIDATE' : idx >= totalScored - qCut ? 'SHORT_CANDIDATE' : 'NEUTRAL';

    // Exact waterfall contributions
    const activeWeights = spec.components.map(c => mp.latestWeights[c.factorId] ?? c.weight);
    let covW = 0;
    for (let k = 0; k < spec.components.length; k++) {
      const zv = compZLast[k].zRow[s];
      if (zv !== null && Number.isFinite(zv)) covW += Math.abs(activeWeights[k]);
    }
    const normDenom = covW > 1e-9 ? covW : 1;

    const contributions: AssetFactorContribution[] = compZLast.map(({ comp, rawRow, zRow }, k) => {
      const rawV = rawRow[s];
      const rawZ = zRow[s];
      const signedZ = rawZ !== null ? rawZ * comp.sign : null;
      const effW = rawZ !== null ? activeWeights[k] / normDenom : 0;
      const contrib = signedZ !== null ? effW * signedZ : 0;
      return {
        factorId: comp.factorId,
        sign: comp.sign,
        role: comp.role,
        rawValue: roundOrNull(rawV, 5),
        zScore: roundOrNull(signedZ, 3),
        effectiveWeight: Number(effW.toFixed(4)),
        contribution: Number(contrib.toFixed(4)),
      };
    });

    const riskPenalty = Number((mp.riskPenalties[lastT][s] ?? 0).toFixed(4));
    if (f08ZLast && spec.f08PenaltyScale && riskPenalty > 0) {
      contributions.push({
        factorId: 'F08_VOL_STABILITY_RISK',
        sign: -1,
        role: 'RISK_PENALTY',
        rawValue: roundOrNull(computed.values.F08_VOL_STABILITY_RISK?.[lastT]?.[s] ?? null, 5),
        zScore: roundOrNull(f08ZLast[s], 3),
        effectiveWeight: spec.f08PenaltyScale,
        contribution: -riskPenalty,
      });
    }

    const scoreHistory14d = [];
    for (let i = 0; i < histLen; i++) {
      const bt = histStart + i;
      scoreHistory14d.push({
        ts: new Date(panel.timestamps[bt]).toISOString().slice(0, 10),
        score: roundOrNull(mp.scores[bt][s], 4),
        rank: ranksByBar[i]?.get(s) ?? null,
      });
    }

    const live = liveMap.get(sym);
    const closedClose = panel.barsBySymbol[sym][lastT]?.close ?? null;
    const secInfo = panel.sectorBySymbol[sym];

    return {
      symbol: sym,
      sector: secInfo?.sector ?? 'UNCLASSIFIED',
      sectorPitStatus: 'CURATED_STATIC_TAXONOMY_PARTIAL_PIT',
      rank,
      rankDelta7d,
      percentile,
      compositeScore: Number(score.toFixed(4)),
      signalBucket,
      riskPenalty,
      e05LiquidityGatePassed: Boolean(computed.eligibility[lastT][s]),
      adv14Usdt: adv14BySym[s] !== null ? Math.round(adv14BySym[s]!) : null,
      closedBarClose: closedClose,
      livePrice: live?.price ?? null,
      liveChange24hPct: live ? Number(live.change24hPct.toFixed(2)) : null,
      liveFundingRateBps: live?.fundingRate != null ? Number((live.fundingRate * 10_000).toFixed(2)) : null,
      contributions,
      scoreHistory14d,
    };
  });

  // Sector breadth & rotation summary
  const secAcc = new Map<string, { scores: number[]; above: number; totalTrend: number; fundBps: number[]; topSym: string; topScore: number }>();
  for (const row of rows) {
    const sIdx = panel.symbols.indexOf(row.symbol);
    const entry = secAcc.get(row.sector) ?? {
      scores: [],
      above: 0,
      totalTrend: 0,
      fundBps: [],
      topSym: row.symbol,
      topScore: -Infinity,
    };
    entry.scores.push(row.compositeScore);
    if (sIdx >= 0 && aboveEma20[sIdx] !== null) {
      entry.totalTrend++;
      if (aboveEma20[sIdx]) entry.above++;
    }
    const f7 = computed.values.E02_FUNDING_CROWDING?.[lastT]?.[sIdx];
    if (f7 !== null && f7 !== undefined && Number.isFinite(f7)) entry.fundBps.push(f7 * 10_000);
    if (row.compositeScore > entry.topScore) {
      entry.topScore = row.compositeScore;
      entry.topSym = row.symbol;
    }
    secAcc.set(row.sector, entry);
  }

  const sectorBreadth: SectorBreadthItem[] = Array.from(secAcc.entries())
    .filter(([, v]) => v.scores.length >= 2)
    .map(([sector, v]) => ({
      sector,
      count: v.scores.length,
      meanCompositeScore: Number(mean(v.scores).toFixed(4)),
      breadthAbove20dEmaPct: v.totalTrend > 0 ? Number(((v.above / v.totalTrend) * 100).toFixed(1)) : 0,
      meanFundingBps: v.fundBps.length > 0 ? Number(mean(v.fundBps).toFixed(2)) : null,
      topSymbol: v.topSym,
      pitTaxonomyStatus: 'CURATED_STATIC_TAXONOMY_PARTIAL_PIT' as const,
    }))
    .sort((a, b) => b.meanCompositeScore - a.meanCompositeScore);

  // Market Regime Summary (real closed-bar cross-sectional factor diagnostics)
  const regimes = computeCausalMarketRegimes(panel);
  const btcRegime = regimes[lastT] ?? 'LOW_VOL';
  const allScores = rows.map(r => r.compositeScore);
  const e01Vals = computed.values.E01_BAR_CVD_FLOW?.[lastT]?.filter((v): v is number => v !== null && Number.isFinite(v)) ?? [];
  const e02Vals = computed.values.E02_FUNDING_CROWDING?.[lastT]?.filter((v): v is number => v !== null && Number.isFinite(v)) ?? [];
  const f08Vals = computed.values.F08_VOL_STABILITY_RISK?.[lastT]?.filter((v): v is number => v !== null && Number.isFinite(v)) ?? [];
  const trendValid = aboveEma20.filter((v): v is boolean => v !== null);

  const payload: LiveMultiFactorScreenerResponse = {
    schemaVersion: 'sigforge.live_multifactor_screener.v1',
    runtimeMode: 'STANDALONE_NODE_EXPLORATORY',
    authoritativeKernelAttached: false,
    productionAuthority: 'FORBIDDEN_OBSERVATION_ONLY',
    dataFreshnessSeparation: {
      factorScoreSource: 'LAST_CLOSED_BAR',
      factorScoreBarCloseUtc: lastT >= 0 ? new Date(panel.closeTimes[lastT]).toISOString() : null,
      liveOverlaySource: 'UNCLOSED_OBSERVATION_ONLY',
      liveOverlayUpdatedUtc: hasLive ? new Date().toISOString() : null,
      holdoutIsolationNotice:
        'Factor rankings are computed on the latest closed archive bar (< 2026-12-01 lock); live Binance prices/funding are displayed strictly as unclosed market observation overlays and NEVER feed back into historical model selection or Holdout.',
    },
    coverage: {
      scoredContracts: totalScored,
      eligibleContracts: computed.eligibleCounts[lastT] ?? 0,
      archivedContracts: panel.symbols.length,
      totalMarketContracts: Math.max(options?.totalMarketContracts ?? 0, panel.symbols.length),
      coverageNote: `Scored ${totalScored} eligible contracts out of ${panel.symbols.length} archived USD-M contracts (${options?.totalMarketContracts ?? panel.symbols.length} total live market contracts).`,
    },
    activeModel: spec,
    availableModels: MF_MODEL_CATALOG.map(m => ({
      modelId: m.modelId,
      name: m.name,
      family: m.family,
      scheme: m.scheme,
      usesCuratedStaticSector: m.usesCuratedStaticSector,
    })),
    latestWeights: mp.latestWeights,
    regimeSummary: {
      btcRegime,
      crossSectionDispersion: allScores.length >= 3 ? roundOrNull(sampleStd(allScores), 4) : null,
      flowBreadthPositivePct:
        e01Vals.length > 0 ? Number(((e01Vals.filter(v => v > 0).length / e01Vals.length) * 100).toFixed(1)) : null,
      crowdingMeanFunding7dBps: e02Vals.length > 0 ? Number((mean(e02Vals) * 10_000).toFixed(2)) : null,
      crowdingExtremeSharePct:
        e02Vals.length > 0
          ? Number(((e02Vals.filter(v => Math.abs(v) > 0.005).length / e02Vals.length) * 100).toFixed(1))
          : null,
      volStressSharePct:
        f08Vals.length > 0
          ? Number(((f08Vals.filter(v => v > 1.0).length / f08Vals.length) * 100).toFixed(1))
          : null,
      trendBreadthAbove20dPct:
        trendValid.length > 0
          ? Number(((trendValid.filter(Boolean).length / trendValid.length) * 100).toFixed(1))
          : null,
      longCandidatesCount: rows.filter(r => r.signalBucket === 'LONG_CANDIDATE').length,
      shortCandidatesCount: rows.filter(r => r.signalBucket === 'SHORT_CANDIDATE').length,
    },
    sectorBreadth,
    rows,
    runtimeBoundary: {
      activeMode,
      availableModes: ['HISTORICAL_RESEARCH_REPLAY', 'LIVE_MARKET_OBSERVATION', 'LOCKED_HOLDOUT'],
      holdoutLockDateUtc: '2026-12-01T00:00:00Z',
      holdoutLockStatus: 'LOCKED_UNTOUCHED',
      holdoutFirewallActive: true,
      liveFeedbackIntoResearchForbidden: true,
      modeDescription:
        activeMode === 'HISTORICAL_RESEARCH_REPLAY'
          ? 'Pure frozen archive replay (< 2026-12-01 lock): live unclosed market overlay suppressed for deterministic historical audit.'
          : 'Live Binance observation overlay displayed strictly alongside archived LAST_CLOSED_BAR factor ranks; one-way Holdout firewall forbids feeding live data into historical model selection or confirmatory Holdout.',
    },
  };

  screenerCache.set(cacheKey, { expiresAt: Date.now() + 30_000, payload });
  return payload;
}
