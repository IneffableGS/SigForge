import React, { useEffect, useState } from 'react';
import { useI18n } from '../../i18n';
import { Tag, type TagTone } from '../ui/Tag';

export type DataFeedState =
  | 'LIVE'
  | 'REPLAY'
  | 'SIMULATION'
  | 'STALE'
  | 'IDLE'
  | 'UNAVAILABLE'
  | 'FROZEN'
  | 'RESYNCING'
  | 'DEGRADED';

const STATE_TONE: Record<DataFeedState, TagTone> = {
  LIVE: 'up',
  REPLAY: 'tide',
  SIMULATION: 'sim',
  STALE: 'warn',
  RESYNCING: 'warn',
  DEGRADED: 'down',
  IDLE: 'neutral',
  UNAVAILABLE: 'warn',
  FROZEN: 'down',
};

export const VizStatusTag: React.FC<{ state: DataFeedState; locale?: string; title?: string }> = ({
  state,
  title,
}) => {
  const { t } = useI18n();
  return (
    <Tag tone={STATE_TONE[state]} title={title}>
      {t(`viz.state.${state}` as `viz.state.${DataFeedState}`)}
    </Tag>
  );
};

export function useSystemReducedMotion(): boolean {
  const [reduced, setReduced] = useState<boolean>(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false;
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  });

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onChange = (ev: MediaQueryListEvent) => setReduced(ev.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  return reduced;
}

export function usePageVisible(): boolean {
  const [visible, setVisible] = useState<boolean>(() =>
    typeof document === 'undefined' ? true : !document.hidden,
  );

  useEffect(() => {
    if (typeof document === 'undefined') return;
    const onChange = () => setVisible(!document.hidden);
    document.addEventListener('visibilitychange', onChange);
    return () => document.removeEventListener('visibilitychange', onChange);
  }, []);

  return visible;
}

export function formatUtcClock(ts?: number | null, withSeconds = true): string {
  if (!ts || !Number.isFinite(ts)) return '--';
  const d = new Date(ts);
  const pad = (n: number) => String(n).padStart(2, '0');
  const hm = `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
  return withSeconds ? `${hm}:${pad(d.getUTCSeconds())}` : hm;
}

export function formatPriceAdaptive(v?: number | null): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  const abs = Math.abs(v);
  const dec = abs >= 10000 ? 1 : abs >= 1000 ? 2 : abs >= 10 ? 3 : abs >= 1 ? 4 : 5;
  return v.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

export function formatNotionalShort(v?: number | null): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '--';
  const sign = v < 0 ? '-' : '';
  const abs = Math.abs(v);
  if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${sign}$${(abs / 1e3).toFixed(1)}K`;
  return `${sign}$${abs.toFixed(0)}`;
}
