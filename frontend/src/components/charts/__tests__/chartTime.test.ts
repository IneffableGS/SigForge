import { describe, it, expect } from 'vitest';
import { TickMarkType, type UTCTimestamp } from 'lightweight-charts';
import { formatLocalCrosshairTime, formatLocalTickMark } from '../chartTime';

// 2026-10-21T23:30:15Z: the local date/hour differ from UTC in most non-UTC zones.
const T = 1792625415 as UTCTimestamp;
const D = new Date(T * 1000);
const localHm = D.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

describe('chart time labels use local time (same family as the readout)', () => {
  it('crosshair: local M/D HH:mm', () => {
    expect(formatLocalCrosshairTime(T)).toBe(`${D.getMonth() + 1}/${D.getDate()} ${localHm}`);
  });

  it('tick marks: local year / month / day / time', () => {
    expect(formatLocalTickMark(T, TickMarkType.Year)).toBe(String(D.getFullYear()));
    expect(formatLocalTickMark(T, TickMarkType.Month)).toBe(`${D.getFullYear()}/${D.getMonth() + 1}`);
    expect(formatLocalTickMark(T, TickMarkType.DayOfMonth)).toBe(`${D.getMonth() + 1}/${D.getDate()}`);
    expect(formatLocalTickMark(T, TickMarkType.Time)).toBe(localHm);
    expect(formatLocalTickMark(T, TickMarkType.TimeWithSeconds)).toBe(
      D.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
    );
  });
});
