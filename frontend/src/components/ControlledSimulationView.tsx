import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { formatUsdt, formatBps, isNum } from '../utils/math';
import { getMaxBinanceLeverage } from '../utils/leverageBrackets';
import {
  Sliders,
  ShieldCheck,
  ShieldAlert,
  Play,
  CheckCircle2,
  XCircle,
  RefreshCw,
  AlertCircle,
  Key,
  Database,
  Crosshair,
  RotateCcw,
  FlaskConical,
  Fingerprint,
  CircleDashed,
} from 'lucide-react';
import { apiFetch } from '../utils/api';
import type { EvaluateProductionEligibilityBody } from '../generated/bodies';

/**
 * Controlled Simulation & Intent Truth — 4-step flow.
 *
 * 1. Verify the trade intent (parameters, exchange limits, intent digest).
 * 2. Human production execution authorization: issue / select / revoke
 *    (POST /api/governance/production-execution-authorization/{issue,revoke}).
 * 3. Run the sandbox (POST /api/simulation/run) and show the production-execution eligibility lights
 *    (POST /api/governance/production-execution-eligibility/evaluate).
 * 4. Fill / slippage / fee result and the WAL ledger
 *    (GET /api/simulation/ledger-state, GET /api/simulation/wal-records).
 *
 * Everything on this page is SANDBOX EVIDENCE. The backend runs it against a fake
 * exchange; nothing here places a venue order or grants trading authority.
 */

type Side = 'BUY' | 'SELL';

const MIN_NOTIONAL_USDT = 5; // Binance USDⓈ-M minimum order notional

/** Gate flag -> label; prefers semantic fields, falls back to master c07/c08 aliases. */
const gateLabel = (flag: boolean | null | undefined): string =>
  flag === true ? 'passed' : flag === false ? 'failed' : '--';

/** Plain-language labels for the eight eligibility conditions returned by the backend. */
const ELIGIBILITY_CONDITIONS: { key: string; label: string; source: 'operator' | 'backend' }[] = [
  { key: 'authorization_valid', label: 'A valid human authorization is selected', source: 'operator' },
  { key: 'runtime_readiness_valid', label: 'Runtime is ready (feeds, venue link)', source: 'backend' },
  { key: 'canonical_production_provenance_valid', label: 'Strategy provenance chain verified', source: 'operator' },
  { key: 'trade_intent_valid', label: 'Trade intent verified (step 1)', source: 'operator' },
  { key: 'risk_valid', label: 'Size and leverage within the authorization', source: 'operator' },
  { key: 'hitl_valid', label: 'Human confirmation given', source: 'operator' },
  { key: 'cross_state_invariant_valid', label: 'System state is consistent', source: 'backend' },
  { key: 'venue_valid', label: 'Real venue checks passed', source: 'operator' },
];

function cleanSymbol(sym: string): string {
  return sym.replace('/', '').toUpperCase();
}

// Production authorizations bind to the decision's canonical symbol ("BTC/USDT");
// the sandbox run itself uses the venue form ("BTCUSDT").
function canonicalSymbol(sym: string): string {
  const s = sym.trim().toUpperCase();
  if (s.includes('/')) return s;
  return s.endsWith('USDT') && s.length > 4 ? `${s.slice(0, -4)}/USDT` : s;
}

function parsePositive(raw: string): number | null {
  const v = Number(raw);
  return Number.isFinite(v) && v > 0 ? v : null;
}

function stableJson(obj: Record<string, unknown>): string {
  return JSON.stringify(Object.keys(obj).sort().reduce<Record<string, unknown>>((acc, k) => {
    acc[k] = obj[k];
    return acc;
  }, {}));
}

async function sha256Hex(text: string): Promise<string | null> {
  try {
    const subtle = globalThis.crypto?.subtle;
    if (!subtle) return null; // not a secure context (e.g. plain http on a LAN address)
    const buf = await subtle.digest('SHA-256', new TextEncoder().encode(text));
    return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');
  } catch {
    return null;
  }
}

/** Authorization records may come in the bridge's or the master's field names. */
function authView(a: any) {
  const id: string = a?.authorization_id ?? '';
  const revoked: boolean = a?.is_revoked === true || a?.status === 'REVOKED';
  const validUntil: string | null = a?.valid_until_utc ?? a?.valid_until ?? null;
  const validFrom: string | null = a?.valid_from_utc ?? a?.valid_from ?? null;
  const maxNotional = Number(a?.maximum_notional_usdt ?? a?.maximum_notional);
  const maxLeverage = Number(a?.maximum_leverage ?? a?.risk_scope?.maximum_leverage);
  const now = Date.now();
  const inWindow =
    (!validFrom || new Date(validFrom).getTime() <= now) && (!!validUntil && new Date(validUntil).getTime() >= now);
  return {
    id,
    symbol: String(a?.symbol ?? ''),
    approvedBy: String(a?.approved_by ?? ''),
    revoked,
    validUntil,
    inWindow,
    maxNotional: Number.isFinite(maxNotional) ? maxNotional : null,
    maxLeverage: Number.isFinite(maxLeverage) ? maxLeverage : null,
    attemptCap: a?.attempt_cap ?? null,
  };
}

const Light: React.FC<{ state: boolean | null; label: string; hint?: string }> = ({ state, label, hint }) => (
  <div className="flex items-start space-x-2 p-2 rounded-lg bg-slate-950/70 border border-slate-800 text-[11px] font-mono">
    {state === true ? (
      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
    ) : state === false ? (
      <XCircle className="w-3.5 h-3.5 text-rose-400 shrink-0 mt-0.5" />
    ) : (
      <CircleDashed className="w-3.5 h-3.5 text-slate-500 shrink-0 mt-0.5" />
    )}
    <div>
      <div className={state === true ? 'text-emerald-300' : state === false ? 'text-rose-300' : 'text-slate-400'}>{label}</div>
      {hint && <div className="text-[10px] text-slate-500">{hint}</div>}
    </div>
  </div>
);

const StepHeader: React.FC<{ n: number; title: string; done: boolean; subtitle: string }> = ({ n, title, done, subtitle }) => (
  <div className="flex items-start justify-between pb-3 border-b border-slate-800">
    <div className="flex items-start space-x-3">
      <span
        className={`w-7 h-7 rounded-lg flex items-center justify-center text-xs font-black font-mono border ${
          done ? 'bg-emerald-950 text-emerald-300 border-emerald-700' : 'bg-slate-900 text-cyan-300 border-slate-700'
        }`}
      >
        {done ? <CheckCircle2 className="w-4 h-4" /> : n}
      </span>
      <div>
        <h3 className="font-extrabold text-sm text-slate-100">{title}</h3>
        <p className="text-[11px] text-slate-400 mt-0.5">{subtitle}</p>
      </div>
    </div>
  </div>
);

export const ControlledSimulationView: React.FC = () => {
  const {
    selectedSymbol,
    selectedTimeframe,
    currentSnapshot,
    latestAnalysis,
    councilConsensus,
    selectedLeverage,
    authorizations,
    issueProductionAuthorization,
    revokeProductionAuthorization,
    runControlledSimulation,
    refreshBackendData,
  } = useSigForge();

  // ---------------- Step 1: intent parameters ----------------
  const [symbol, setSymbol] = useState<string>(selectedSymbol);
  const [side, setSide] = useState<Side>('BUY');
  const [qtyInput, setQtyInput] = useState<string>('');
  const [priceInput, setPriceInput] = useState<string>('');
  const [leverage, setLeverage] = useState<number>(1);
  const [verifiedDigest, setVerifiedDigest] = useState<string | null>(null);
  const [digest, setDigest] = useState<string | null>(null);

  const qty = parsePositive(qtyInput);
  const price = parsePositive(priceInput);
  const notional = qty !== null && price !== null ? qty * price : null;
  const maxLev = getMaxBinanceLeverage(symbol);

  const intentPayload = useMemo(
    () => ({ symbol: cleanSymbol(symbol), side, qty: qty ?? null, price: price ?? null, leverage }),
    [symbol, side, qty, price, leverage],
  );
  const intentJson = useMemo(() => stableJson(intentPayload), [intentPayload]);

  useEffect(() => {
    let alive = true;
    sha256Hex(intentJson).then(h => {
      if (alive) setDigest(h);
    });
    return () => {
      alive = false;
    };
  }, [intentJson]);

  const checks = [
    { ok: /^[A-Z0-9]+USDT$/.test(cleanSymbol(symbol)), label: 'Symbol is a USDT-margined perpetual' },
    { ok: qty !== null, label: 'Quantity is a positive number' },
    { ok: price !== null, label: 'Reference price is a positive number' },
    { ok: notional !== null && notional >= MIN_NOTIONAL_USDT, label: `Notional ≥ ${MIN_NOTIONAL_USDT} USDT (exchange minimum)` },
    { ok: leverage >= 1 && leverage <= maxLev, label: `Leverage between 1x and ${maxLev}x` },
  ];
  const allChecksPass = checks.every(c => c.ok);
  const intentVerified = verifiedDigest !== null && verifiedDigest === intentJson;

  const syncFromActiveSymbol = () => {
    setSymbol(selectedSymbol);
    if (currentSnapshot && isNum(currentSnapshot.markPrice) && currentSnapshot.markPrice > 0) {
      setPriceInput(String(currentSnapshot.markPrice));
    }
    const dir: string | undefined = latestAnalysis?.consensusDirection;
    if (dir?.includes('SELL')) setSide('SELL');
    else if (dir?.includes('BUY')) setSide('BUY');
    else if (councilConsensus.overallStance === 'SHORT') setSide('SELL');
    else if (councilConsensus.overallStance === 'LONG') setSide('BUY');
    const lev = latestAnalysis?.executionIntent?.recommendedLeverage ?? councilConsensus.recommendedLeverage ?? selectedLeverage;
    if (isNum(lev)) setLeverage(Math.max(1, Math.min(getMaxBinanceLeverage(selectedSymbol), Math.round(lev))));
    if (isNum(latestAnalysis?.executionIntent?.quantity)) setQtyInput(String(latestAnalysis.executionIntent.quantity));
  };

  // ---------------- Step 2: production execution authorization ----------------
  const [issuedLocally, setIssuedLocally] = useState<any[]>([]);
  const [selectedAuthId, setSelectedAuthId] = useState<string>('');
  const [hitlConfirmed, setHitlConfirmed] = useState<boolean>(false);
  const [authForm, setAuthForm] = useState({
    strategy_decision_id: '',
    approved_by: '',
    approval_provenance: '',
    account_scope: '',
    maximum_notional: '',
    maximum_capital: '',
    maximum_position: '',
    maximum_leverage: '',
    maximum_loss_usdt: '',
    valid_minutes: '60',
  });
  const [authBusy, setAuthBusy] = useState<boolean>(false);
  const [authMessage, setAuthMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const allAuths = useMemo(() => {
    const byId = new Map<string, any>();
    [...issuedLocally, ...(authorizations || [])].forEach((a: any) => {
      if (a?.authorization_id) byId.set(a.authorization_id, { ...(byId.get(a.authorization_id) || {}), ...a });
    });
    return Array.from(byId.values()).map(authView);
  }, [issuedLocally, authorizations]);
  const selectedAuth = allAuths.find(a => a.id === selectedAuthId) ?? null;

  const handleIssueAuthorization = async () => {
    setAuthMessage(null);
    const maxNotional = parsePositive(authForm.maximum_notional);
    const maxCapital = parsePositive(authForm.maximum_capital);
    const minutes = parsePositive(authForm.valid_minutes);
    if (!authForm.approved_by.trim()) {
      setAuthMessage({ ok: false, text: 'An accountable human approver name is required (AI cannot approve).' });
      return;
    }
    if (!authForm.strategy_decision_id.trim() || !authForm.approval_provenance.trim() || !authForm.account_scope.trim()) {
      setAuthMessage({ ok: false, text: 'Decision ID, approval reference and account scope are required.' });
      return;
    }
    if (maxNotional === null || maxCapital === null || minutes === null) {
      setAuthMessage({ ok: false, text: 'Maximum notional, maximum capital and validity must be positive numbers.' });
      return;
    }
    // Risk scope: entered by the human approver, never defaulted (the backend rejects a missing bound).
    const maxPosition = parsePositive(authForm.maximum_position);
    const maxLoss = parsePositive(authForm.maximum_loss_usdt);
    const riskLeverage = Number(authForm.maximum_leverage.trim());
    if (maxPosition === null || maxLoss === null || !Number.isInteger(riskLeverage) || riskLeverage < 1) {
      setAuthMessage({
        ok: false,
        text: 'Risk scope: maximum position and maximum loss (USDT) must be positive numbers, maximum leverage a whole number ≥ 1.',
      });
      return;
    }
    setAuthBusy(true);
    const now = new Date();
    const result = await issueProductionAuthorization({
      strategy_decision_id: authForm.strategy_decision_id.trim(),
      approved_by: authForm.approved_by.trim(),
      approval_provenance: authForm.approval_provenance.trim(),
      symbol: canonicalSymbol(symbol),
      account_scope: authForm.account_scope.trim(),
      maximum_notional: maxNotional,
      maximum_capital: maxCapital,
      risk_scope: {
        // Decimal bounds travel as strings so no float rounding reaches the authorization record.
        maximum_position: authForm.maximum_position.trim(),
        maximum_leverage: riskLeverage,
        maximum_loss_usdt: authForm.maximum_loss_usdt.trim(),
        protection_required: true,
      },
      valid_from: now.toISOString(),
      valid_until: new Date(now.getTime() + minutes * 60_000).toISOString(),
      attempt_cap: 1,
    });
    setAuthBusy(false);
    if (result.authorization) {
      setIssuedLocally(prev => [result.authorization, ...prev]);
      if (result.authorization.authorization_id) setSelectedAuthId(result.authorization.authorization_id);
      setAuthMessage({ ok: true, text: `Authorization ${result.authorization.authorization_id || ''} issued and recorded.` });
    } else {
      setAuthMessage({ ok: false, text: `Rejected by the backend: ${result.error || 'unknown reason'}` });
    }
  };

  const handleRevoke = async (authId: string) => {
    const revokedBy = authForm.approved_by.trim();
    if (!revokedBy) {
      setAuthMessage({ ok: false, text: 'Enter your name in "Approved by (human)" before revoking.' });
      return;
    }
    const reason = window.prompt(`Reason for revoking ${authId}?`, 'Revoked from the controlled-simulation page');
    if (reason === null) return;
    const ok = await revokeProductionAuthorization(authId, revokedBy, reason || 'Revoked from the controlled-simulation page');
    if (ok) {
      setIssuedLocally(prev => prev.map(a => (a.authorization_id === authId ? { ...a, status: 'REVOKED', is_revoked: true } : a)));
      if (selectedAuthId === authId) setSelectedAuthId('');
    }
    setAuthMessage({ ok, text: ok ? `Authorization ${authId} revoked.` : `Revocation of ${authId} was rejected by the backend.` });
  };

  const fillAuthorizationFromIntent = () => {
    setAuthForm(f => ({
      ...f,
      maximum_notional: notional !== null ? String(Number(notional.toFixed(2))) : f.maximum_notional,
      maximum_capital: notional !== null ? String(Number((notional / Math.max(1, leverage)).toFixed(2))) : f.maximum_capital,
      maximum_position: qty !== null ? String(qty) : f.maximum_position,
      maximum_leverage: String(leverage),
      // maximum_loss_usdt is never pre-filled: the approver must choose it.
      valid_minutes: '60',
    }));
  };

  // ---------------- Step 3: sandbox run + eligibility lights ----------------
  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [eligibilityVerdict, setEligibilityVerdict] = useState<any>(null);
  const [eligibilityError, setEligibilityError] = useState<string | null>(null);
  const [simResult, setSimResult] = useState<any>(null);

  const operatorConditions = {
    authorization_valid: !!selectedAuth && !selectedAuth.revoked && selectedAuth.inWindow && canonicalSymbol(selectedAuth.symbol) === canonicalSymbol(symbol),
    canonical_production_provenance_valid: false, // cannot be verified from the browser
    trade_intent_valid: intentVerified,
    risk_valid:
      !!selectedAuth &&
      notional !== null &&
      selectedAuth.maxNotional !== null &&
      notional <= selectedAuth.maxNotional &&
      (selectedAuth.maxLeverage === null || leverage <= selectedAuth.maxLeverage),
    hitl_valid: hitlConfirmed,
    venue_valid: false, // the sandbox never touches a real venue
  };

  const handleRun = async () => {
    setIsRunning(true);
    setEligibilityError(null);
    setSimResult(null);
    // Eligibility verdict (information only: the sandbox never trades).
    try {
      const eligibilityBody: EvaluateProductionEligibilityBody = operatorConditions;
      const res = await apiFetch('/api/governance/production-execution-eligibility/evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(eligibilityBody),
      });
      const data = await res.json().catch(() => null);
      if (res.ok) setEligibilityVerdict(data?.verdict ?? null);
      else setEligibilityError(String(data?.detail ?? `HTTP ${res.status}`));
    } catch (err: any) {
      setEligibilityError(err?.message || 'Eligibility evaluation failed');
    }

    const result = await runControlledSimulation({
      symbol: cleanSymbol(symbol),
      side,
      requestedPrice: price,
      requestedQty: qty,
      leverage,
      authorizationId: selectedAuthId || undefined,
      hitlConfirmed,
      intentDigest: digest,
      decision: {
        decision_id: `UI-SANDBOX-${Date.now()}`,
        symbol: cleanSymbol(symbol),
        direction: side === 'SELL' ? 'SHORT' : 'LONG',
        side,
        conviction: isNum(latestAnalysis?.confidence) ? latestAnalysis.confidence : null,
        expected_edge_bps: isNum(latestAnalysis?.grossEdgeBps) ? latestAnalysis.grossEdgeBps : null,
        timeframe: latestAnalysis?.timeframe ?? selectedTimeframe,
        generated_at_utc: new Date().toISOString(),
        source: 'controlled-simulation-ui',
      },
    });
    setSimResult(result);
    setIsRunning(false);
    await fetchWal();
  };

  // ---------------- Step 4: WAL ledger ----------------
  const [ledgerState, setLedgerState] = useState<any>(null);
  const [walRecords, setWalRecords] = useState<any[]>([]);
  const [walError, setWalError] = useState<string | null>(null);
  const [walLoading, setWalLoading] = useState<boolean>(false);

  const fetchWal = useCallback(async () => {
    setWalLoading(true);
    setWalError(null);
    try {
      const [sRes, rRes] = await Promise.all([
        apiFetch('/api/simulation/ledger-state'),
        apiFetch('/api/simulation/wal-records'),
      ]);
      const sData = await sRes.json().catch(() => null);
      const rData = await rRes.json().catch(() => null);
      if (sRes.ok) setLedgerState(sData?.state ?? null);
      if (rRes.ok) setWalRecords(Array.isArray(rData?.records) ? rData.records : []);
      if (!sRes.ok || !rRes.ok) {
        const detail = (!sRes.ok ? sData?.detail : rData?.detail) ?? `HTTP ${!sRes.ok ? sRes.status : rRes.status}`;
        setWalError(String(typeof detail === 'string' ? detail : JSON.stringify(detail)));
      }
    } catch (err: any) {
      setWalError(err?.message || 'Ledger unavailable');
    } finally {
      setWalLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchWal();
  }, [fetchWal]);

  const resetSafeDefaults = () => {
    setSymbol(selectedSymbol);
    setSide('BUY');
    setQtyInput('');
    setPriceInput('');
    setLeverage(1);
    setVerifiedDigest(null);
    setSelectedAuthId('');
    setHitlConfirmed(false);
    setSimResult(null);
    setEligibilityVerdict(null);
    setEligibilityError(null);
    setAuthMessage(null);
  };

  const exec = simResult?.execution_truth ?? null;
  const econ = simResult?.economic_sample ?? null;
  const fillPrice: number | null = isNum(exec?.avg_fill_price) ? exec.avg_fill_price : null;
  const requestedPrice: number | null = isNum(simResult?.intent?.requested_price) ? simResult.intent.requested_price : price;
  const priceDiffBps =
    fillPrice !== null && requestedPrice !== null && requestedPrice > 0
      ? ((fillPrice - requestedPrice) / requestedPrice) * 10_000
      : null;
  const eligibilityConditions: Record<string, boolean> | null = eligibilityVerdict?.conditions ?? null;

  return (
    <div className="space-y-6">
      {/* Header + quick actions */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center space-x-2">
              <Sliders className="w-5 h-5 text-cyan-400" />
              <h2 className="text-lg font-black text-slate-100">Controlled Simulation & Intent Truth</h2>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-amber-950 text-amber-300 border border-amber-800">
                SANDBOX ONLY
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Check a trade intent, attach a human authorization, run it in the sandbox and inspect the fill and ledger.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs font-bold">
            <button
              onClick={syncFromActiveSymbol}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-300 border border-slate-700"
              title="Copy the active symbol, its live mark price and the latest analysis direction/leverage"
            >
              <Crosshair className="w-3.5 h-3.5" />
              <span>Sync from active symbol</span>
            </button>
            <button
              onClick={resetSafeDefaults}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
              title="Clear inputs, leverage 1x, no authorization selected, human confirmation off"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset safe defaults</span>
            </button>
            <button
              onClick={() => {
                fetchWal();
                refreshBackendData();
              }}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
              title="Reload the WAL ledger and authorization list"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${walLoading ? 'animate-spin' : ''}`} />
              <span>Refresh WAL</span>
            </button>
          </div>
        </div>
        <div className="mt-4 p-3 rounded-lg bg-amber-950/30 border border-amber-800/60 text-[11px] text-amber-200 flex items-start space-x-2">
          <ShieldAlert className="w-4 h-4 shrink-0 text-amber-400" />
          <span>
            Results on this page are sandbox evidence only. The backend fills against a fake exchange; nothing here sends an
            order to a venue, and a successful run never grants trading authority.
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* STEP 1 */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <StepHeader n={1} title="Verify the trade intent" done={intentVerified} subtitle="Parameters, exchange limits and a digest you can cross-check." />
          <div className="grid grid-cols-2 gap-3 text-xs font-mono">
            <label className="space-y-1">
              <span className="text-slate-400">Symbol</span>
              <input
                value={symbol}
                onChange={e => setSymbol(e.target.value.toUpperCase())}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:border-cyan-500 outline-none"
              />
            </label>
            <div className="space-y-1">
              <span className="text-slate-400">Direction</span>
              <div className="flex bg-slate-950 border border-slate-800 rounded-lg p-0.5">
                {(['BUY', 'SELL'] as Side[]).map(s => (
                  <button
                    key={s}
                    onClick={() => setSide(s)}
                    className={`flex-1 py-1.5 rounded font-bold ${
                      side === s ? (s === 'BUY' ? 'bg-emerald-600 text-slate-950' : 'bg-rose-600 text-white') : 'text-slate-400'
                    }`}
                  >
                    {s === 'BUY' ? 'BUY / Long' : 'SELL / Short'}
                  </button>
                ))}
              </div>
            </div>
            <label className="space-y-1">
              <span className="text-slate-400">Quantity (contracts)</span>
              <input
                inputMode="decimal"
                value={qtyInput}
                onChange={e => setQtyInput(e.target.value)}
                placeholder="e.g. 0.01"
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:border-cyan-500 outline-none"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">Reference price (USDT)</span>
              <input
                inputMode="decimal"
                value={priceInput}
                onChange={e => setPriceInput(e.target.value)}
                placeholder={currentSnapshot ? `live mark ${currentSnapshot.markPrice}` : 'waiting for market data'}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:border-cyan-500 outline-none"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">Leverage (max {maxLev}x)</span>
              <input
                type="number"
                min={1}
                max={maxLev}
                value={leverage}
                onChange={e => {
                  const v = parseInt(e.target.value, 10);
                  setLeverage(Number.isFinite(v) ? Math.max(1, Math.min(maxLev, v)) : 1);
                }}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:border-cyan-500 outline-none"
              />
            </label>
            <div className="space-y-1">
              <span className="text-slate-400">Notional</span>
              <div className="px-3 py-2 bg-slate-950/60 border border-slate-800 rounded-lg text-cyan-300 font-bold">
                {notional !== null ? formatUsdt(notional) : '--'}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {checks.map(c => (
              <Light key={c.label} state={c.ok} label={c.label} />
            ))}
          </div>

          <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-[11px] font-mono space-y-1">
            <div className="flex items-center space-x-1.5 text-slate-300 font-bold">
              <Fingerprint className="w-3.5 h-3.5 text-indigo-400" />
              <span>Intent digest (SHA-256 of the parameters above)</span>
            </div>
            <div className="text-indigo-300 break-all">{digest ?? 'unavailable (the browser needs a secure context: https or localhost)'}</div>
            <div className="text-slate-500">Computed in your browser for cross-checking; the backend assigns its own intent ID.</div>
          </div>

          <button
            onClick={() => setVerifiedDigest(intentJson)}
            disabled={!allChecksPass}
            className="w-full py-2 rounded-lg text-xs font-black bg-cyan-600 hover:bg-cyan-500 text-slate-950 disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed"
          >
            {intentVerified ? 'Intent verified (changing a parameter resets this)' : 'I have checked these parameters'}
          </button>
        </div>

        {/* STEP 2 */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <StepHeader
            n={2}
            title="生产执行授权（人工批准）"
            done={!!selectedAuth && !selectedAuth.revoked && hitlConfirmed}
            subtitle="Select or issue a human-approved authorization; a person must be named as approver."
          />

          <div className="space-y-2 max-h-48 overflow-y-auto">
            {allAuths.length === 0 ? (
              <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 text-[11px] text-slate-500 font-mono">
                No authorizations on record.
              </div>
            ) : (
              allAuths.map(a => (
                <div
                  key={a.id}
                  className={`p-2.5 rounded-lg border text-[11px] font-mono flex items-center justify-between gap-2 ${
                    selectedAuthId === a.id ? 'bg-cyan-950/40 border-cyan-700' : 'bg-slate-950/70 border-slate-800'
                  }`}
                >
                  <label className="flex items-start space-x-2 cursor-pointer min-w-0">
                    <input
                      type="radio"
                      name="production-auth"
                      checked={selectedAuthId === a.id}
                      disabled={a.revoked}
                      onChange={() => setSelectedAuthId(a.id)}
                      className="mt-0.5"
                    />
                    <div className="min-w-0">
                      <div className="text-slate-200 font-bold truncate">{a.id}</div>
                      <div className="text-slate-400">
                        {a.symbol || '--'} · max {a.maxNotional !== null ? formatUsdt(a.maxNotional) : '--'} · approved by {a.approvedBy || '--'}
                      </div>
                      <div className="text-slate-500">
                        until {a.validUntil ?? '--'} ·{' '}
                        {a.revoked ? <span className="text-rose-400">revoked</span> : a.inWindow ? <span className="text-emerald-400">active</span> : <span className="text-amber-400">outside validity window</span>}
                      </div>
                    </div>
                  </label>
                  {!a.revoked && (
                    <button
                      onClick={() => handleRevoke(a.id)}
                      className="px-2 py-1 rounded bg-rose-950 hover:bg-rose-900 text-rose-300 border border-rose-800 text-[10px] font-bold shrink-0"
                    >
                      Revoke
                    </button>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
                <Key className="w-3.5 h-3.5 text-amber-400" /> Issue a new authorization
              </span>
              <button onClick={fillAuthorizationFromIntent} className="text-[10px] text-cyan-400 hover:underline font-mono">
                fill limits from step 1
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
              {([
                ['strategy_decision_id', 'Strategy decision ID (must exist)'],
                ['approved_by', 'Approved by (human)'],
                ['approval_provenance', 'Approval reference (ticket / minutes)'],
                ['account_scope', 'Account scope'],
                ['maximum_notional', 'Max notional (USDT)'],
                ['maximum_capital', 'Max capital (USDT)'],
                ['maximum_position', 'Risk: max position (qty)'],
                ['maximum_leverage', 'Risk: max leverage (x)'],
                ['maximum_loss_usdt', 'Risk: max loss (USDT)'],
                ['valid_minutes', 'Valid for (minutes)'],
              ] as const).map(([key, label]) => (
                <label key={key} className="space-y-0.5">
                  <span className="text-slate-400">{label}</span>
                  <input
                    value={authForm[key]}
                    onChange={e => setAuthForm(f => ({ ...f, [key]: e.target.value }))}
                    className="w-full px-2 py-1.5 bg-slate-950 border border-slate-800 rounded text-slate-100 focus:border-cyan-500 outline-none"
                  />
                </label>
              ))}
            </div>
            <button
              onClick={handleIssueAuthorization}
              disabled={authBusy}
              className="w-full py-1.5 rounded-lg text-xs font-bold bg-amber-600 hover:bg-amber-500 text-slate-950 disabled:opacity-60"
            >
              {authBusy ? 'Submitting…' : `Issue authorization for ${cleanSymbol(symbol)}`}
            </button>
            {authMessage && (
              <div className={`text-[11px] font-mono ${authMessage.ok ? 'text-emerald-400' : 'text-rose-400'}`}>{authMessage.text}</div>
            )}
          </div>

          <label className="flex items-start space-x-2 p-3 rounded-lg bg-slate-950 border border-slate-800 cursor-pointer text-xs">
            <input type="checkbox" checked={hitlConfirmed} onChange={e => setHitlConfirmed(e.target.checked)} className="mt-0.5" />
            <span className="text-slate-300">
              I am a human operator and I confirm this sandbox run for <strong>{cleanSymbol(symbol)}</strong>.
            </span>
          </label>
        </div>

        {/* STEP 3 */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <StepHeader
            n={3}
            title="Run the sandbox"
            done={simResult?.success === true}
            subtitle="Eligibility lights come from the backend's production-execution eligibility check; the sandbox itself never trades."
          />
          <button
            onClick={handleRun}
            disabled={isRunning || !intentVerified}
            className="w-full py-2.5 rounded-lg text-xs font-black bg-indigo-600 hover:bg-indigo-500 text-white disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed flex items-center justify-center space-x-2"
            title={!intentVerified ? 'Verify the intent in step 1 first' : 'POST /api/simulation/run'}
          >
            {isRunning ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            <span>{isRunning ? 'Running sandbox…' : 'Run sandbox simulation'}</span>
          </button>

          <div>
            <div className="flex items-center justify-between text-[11px] font-mono mb-2">
              <span className="text-slate-300 font-bold">生产执行资格指示灯</span>
              <span className="text-slate-500">
                {eligibilityVerdict ? (eligibilityVerdict.real_trading_eligible ? 'eligible' : 'not eligible (expected for a sandbox)') : 'not evaluated yet'}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {ELIGIBILITY_CONDITIONS.map(c => (
                <Light
                  key={c.key}
                  state={eligibilityConditions ? eligibilityConditions[c.key] === true : null}
                  label={c.label}
                  hint={c.source === 'backend' ? 'checked by the backend' : 'reported by this page'}
                />
              ))}
            </div>
            {eligibilityError && <div className="mt-2 text-[11px] font-mono text-rose-400">Eligibility check failed: {eligibilityError}</div>}
          </div>

          {simResult && (
            <div className={`p-3 rounded-lg border text-[11px] font-mono space-y-1 ${simResult.success ? 'bg-emerald-950/30 border-emerald-800' : 'bg-rose-950/30 border-rose-800'}`}>
              <div className="flex items-center space-x-1.5 font-bold">
                {simResult.success ? <ShieldCheck className="w-4 h-4 text-emerald-400" /> : <AlertCircle className="w-4 h-4 text-rose-400" />}
                <span className={simResult.success ? 'text-emerald-300' : 'text-rose-300'}>
                  {simResult.success ? 'Sandbox run completed' : 'Sandbox run stopped'} · stage: {simResult.stage_reached ?? '--'}
                </span>
              </div>
              <div className="text-slate-400">
                意图闸门: {gateLabel(simResult.intent_gate_passed ?? simResult.c07_passed)} · 执行准入:{' '}
                {gateLabel(simResult.execution_authority_passed ?? simResult.c08_passed)}
              </div>
              {simResult.intent?.intent_id && <div className="text-slate-400">Backend intent ID: {simResult.intent.intent_id}</div>}
              {Array.isArray(simResult.rejection_reasons) && simResult.rejection_reasons.length > 0 && (
                <ul className="list-disc list-inside text-rose-300">
                  {simResult.rejection_reasons.map((r: string, i: number) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        {/* STEP 4 */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <StepHeader n={4} title="Fill, slippage and ledger" done={!!exec} subtitle="What the sandbox filled and what was appended to the write-ahead ledger." />

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs font-mono">
            {[
              ['Requested price', formatUsdt(requestedPrice)],
              ['Sandbox fill price', formatUsdt(fillPrice)],
              ['Fill vs request', formatBps(priceDiffBps)],
              ['Filled qty', isNum(exec?.filled_qty) ? String(exec.filled_qty) : '--'],
              ['Slippage', formatBps(exec?.realized_slippage_bps)],
              ['Slippage cost', formatUsdt(exec?.total_slippage_usdt, 4)],
              ['Fees', formatUsdt(exec?.total_fee_usdt, 4)],
              ['Net PnL (sandbox)', formatUsdt(econ?.net_pnl_usdt, 4)],
              ['Net edge (sandbox)', formatBps(econ?.net_edge_bps)],
            ].map(([label, value]) => (
              <div key={label} className="p-2 rounded-lg bg-slate-950/70 border border-slate-800">
                <div className="text-[10px] text-slate-400">{label}</div>
                <div className="text-slate-100 font-bold mt-0.5">{value}</div>
              </div>
            ))}
          </div>
          {exec?.execution_environment && (
            <div className="text-[10px] font-mono text-slate-500 flex items-center gap-1">
              <FlaskConical className="w-3 h-3" /> environment: {exec.execution_environment}
            </div>
          )}

          <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-[11px] font-mono space-y-1">
            <div className="flex items-center space-x-1.5 text-slate-200 font-bold">
              <Database className="w-3.5 h-3.5 text-cyan-400" />
              <span>Write-ahead ledger (WAL)</span>
            </div>
            {walError && <div className="text-rose-400">Ledger unavailable: {walError}</div>}
            <div className="grid grid-cols-2 gap-x-4 gap-y-0.5 text-slate-400">
              <span>Records: <strong className="text-slate-200">{ledgerState?.total_records_count ?? '--'}</strong></span>
              <span>Last sequence: <strong className="text-slate-200">{ledgerState?.last_sequence_num ?? '--'}</strong></span>
              <span>
                Balanced:{' '}
                <strong className={ledgerState?.reconciliation_balanced === true ? 'text-emerald-400' : ledgerState?.reconciliation_balanced === false ? 'text-rose-400' : 'text-slate-200'}>
                  {ledgerState?.reconciliation_balanced === true ? 'yes' : ledgerState?.reconciliation_balanced === false ? 'no' : '--'}
                </strong>
              </span>
              <span>Open discrepancies: <strong className="text-slate-200">{ledgerState?.unresolved_discrepancies_count ?? '--'}</strong></span>
              <span className="col-span-2 truncate">Checksum: <strong className="text-slate-300">{ledgerState?.last_wal_checksum ?? '--'}</strong></span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-[11px] font-mono">
              <thead>
                <tr className="text-slate-400 border-b border-slate-800">
                  <th className="py-1.5 pr-2">#</th>
                  <th className="py-1.5 pr-2">Symbol</th>
                  <th className="py-1.5 pr-2">Side</th>
                  <th className="py-1.5 pr-2 text-right">Fill</th>
                  <th className="py-1.5 pr-2 text-right">Slippage</th>
                  <th className="py-1.5 pr-2 text-right">Fee</th>
                  <th className="py-1.5 text-right">Net</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {walRecords.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-4 text-center text-slate-500">
                      {walLoading ? 'Loading…' : 'No ledger records yet.'}
                    </td>
                  </tr>
                ) : (
                  walRecords
                    .slice()
                    .reverse()
                    .slice(0, 20)
                    .map((r: any, i: number) => (
                      <tr key={r.record_id ?? i} className="text-slate-300">
                        <td className="py-1.5 pr-2 text-slate-500">{r.wal_sequence_num ?? '--'}</td>
                        <td className="py-1.5 pr-2">{r.symbol ?? '--'}</td>
                        <td className={`py-1.5 pr-2 ${r.side === 'SELL' ? 'text-rose-400' : 'text-emerald-400'}`}>{r.side ?? '--'}</td>
                        <td className="py-1.5 pr-2 text-right">{formatUsdt(r.executed_price, 4)}</td>
                        <td className="py-1.5 pr-2 text-right">{formatBps(r.slippage_bps)}</td>
                        <td className="py-1.5 pr-2 text-right">{formatUsdt(r.fee_usdt, 4)}</td>
                        <td className="py-1.5 text-right">{formatUsdt(r.net_pnl_usdt, 4)}</td>
                      </tr>
                    ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
