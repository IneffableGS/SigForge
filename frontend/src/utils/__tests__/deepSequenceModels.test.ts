import { describe, it, expect } from 'vitest';
import {
  buildDeepSequenceBody,
  canCheckSequence,
  canProposeSequence,
  emptyDeepSequenceDraft,
} from '../deepSequenceModels';

describe('deepSequenceModels helpers', () => {
  it('validates dates, symbol, and submitter cleanly', () => {
    const d = emptyDeepSequenceDraft('alice');
    expect(canCheckSequence(d)).toBe(false);

    d.name = 'ETH GRU 15m';
    d.symbol = 'ethusdt';
    d.start = '2026-10-01';
    d.end = '2026-11-10';
    expect(canCheckSequence(d)).toBe(true);
    expect(canProposeSequence(d)).toBe(true);

    d.submitted_by = '';
    expect(canCheckSequence(d)).toBe(true);
    expect(canProposeSequence(d)).toBe(true);
    expect(buildDeepSequenceBody(d, false).submitted_by).toBe('owner');

    d.end = '2026-10-01';
    expect(canCheckSequence(d)).toBe(false);
  });

  it('normalizes symbol casing and builds dry_run payload', () => {
    const d = emptyDeepSequenceDraft('bob');
    d.name = 'SOL TCN 1h';
    d.symbol = ' solusdt ';
    d.timeframe_minutes = 60;
    d.start = '2026-09-20';
    d.end = '2026-11-10';
    d.architecture = 'tcn';
    d.seed = '77.4';

    const body = buildDeepSequenceBody(d, true);
    expect(body.symbol).toBe('SOLUSDT');
    expect(body.timeframe_minutes).toBe(60);
    expect(body.architecture).toBe('tcn');
    expect(body.seed).toBe(77);
    expect(body.hypothesis_id).toBeNull();
    expect(body.dry_run).toBe(true);
  });
});
