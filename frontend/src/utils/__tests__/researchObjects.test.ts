import { describe, expect, it } from 'vitest';

import {
  cumulative,
  directional,
  decisionKind,
  decisionTone,
  entryStatusTone,
  factorHref,
  factorUseHref,
  isoDay,
  isoMinute,
  linkedObjectHref,
  num,
  pct,
  shortHash,
  signClass,
  signed,
  strategyHref,
  summaryMean,
  usdtCompact,
} from '../researchObjects';
import { parseRoute } from '../routes';

describe('formatters', () => {
  it('show a missing value as "--", never as zero', () => {
    for (const f of [num, signed, pct, usdtCompact]) {
      expect(f(null)).toBe('--');
      expect(f(undefined)).toBe('--');
      expect(f(Number.NaN)).toBe('--');
    }
    expect(shortHash(null)).toBe('--');
    expect(isoDay(null)).toBe('--');
    expect(isoMinute(undefined)).toBe('--');
  });

  it('format real values', () => {
    expect(num(0.0251, 3)).toBe('0.025');
    expect(signed(18.33)).toBe('+18.3');
    expect(signed(-67.68)).toBe('-67.7');
    expect(signed(0)).toBe('0.0');
    expect(pct(0.003236)).toBe('+0.32%');
    expect(pct(-0.0013)).toBe('-0.13%');
    expect(usdtCompact(16_426_660)).toBe('16.4 M');
    expect(usdtCompact(650_000)).toBe('650 K');
    expect(shortHash('254f0c51fad74e0ed1a4')).toBe('254f0c51fad7…');
    expect(isoDay('2026-11-08T02:00:02.565823+00:00')).toBe('2026-11-08');
    expect(isoMinute('2026-11-08T02:00:02.565823+00:00')).toBe('2026-11-08 02:00');
  });

  it('colour a figure by its sign only', () => {
    expect(signClass(1)).toBe('text-up');
    expect(signClass(-1)).toBe('text-down');
    expect(signClass(0)).toBe('');
    expect(signClass(null)).toBe('');
  });
});

describe('directional', () => {
  it('reads a rank IC in the declared direction and keeps a missing value missing', () => {
    expect(directional(-0.097, 'short')).toBeCloseTo(0.097);
    expect(directional(-7.29, 'short')).toBeCloseTo(7.29);
    expect(directional(-0.022, 'long')).toBe(-0.022);
    expect(directional(null, 'short')).toBeNull();
    expect(directional(undefined, 'long')).toBeNull();
  });
});

describe('cumulative', () => {
  it('keeps a gap as a gap and carries the sum past it', () => {
    expect(cumulative([1, null, 2, undefined, -4])).toEqual([1, null, 3, null, -1]);
    expect(cumulative([])).toEqual([]);
  });
});

describe('decisionKind', () => {
  it('reads the code a script recorded, with or without a sentence after it', () => {
    expect(decisionKind('ENTER_TIER0')).toBe('entered');
    expect(decisionKind('NOT_ENTERED')).toBe('notEntered');
    expect(decisionKind('ADOPT S1X-SHORT-BR2')).toBe('adopted');
    expect(decisionKind('NONE_ADOPTED: the weekly rebalance stays the only exit')).toBe('notAdopted');
    expect(decisionKind('KEEP S1X-SHORT-BR2 as the forward test; the models are reported, not used')).toBe('kept');
    expect(decisionKind('SOMETHING_ELSE')).toBe('other');
    expect(decisionKind(null)).toBeNull();
    expect(decisionKind('')).toBeNull();
  });

  it('is green only for an entry or an adoption', () => {
    expect(decisionTone('entered')).toBe('up');
    expect(decisionTone('adopted')).toBe('up');
    expect(decisionTone('notEntered')).toBe('down');
    for (const k of ['notAdopted', 'kept', 'other', null] as const) expect(decisionTone(k)).toBe('neutral');
  });
});

describe('entryStatusTone', () => {
  it('never shows a screened or library entry as a pass', () => {
    expect(entryStatusTone('IN_LIBRARY')).toBe('neutral');
    expect(entryStatusTone('SCREENED')).toBe('neutral');
    expect(entryStatusTone('PENDING_PREREGISTRATION')).toBe('tide');
    expect(entryStatusTone('PREREGISTERED')).toBe('up');
    expect(entryStatusTone('LAPSED')).toBe('warn');
    expect(entryStatusTone(undefined)).toBe('neutral');
  });
});

describe('summaryMean', () => {
  it('takes the weekly mean whichever unit the script wrote', () => {
    expect(summaryMean({ mean_weekly: 0.003 })).toBe(0.003);
    expect(summaryMean({ mean_weekly_usdt: 0.42, mean_weekly_return: 0.0035 })).toBe(0.0035);
    expect(summaryMean({ mean_net: 0.079 })).toBe(0.079);
    expect(summaryMean({ weeks: 190 })).toBeNull();
    expect(summaryMean(null)).toBeNull();
  });
});

describe('object links', () => {
  it('land on the sub-page with the object selected', () => {
    expect(parseRoute(factorHref('LOWVOL-28D-1W'))).toEqual({ tab: 'research', sub: 'factors', item: 'LOWVOL-28D-1W' });
    expect(parseRoute(strategyHref('S1DX-GBM+BR2'))).toEqual({ tab: 'models', sub: 'backtests', item: 'S1DX-GBM+BR2' });
  });

  it('resolves all quantified object types across research and models workbenches', () => {
    expect(linkedObjectHref('factor_entry', 'LOWVOL-28D-1W')).toBe('#/research/factors/LOWVOL-28D-1W');
    expect(linkedObjectHref('strategy', 'S1X-SHORT-BR2')).toBe('#/models/backtests/S1X-SHORT-BR2');
    expect(linkedObjectHref('factor_proposal', 'FP-2026-001')).toBe('#/research/discovery');
    expect(linkedObjectHref('mining_run', 'MR-2026-001')).toBe('#/research/discovery');
    expect(linkedObjectHref('strategy_spec', 'SP-2026-001')).toBe('#/models/backtests');
    expect(linkedObjectHref('intraday_spec', 'IS-2026-001')).toBe('#/models/backtests');
    expect(linkedObjectHref('model_experiment', 'MX-2026-001')).toBe('#/research/experiments');
    expect(linkedObjectHref('unit', 'UNIT-001')).toBe('#/research/validation');
    expect(linkedObjectHref('unknown_type', 'X-1')).toBeNull();
    expect(linkedObjectHref('strategy', null)).toBeNull();
  });

  it('routes factor library usage badges according to ID prefix', () => {
    expect(factorUseHref('MX-2026-001')).toBe('#/research/experiments');
    expect(factorUseHref('SP-2026-001')).toBe('#/models/backtests');
    expect(factorUseHref('IS-2026-001')).toBe('#/models/backtests');
    expect(factorUseHref('S1X-SHORT-BR2')).toBe('#/models/backtests/S1X-SHORT-BR2');
  });
});
