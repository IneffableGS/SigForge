// Local-time labels for the lightweight-charts time axis and crosshair, in the same
// formatting family as the CandleChart readout (toLocaleTimeString / `M/D`).
// lightweight-charts formats times as UTC by default; the series data stays UTC seconds.
import { TickMarkType, type Time } from 'lightweight-charts';

function toDate(time: Time): Date {
  if (typeof time === 'number') return new Date(time * 1000);
  if (typeof time === 'string') return new Date(time);
  return new Date(time.year, time.month - 1, time.day);
}

const monthDay = (d: Date) => `${d.getMonth() + 1}/${d.getDate()}`;
const hhmm = (d: Date) => d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const hhmmss = (d: Date) => d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });

/** Crosshair label (localization.timeFormatter): local `M/D HH:mm`. */
export function formatLocalCrosshairTime(time: Time): string {
  const d = toDate(time);
  return `${monthDay(d)} ${hhmm(d)}`;
}

/** Axis tick label (timeScale.tickMarkFormatter) in local time. */
export function formatLocalTickMark(time: Time, tickMarkType: TickMarkType): string {
  const d = toDate(time);
  switch (tickMarkType) {
    case TickMarkType.Year:
      return String(d.getFullYear());
    case TickMarkType.Month:
      return `${d.getFullYear()}/${d.getMonth() + 1}`;
    case TickMarkType.DayOfMonth:
      return monthDay(d);
    case TickMarkType.TimeWithSeconds:
      return hhmmss(d);
    case TickMarkType.Time:
    default:
      return hhmm(d);
  }
}
