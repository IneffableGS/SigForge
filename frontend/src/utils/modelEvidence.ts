import { isNum } from './math';

/** One configured forecast model as the running app reports it (GET /api/models `models[]`). */
export interface RegistryModel {
  modelId: string;
  registered: boolean;
  /** registry_report status: ok / registered / disabled / not_registered / missing_artifact / deprecated. */
  status: string | null;
  hint: string | null;
  artifactCount: number | null;
  /** ensemble / research_only; null when not registered. */
  role: 'ensemble' | 'research_only' | null;
  /** null = the engine does not gate direction (or not registered). */
  directionQualified: boolean | null;
  weight: number | null;
  frozen: boolean;
}

export interface ModelRegistry {
  models: RegistryModel[];
  configured: string[];
  registered: string[];
  /** The engine gates the fused direction to these models; null = no gating. */
  directionQualified: string[] | null;
  minModels: number | null;
  freezeRecord: string | null;
  freezeDeadline: string | null;
  source: string | null;
  detail: string | null;
}

const num = (v: unknown): number | null => (isNum(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
const strList = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []);

export function parseRegistry(body: any): ModelRegistry {
  const models: RegistryModel[] = (Array.isArray(body?.models) ? body.models : [])
    .filter((m: any) => typeof m?.model_id === 'string')
    .map((m: any) => ({
      modelId: m.model_id,
      registered: m.registered === true,
      status: str(m.status),
      hint: str(m.hint),
      artifactCount: num(m.artifact_count),
      role: m.role === 'ensemble' || m.role === 'research_only' ? m.role : null,
      directionQualified: typeof m.direction_qualified === 'boolean' ? m.direction_qualified : null,
      weight: num(m.weight),
      frozen: m.frozen === true,
    }));
  const ensemble = body?.ensemble && typeof body.ensemble === 'object' ? body.ensemble : null;
  return {
    models,
    configured: strList(body?.configured),
    registered: strList(body?.registered),
    directionQualified: ensemble && Array.isArray(ensemble.direction_qualified) ? strList(ensemble.direction_qualified) : null,
    minModels: num(ensemble?.min_models),
    freezeRecord: str(body?.freeze?.record),
    freezeDeadline: str(body?.freeze?.deadline),
    source: str(body?.source),
    detail: str(body?.detail),
  };
}

/** One walk-forward result row of the direction model (verbatim from the report). */
export interface DirectionRow {
  symbol: string;
  horizon: number | null;
  featureSet: string | null;
  oosPoints: number | null;
  firstOosMs: number | null;
  lastOosMs: number | null;
  accuracy: number | null;
  accuracyCi: [number, number] | null;
  bestBaseline: string | null;
  bestBaselineAccuracy: number | null;
  brierModel: number | null;
  brierClimatology: number | null;
  brierCalibrated: number | null;
  mcnemarP: number | null;
}

export interface DirectionReport {
  id: string;
  path: string | null;
  generatedAt: string | null;
  params: Record<string, unknown>;
  datasets: Record<string, { bars: number | null; firstMs: number | null; lastMs: number | null }>;
  rows: DirectionRow[];
}

const BASELINE_FIELD: Record<string, string> = {
  always_up: 'always_up_accuracy',
  momentum: 'momentum_accuracy',
  majority: 'majority_accuracy',
};

export function parseDirectionReports(raw: unknown): DirectionReport[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((r: any) => typeof r?.id === 'string')
    .map((r: any) => {
      const datasets: DirectionReport['datasets'] = {};
      for (const [sym, d] of Object.entries(r.datasets && typeof r.datasets === 'object' ? r.datasets : {})) {
        const ds = d as any;
        datasets[sym] = { bars: num(ds?.bars), firstMs: num(ds?.first_ms), lastMs: num(ds?.last_ms) };
      }
      const rows: DirectionRow[] = (Array.isArray(r.results) ? r.results : []).map((x: any) => {
        const ci = Array.isArray(x?.model_accuracy_wilson95) && x.model_accuracy_wilson95.length === 2 && x.model_accuracy_wilson95.every(isNum)
          ? ([x.model_accuracy_wilson95[0], x.model_accuracy_wilson95[1]] as [number, number])
          : null;
        const best = str(x?.best_baseline);
        return {
          symbol: String(x?.symbol ?? '--'),
          horizon: num(x?.horizon),
          featureSet: str(x?.feature_set),
          oosPoints: num(x?.oos_points),
          firstOosMs: num(x?.first_oos_ms),
          lastOosMs: num(x?.last_oos_ms),
          accuracy: num(x?.model_accuracy),
          accuracyCi: ci,
          bestBaseline: best,
          bestBaselineAccuracy: best && BASELINE_FIELD[best] ? num(x?.[BASELINE_FIELD[best]]) : null,
          brierModel: num(x?.brier_model_raw),
          brierClimatology: num(x?.brier_climatology),
          brierCalibrated: num(x?.brier_prequential_calibrated),
          mcnemarP: num(x?.mcnemar_p_two_sided),
        };
      });
      return {
        id: r.id,
        path: str(r.path),
        generatedAt: str(r.generated_at),
        params: r.params && typeof r.params === 'object' ? r.params : {},
        datasets,
        rows,
      };
    });
}

/**
 * Skill against climatology (always forecasting the base rate): the model's Brier must be lower.
 * null when either score is missing: unknown is never counted as skill.
 */
export function beatsClimatology(row: DirectionRow): boolean | null {
  return row.brierModel === null || row.brierClimatology === null ? null : row.brierModel < row.brierClimatology;
}

export function skillCount(rows: DirectionRow[]): { beats: number; known: number; total: number } {
  const verdicts = rows.map(beatsClimatology);
  return {
    beats: verdicts.filter(v => v === true).length,
    known: verdicts.filter(v => v !== null).length,
    total: rows.length,
  };
}

/** One analysis latency run (GET /api/models/evaluations `latency[].runs[]`). */
export interface LatencyRun {
  file: string;
  run: number | null;
  rc: number | null;
  wallS: number | null;
  l2S: number | null;
  modelHealth: string | null;
}

export function parseLatency(raw: unknown): LatencyRun[] {
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((f: any) =>
    (Array.isArray(f?.runs) ? f.runs : []).map((r: any) => ({
      file: String(f?.id ?? '--'),
      run: num(r?.run),
      rc: num(r?.rc),
      wallS: num(r?.wall_s),
      l2S: num(r?.l2_s),
      modelHealth: str(r?.model_health),
    })),
  );
}

/** epoch ms -> YYYY-MM-DD (UTC); null stays null. */
export const utcDay = (ms: number | null): string | null => (ms === null ? null : new Date(ms).toISOString().slice(0, 10));
