import { useEffect, useState } from 'react';
import { apiFetch } from '../utils/api';

/** Live order chain limits (config sigforge_risk.yaml); the paper account enforces none of them. */
export interface RiskLimits {
  maxOpenPositions: number;
  maxPositionPct: number;
  maxLeverage: number;
  maxNotionalHardCapUsdt: number | null;
  maxDailyLossPct: number;
  maxDrawdownPct: number;
  approvalTimeoutSec: number | null;
}

export interface RiskLimitsState {
  limits: RiskLimits | null;
  /** e.g. "soak_demo/sigforge_risk.yaml": which runtime config the numbers come from. */
  configFile: string | null;
  /** Why the limits are missing (route absent on an old backend, unreadable config). */
  error: string | null;
}

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/** Parse the GET /api/execution/risk-limits body; anything malformed reads as missing. */
export function parseRiskLimits(body: any): RiskLimitsState {
  const l = body?.limits;
  const configFile = typeof body?.configFile === 'string' ? body.configFile : null;
  if (!l || typeof l !== 'object') {
    return { limits: null, configFile, error: typeof body?.error === 'string' ? body.error : 'no limits in response' };
  }
  const required = [num(l.maxOpenPositions), num(l.maxPositionPct), num(l.maxLeverage), num(l.maxDailyLossPct), num(l.maxDrawdownPct)];
  if (required.some(v => v === null)) return { limits: null, configFile, error: 'incomplete limits in response' };
  return {
    limits: {
      maxOpenPositions: l.maxOpenPositions,
      maxPositionPct: l.maxPositionPct,
      maxLeverage: l.maxLeverage,
      maxNotionalHardCapUsdt: num(l.maxNotionalHardCapUsdt),
      maxDailyLossPct: l.maxDailyLossPct,
      maxDrawdownPct: l.maxDrawdownPct,
      approvalTimeoutSec: num(l.approvalTimeoutSec),
    },
    configFile,
    error: null,
  };
}

/** Read the live chain's risk limits once per mount (they change only with a config edit and restart). */
export function useRiskLimits(): RiskLimitsState {
  const [state, setState] = useState<RiskLimitsState>({ limits: null, configFile: null, error: null });
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await apiFetch('/api/execution/risk-limits');
        const parsed = res.ok ? parseRiskLimits(await res.json()) : { limits: null, configFile: null, error: `HTTP ${res.status}` };
        if (!cancelled) setState(parsed);
      } catch (e) {
        if (!cancelled) setState({ limits: null, configFile: null, error: e instanceof Error ? e.message : String(e) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);
  return state;
}
