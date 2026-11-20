// Deep sequence modeling workbench types and pure form builders (/api/research/deep-sequences*).
import type { IntradaySymbolCoverage } from './intradaySpecs';
import type { RunView } from './runRecords';

export type SequenceArch = 'gru' | 'lstm' | 'tcn';

export interface DeepSequenceSpec {
  protocol: string;
  engine: string;
  symbol: string;
  timeframe_minutes: number;
  bar_source: string;
  start: string;
  end: string;
  architecture: SequenceArch | string;
  seq_len: number;
  horizon_bars: number;
  hidden_dim: number;
  num_layers: number;
  n_folds: number;
  epochs: number;
  dropout: number;
  lr: number;
  seed: number;
}

export interface DeepSequenceForm {
  engine: string;
  protocol: string;
  symbols: IntradaySymbolCoverage[];
  architectures: string[];
  timeframes: number[];
  seq_lengths: number[];
  horizons: number[];
  hidden_dims: number[];
  num_layers: number[];
  n_folds: number[];
  epochs: number[];
  dropouts: number[];
  learning_rates: number[];
  max_seed: number;
  features: string[];
  cost_bps_per_side: number;
}

export interface DeepSequenceSummary {
  architecture?: string;
  symbol?: string;
  timeframe_minutes?: number;
  oos_bars?: number;
  oos_steps?: number;
  n_folds?: number;
  rank_ic?: number | null;
  hit_rate?: number;
  sharpe_annualized?: number;
  total_return_pct?: number;
  total_return_2x_pct?: number;
  max_drawdown_pct?: number;
  final_train_loss?: number | null;
}

export interface DeepSequenceFold {
  fold: number;
  train_samples: number;
  test_samples: number;
  test_start: string;
  test_end: string;
  rank_ic: number | null;
  hit_rate: number;
  net_return_1x_pct: number;
  net_return_2x_pct: number;
  final_train_loss: number | null;
}

export interface DeepSequenceDraft {
  name: string;
  symbol: string;
  timeframe_minutes: number;
  start: string;
  end: string;
  architecture: SequenceArch;
  seq_len: number;
  horizon_bars: number;
  hidden_dim: number;
  num_layers: number;
  n_folds: number;
  epochs: number;
  dropout: number;
  lr: number;
  seed: string;
  hypothesis_id: string;
  submitted_by: string;
}

export type DeepSequenceView = RunView<DeepSequenceSpec, DeepSequenceForm>;

export function emptyDeepSequenceDraft(submittedBy = ''): DeepSequenceDraft {
  return {
    name: '',
    symbol: '',
    timeframe_minutes: 15,
    start: '',
    end: '',
    architecture: 'gru',
    seq_len: 32,
    horizon_bars: 3,
    hidden_dim: 64,
    num_layers: 1,
    n_folds: 4,
    epochs: 15,
    dropout: 0.2,
    lr: 0.001,
    seed: '42',
    hypothesis_id: '',
    submitted_by: submittedBy,
  };
}

export function buildDeepSequenceBody(d: DeepSequenceDraft, dryRun: boolean) {
  const seedNum = Number(d.seed);
  return {
    name: d.name.trim(),
    symbol: d.symbol.trim().toUpperCase(),
    timeframe_minutes: d.timeframe_minutes,
    start: d.start,
    end: d.end,
    architecture: d.architecture,
    seq_len: d.seq_len,
    horizon_bars: d.horizon_bars,
    hidden_dim: d.hidden_dim,
    num_layers: d.num_layers,
    n_folds: d.n_folds,
    epochs: d.epochs,
    dropout: d.dropout,
    lr: d.lr,
    seed: Number.isFinite(seedNum) ? Math.max(0, Math.round(seedNum)) : 42,
    hypothesis_id: d.hypothesis_id || null,
    submitted_by: d.submitted_by.trim(),
    dry_run: dryRun,
  };
}

export function canCheckSequence(d: DeepSequenceDraft): boolean {
  if (!d.name.trim() || !d.symbol.trim() || !d.start || !d.end) return false;
  return d.start < d.end;
}

export function canProposeSequence(d: DeepSequenceDraft): boolean {
  return canCheckSequence(d) && !!d.submitted_by.trim();
}
