import { describe, expect, it } from 'vitest';
import { beatsClimatology, parseDirectionReports, parseLatency, parseRegistry, skillCount, utcDay } from '../modelEvidence';

// Shapes of the real GET /api/models and GET /api/models/evaluations bodies (2026-11-10).
const REGISTRY = {
  configured: ['heuristic', 'structural', 'ml-direction', 'kronos-small'],
  registered: ['heuristic', 'kronos-small', 'structural'],
  models: [
    { model_id: 'heuristic', configured: true, registered: true, status: 'registered', hint: null, role: 'ensemble', direction_qualified: null, weight: null, frozen: false },
    { model_id: 'ml-direction', configured: true, registered: false, status: 'not_registered', hint: null, artifact_count: 6, role: null, direction_qualified: null, weight: null, frozen: true },
    { model_id: 'kronos-small', configured: true, registered: true, status: 'registered', role: 'research_only', direction_qualified: false, weight: 0.25, frozen: true },
  ],
  ensemble: { registered: ['heuristic', 'kronos-small', 'structural'], research_only: ['kronos-small'], direction_qualified: ['heuristic'], weights: {}, min_models: 1 },
  freeze: { record: 'docs/governance/2026-11-05-evidence-freeze-decision.md', deadline: '2027-01-31' },
  source: 'forecast-engine:runtime',
};

const REPORT = {
  id: 'l2_eval_20261026_calibrated',
  path: 'research/l2_eval_20261026_calibrated',
  generated_at: '2026-10-25T20:20:04+00:00',
  params: { days: 365, backend: 'lightgbm', feature_set: 'ohlcv', calibrate: false, interval: '1h' },
  datasets: { 'BTC/USDT': { bars: 8759, first_ms: 1761426000000, last_ms: 1792954800000 } },
  results: [
    {
      symbol: 'BTC/USDT', horizon: 6, feature_set: 'ohlcv', oos_points: 333, first_oos_ms: 1764201600000, last_oos_ms: 1792954800000,
      model_accuracy: 0.4985, model_accuracy_wilson95: [0.445, 0.552], always_up_accuracy: 0.51, momentum_accuracy: 0.5,
      majority_accuracy: 0.52, best_baseline: 'majority', brier_model_raw: 0.2639, brier_climatology: 0.2485,
      brier_prequential_calibrated: 0.2479, mcnemar_p_two_sided: 0.124,
    },
    { symbol: 'ETH/USDT', horizon: 6, brier_model_raw: 0.24, brier_climatology: 0.25, best_baseline: 'momentum', momentum_accuracy: 0.53 },
    { symbol: 'ETH/USDT', horizon: 12, brier_model_raw: null, brier_climatology: 0.25 },
  ],
};

describe('parseRegistry', () => {
  it('keeps the runtime roles and the freeze status verbatim', () => {
    const r = parseRegistry(REGISTRY);
    expect(r.configured).toHaveLength(4);
    expect(r.registered).toEqual(['heuristic', 'kronos-small', 'structural']);
    expect(r.directionQualified).toEqual(['heuristic']);
    expect(r.models.find(m => m.modelId === 'ml-direction')).toMatchObject({ registered: false, role: null, frozen: true, artifactCount: 6 });
    expect(r.models.find(m => m.modelId === 'kronos-small')).toMatchObject({ role: 'research_only', directionQualified: false, weight: 0.25 });
    expect(r.freezeDeadline).toBe('2027-01-31');
  });

  it('reads an engine without direction gating as null, and garbage as empty', () => {
    expect(parseRegistry({ ...REGISTRY, ensemble: { direction_qualified: null } }).directionQualified).toBeNull();
    expect(parseRegistry(null)).toMatchObject({ models: [], configured: [], registered: [], directionQualified: null });
  });
});

describe('direction reports', () => {
  const [report] = parseDirectionReports([REPORT]);

  it('copies each walk-forward row and the best baseline accuracy it names', () => {
    expect(report.rows[0]).toMatchObject({ accuracy: 0.4985, accuracyCi: [0.445, 0.552], bestBaseline: 'majority', bestBaselineAccuracy: 0.52, brierModel: 0.2639, mcnemarP: 0.124 });
    expect(report.rows[1].bestBaselineAccuracy).toBe(0.53);
    expect(report.datasets['BTC/USDT']).toEqual({ bars: 8759, firstMs: 1761426000000, lastMs: 1792954800000 });
  });

  it('counts skill only where both Brier scores exist', () => {
    expect(report.rows.map(beatsClimatology)).toEqual([false, true, null]);
    expect(skillCount(report.rows)).toEqual({ beats: 1, known: 2, total: 3 });
  });
});

describe('latency', () => {
  it('flattens the runs of every baseline file', () => {
    const runs = parseLatency([{ id: 'latency_baseline', runs: [{ run: 1, rc: 0, wall_s: 291.6, l2_s: 88, model_health: 'heuristic=ok' }, { run: 2, rc: 1, wall_s: 59.9, l2_s: null }] }]);
    expect(runs).toEqual([
      { file: 'latency_baseline', run: 1, rc: 0, wallS: 291.6, l2S: 88, modelHealth: 'heuristic=ok' },
      { file: 'latency_baseline', run: 2, rc: 1, wallS: 59.9, l2S: null, modelHealth: null },
    ]);
  });
});

it('formats UTC days', () => {
  expect(utcDay(1764201600000)).toBe('2025-11-27');
  expect(utcDay(null)).toBeNull();
});
