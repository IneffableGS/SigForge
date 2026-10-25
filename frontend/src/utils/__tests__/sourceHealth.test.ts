import { describe, it, expect } from 'vitest';
import { formatAge, formatMs, normaliseStatus, sortRows, statusClass, type SourceHealthRow } from '../sourceHealth';

const row = (source_id: string, status: string, category = 'market'): SourceHealthRow => ({
  source_id,
  name: source_id,
  category,
  status: status as SourceHealthRow['status'],
  reason: null,
});

describe('sourceHealth', () => {
  it('maps unexpected statuses to UNKNOWN, never OK', () => {
    expect(normaliseStatus('OK')).toBe('OK');
    expect(normaliseStatus('PASS')).toBe('UNKNOWN');
    expect(normaliseStatus(undefined)).toBe('UNKNOWN');
    expect(statusClass('UNKNOWN')).toBe(statusClass('NOT_PROBED'));
  });

  it('formats latency and missing values', () => {
    expect(formatMs(null)).toBe('--');
    expect(formatMs(612.4)).toBe('612 ms');
    expect(formatMs(2497.3)).toBe('2.5 s');
  });

  it('formats probe age', () => {
    const now = new Date('2026-10-25T08:00:00Z');
    expect(formatAge(null, now)).toBe('--');
    expect(formatAge('2026-10-25T07:59:30Z', now)).toBe('30s ago');
    expect(formatAge('2026-10-25T07:30:00Z', now)).toBe('30m ago');
    expect(formatAge('2026-10-25T02:00:00Z', now)).toBe('6h ago');
  });

  it('sorts failing sources first', () => {
    const sorted = sortRows([row('a', 'OK'), row('b', 'NOT_PROBED'), row('c', 'DOWN'), row('d', 'DEGRADED')]);
    expect(sorted.map(r => r.source_id)).toEqual(['c', 'd', 'a', 'b']);
  });
});
