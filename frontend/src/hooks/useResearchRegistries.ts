import { useEffect, useState } from 'react';
import { apiFetch } from '../utils/api';

/** A two-stage holdout result as recorded under docs/research (GET /api/research/confirmatory-tests). */
export interface HoldoutResult {
  stage: string | null;
  verdict: string | null;
  n_periods: number | null;
  period_hours: number | null;
  net_mean_bps: number | null;
  net_ci_low_bps: number | null;
  net_ci_high_bps: number | null;
  stressed_net_mean_bps: number | null;
  sharpe_annualized: number | null;
  p_value: number | null;
  criteria: Record<string, string> | null;
  family_id: string | null;
  evaluated_at: string | null;
  lock: string | null;
  segments: [string, string][] | null;
  result_ref: string;
}

/** One entry of docs/registries/confirmatory_tests.json: a pre-registered unit's single evaluation. */
export interface ConfirmatoryTest {
  unit_id: string;
  evaluated: string | null;
  cells: number | null;
  verdict: string | null;
  evidence_ref: string | null;
  count_basis: string | null;
  holdout: HoldoutResult | null;
}

/** One entry of docs/registries/data_usage.json: a data window research has already used. */
export interface DataUsageEntry {
  id: string;
  family: string;
  symbols: string[] | 'all';
  start: string | null;
  end: string | null;
  used_by: string | null;
  evidence_ref: string | null;
}

/** One data integrity record from GET /api/research/dataset-records, summarized as recorded. */
export interface DatasetRecord {
  dataset: string;
  record: string;
  started_utc?: string | null;
  finished_utc?: string | null;
  steps?: ({ step: string } & Record<string, string | number | boolean | null>)[];
  summary?: Record<string, string | number | boolean | null>;
  databases: { file: string; bytes: number }[];
  error?: string;
}

export interface Registry<T> {
  items: T[];
  source: string | null;
  detail: string | null;
}

export interface ResearchRegistries {
  tests: Registry<ConfirmatoryTest> & { notCounted: { unit_id: string; reason: string }[] };
  usage: Registry<DataUsageEntry>;
  datasets: Registry<DatasetRecord>;
}

const empty = <T,>(): Registry<T> => ({ items: [], source: null, detail: null });

// Literal paths at each apiFetch call: the frontend/backend route contract test reads them.
async function readJson(request: Promise<Response>): Promise<any | null> {
  try {
    const res = await request;
    return res.ok ? await res.json() : { source: `HTTP ${res.status}` };
  } catch {
    return null;
  }
}

/**
 * The current research programme's records: confirmatory tests (with two-stage holdout results), data
 * usage and the research datasets' data integrity records. Read once per mount; never seeded, empty until the backend answers.
 */
export function useResearchRegistries(): ResearchRegistries {
  const [registries, setRegistries] = useState<ResearchRegistries>({
    tests: { ...empty<ConfirmatoryTest>(), notCounted: [] },
    usage: empty<DataUsageEntry>(),
    datasets: empty<DatasetRecord>(),
  });
  useEffect(() => {
    let alive = true;
    Promise.all([
      readJson(apiFetch('/api/research/confirmatory-tests')),
      readJson(apiFetch('/api/research/data-usage')),
      readJson(apiFetch('/api/research/dataset-records')),
    ]).then(([tests, usage, datasets]) => {
      if (!alive) return;
      setRegistries({
        tests: {
          items: Array.isArray(tests?.tests) ? tests.tests : [],
          notCounted: Array.isArray(tests?.not_counted) ? tests.not_counted : [],
          source: tests?.source ?? null,
          detail: tests?.detail ?? null,
        },
        usage: {
          items: Array.isArray(usage?.entries) ? usage.entries : [],
          source: usage?.source ?? null,
          detail: usage?.detail ?? null,
        },
        datasets: {
          items: Array.isArray(datasets?.records) ? datasets.records : [],
          source: datasets?.source ?? null,
          detail: datasets?.detail ?? null,
        },
      });
    });
    return () => {
      alive = false;
    };
  }, []);
  return registries;
}
