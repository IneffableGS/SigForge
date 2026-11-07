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
import { useI18n, type MessageKey, type TFunction } from '../i18n';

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

// Sent to the backend as the revocation reason: a stable record value, not UI text, so it is not translated.
const REVOKE_DEFAULT_REASON = 'Revoked from the controlled-simulation page';

const MIN_NOTIONAL_USDT = 5; // Binance USDⓈ-M minimum order notional

/** Gate flag -> label (null = not evaluated). */
const gateLabel = (t: TFunction, flag: boolean | null | undefined): string =>
  flag === true ? t('simulation.gate.passed') : flag === false ? t('simulation.gate.failed') : '--';

/** Plain-language labels for the eight eligibility conditions returned by the backend. */
const ELIGIBILITY_CONDITIONS: { key: string; label: MessageKey; source: 'operator' | 'backend' }[] = [
  { key: 'authorization_valid', label: 'simulation.cond.authorization_valid', source: 'operator' },
  { key: 'runtime_readiness_valid', label: 'simulation.cond.runtime_readiness_valid', source: 'backend' },
  { key: 'canonical_production_provenance_valid', label: 'simulation.cond.canonical_production_provenance_valid', source: 'operator' },
  { key: 'trade_intent_valid', label: 'simulation.cond.trade_intent_valid', source: 'operator' },
  { key: 'risk_valid', label: 'simulation.cond.risk_valid', source: 'operator' },
  { key: 'hitl_valid', label: 'simulation.cond.hitl_valid', source: 'operator' },
  { key: 'cross_state_invariant_valid', label: 'simulation.cond.cross_state_invariant_valid', source: 'backend' },
  { key: 'venue_valid', label: 'simulation.cond.venue_valid', source: 'operator' },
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
  const { t } = useI18n();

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
    { ok: /^[A-Z0-9]+USDT$/.test(cleanSymbol(symbol)), label: t('simulation.s1.checkSymbol') },
    { ok: qty !== null, label: t('simulation.s1.checkQty') },
    { ok: price !== null, label: t('simulation.s1.checkPrice') },
    { ok: notional !== null && notional >= MIN_NOTIONAL_USDT, label: t('simulation.s1.checkNotional', { n: MIN_NOTIONAL_USDT }) },
    { ok: leverage >= 1 && leverage <= maxLev, label: t('simulation.s1.checkLev', { n: maxLev }) },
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
      setAuthMessage({ ok: false, text: t('simulation.msg.approverRequired') });
      return;
    }
    if (!authForm.strategy_decision_id.trim() || !authForm.approval_provenance.trim() || !authForm.account_scope.trim()) {
      setAuthMessage({ ok: false, text: t('simulation.msg.fieldsRequired') });
      return;
    }
    if (maxNotional === null || maxCapital === null || minutes === null) {
      setAuthMessage({ ok: false, text: t('simulation.msg.positiveRequired') });
      return;
    }
    // Risk scope: entered by the human approver, never defaulted (the backend rejects a missing bound).
    const maxPosition = parsePositive(authForm.maximum_position);
    const maxLoss = parsePositive(authForm.maximum_loss_usdt);
    const riskLeverage = Number(authForm.maximum_leverage.trim());
    if (maxPosition === null || maxLoss === null || !Number.isInteger(riskLeverage) || riskLeverage < 1) {
      setAuthMessage({
        ok: false,
        text: t('simulation.msg.riskScope'),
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
      setAuthMessage({ ok: true, text: t('simulation.msg.issued', { id: result.authorization.authorization_id || '' }) });
    } else {
      setAuthMessage({ ok: false, text: t('simulation.msg.rejected', { error: result.error || t('simulation.msg.unknownReason') }) });
    }
  };

  const handleRevoke = async (authId: string) => {
    const revokedBy = authForm.approved_by.trim();
    if (!revokedBy) {
      setAuthMessage({ ok: false, text: t('simulation.msg.nameBeforeRevoke') });
      return;
    }
    const reason = window.prompt(t('simulation.msg.revokePrompt', { id: authId }), REVOKE_DEFAULT_REASON);
    if (reason === null) return;
    const ok = await revokeProductionAuthorization(authId, revokedBy, reason || REVOKE_DEFAULT_REASON);
    if (ok) {
      setIssuedLocally(prev => prev.map(a => (a.authorization_id === authId ? { ...a, status: 'REVOKED', is_revoked: true } : a)));
      if (selectedAuthId === authId) setSelectedAuthId('');
    }
    setAuthMessage({ ok, text: ok ? t('simulation.msg.revoked', { id: authId }) : t('simulation.msg.revokeRejected', { id: authId }) });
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
      setEligibilityError(err?.message || t('simulation.msg.eligibilityFailed'));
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
      setWalError(err?.message || t('simulation.msg.ledgerUnavailable'));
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
              <h2 className="text-lg font-black text-slate-100">{t('simulation.title')}</h2>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-amber-950 text-amber-300 border border-amber-800">
                {t('simulation.sandboxOnly')}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              {t('simulation.subtitle')}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs font-bold">
            <button
              onClick={syncFromActiveSymbol}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-300 border border-slate-700"
              title={t('simulation.syncTitle')}
            >
              <Crosshair className="w-3.5 h-3.5" />
              <span>{t('simulation.sync')}</span>
            </button>
            <button
              onClick={resetSafeDefaults}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
              title={t('simulation.resetTitle')}
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>{t('simulation.reset')}</span>
            </button>
            <button
              onClick={() => {
                fetchWal();
                refreshBackendData();
              }}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
              title={t('simulation.refreshTitle')}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${walLoading ? 'animate-spin' : ''}`} />
              <span>{t('simulation.refresh')}</span>
            </button>
          </div>
        </div>
        <div className="mt-4 p-3 rounded-lg bg-amber-950/30 border border-amber-800/60 text-[11px] text-amber-200 flex items-start space-x-2">
          <ShieldAlert className="w-4 h-4 shrink-0 text-amber-400" />
          <span>
            {t('simulation.banner')}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* STEP 1 */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <StepHeader n={1} title={t('simulation.s1.title')} done={intentVerified} subtitle={t('simulation.s1.subtitle')} />
          <div className="grid grid-cols-2 gap-3 text-xs font-mono">
            <label className="space-y-1">
              <span className="text-slate-400">{t('simulation.s1.symbol')}</span>
              <input
                value={symbol}
                onChange={e => setSymbol(e.target.value.toUpperCase())}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:border-cyan-500 outline-none"
              />
            </label>
            <div className="space-y-1">
              <span className="text-slate-400">{t('simulation.s1.direction')}</span>
              <div className="flex bg-slate-950 border border-slate-800 rounded-lg p-0.5">
                {(['BUY', 'SELL'] as Side[]).map(s => (
                  <button
                    key={s}
                    onClick={() => setSide(s)}
                    className={`flex-1 py-1.5 rounded font-bold ${
                      side === s ? (s === 'BUY' ? 'bg-emerald-600 text-slate-950' : 'bg-rose-600 text-white') : 'text-slate-400'
                    }`}
                  >
                    {s === 'BUY' ? t('simulation.s1.buy') : t('simulation.s1.sell')}
                  </button>
                ))}
              </div>
            </div>
            <label className="space-y-1">
              <span className="text-slate-400">{t('simulation.s1.qty')}</span>
              <input
                inputMode="decimal"
                value={qtyInput}
                onChange={e => setQtyInput(e.target.value)}
                placeholder={t('simulation.s1.qtyPlaceholder')}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:border-cyan-500 outline-none"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">{t('simulation.s1.price')}</span>
              <input
                inputMode="decimal"
                value={priceInput}
                onChange={e => setPriceInput(e.target.value)}
                placeholder={currentSnapshot ? t('simulation.s1.liveMark', { price: currentSnapshot.markPrice }) : t('simulation.s1.waiting')}
                className="w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-lg text-slate-100 focus:border-cyan-500 outline-none"
              />
            </label>
            <label className="space-y-1">
              <span className="text-slate-400">{t('simulation.s1.leverage', { n: maxLev })}</span>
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
              <span className="text-slate-400">{t('simulation.s1.notional')}</span>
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
              <span>{t('simulation.s1.digest')}</span>
            </div>
            <div className="text-indigo-300 break-all">{digest ?? t('simulation.s1.digestUnavailable')}</div>
            <div className="text-slate-500">{t('simulation.s1.digestNote')}</div>
          </div>

          <button
            onClick={() => setVerifiedDigest(intentJson)}
            disabled={!allChecksPass}
            className="w-full py-2 rounded-lg text-xs font-black bg-cyan-600 hover:bg-cyan-500 text-slate-950 disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed"
          >
            {intentVerified ? t('simulation.s1.verified') : t('simulation.s1.confirm')}
          </button>
        </div>

        {/* STEP 2 */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <StepHeader
            n={2}
            title={t('simulation.s2.title')}
            done={!!selectedAuth && !selectedAuth.revoked && hitlConfirmed}
            subtitle={t('simulation.s2.subtitle')}
          />

          <div className="space-y-2 max-h-48 overflow-y-auto">
            {allAuths.length === 0 ? (
              <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 text-[11px] text-slate-500 font-mono">
                {t('simulation.s2.none')}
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
                        {t('simulation.s2.line', { symbol: a.symbol || '--', max: a.maxNotional !== null ? formatUsdt(a.maxNotional) : '--', by: a.approvedBy || '--' })}
                      </div>
                      <div className="text-slate-500">
                        {t('simulation.s2.until', { until: a.validUntil ?? '--' })}
                        {a.revoked ? <span className="text-rose-400">{t('simulation.s2.revoked')}</span> : a.inWindow ? <span className="text-emerald-400">{t('simulation.s2.active')}</span> : <span className="text-amber-400">{t('simulation.s2.outside')}</span>}
                      </div>
                    </div>
                  </label>
                  {!a.revoked && (
                    <button
                      onClick={() => handleRevoke(a.id)}
                      className="px-2 py-1 rounded bg-rose-950 hover:bg-rose-900 text-rose-300 border border-rose-800 text-[10px] font-bold shrink-0"
                    >
                      {t('simulation.s2.revoke')}
                    </button>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
                <Key className="w-3.5 h-3.5 text-amber-400" /> {t('simulation.s2.issueTitle')}
              </span>
              <button onClick={fillAuthorizationFromIntent} className="text-[10px] text-cyan-400 hover:underline font-mono">
                {t('simulation.s2.fill')}
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
              {([
                'strategy_decision_id',
                'approved_by',
                'approval_provenance',
                'account_scope',
                'maximum_notional',
                'maximum_capital',
                'maximum_position',
                'maximum_leverage',
                'maximum_loss_usdt',
                'valid_minutes',
              ] as const).map(key => (
                <label key={key} className="space-y-0.5">
                  <span className="text-slate-400">{t(`simulation.s2.f.${key}`)}</span>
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
              {authBusy ? t('simulation.s2.submitting') : t('simulation.s2.issue', { symbol: cleanSymbol(symbol) })}
            </button>
            {authMessage && (
              <div className={`text-[11px] font-mono ${authMessage.ok ? 'text-emerald-400' : 'text-rose-400'}`}>{authMessage.text}</div>
            )}
          </div>

          <label className="flex items-start space-x-2 p-3 rounded-lg bg-slate-950 border border-slate-800 cursor-pointer text-xs">
            <input type="checkbox" checked={hitlConfirmed} onChange={e => setHitlConfirmed(e.target.checked)} className="mt-0.5" />
            <span className="text-slate-300">
              {t('simulation.s2.hitl1')}<strong>{cleanSymbol(symbol)}</strong>{t('simulation.s2.hitl2')}
            </span>
          </label>
        </div>

        {/* STEP 3 */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
          <StepHeader
            n={3}
            title={t('simulation.s3.title')}
            done={simResult?.success === true}
            subtitle={t('simulation.s3.subtitle')}
          />
          <button
            onClick={handleRun}
            disabled={isRunning || !intentVerified}
            className="w-full py-2.5 rounded-lg text-xs font-black bg-indigo-600 hover:bg-indigo-500 text-white disabled:bg-slate-800 disabled:text-slate-500 disabled:cursor-not-allowed flex items-center justify-center space-x-2"
            title={!intentVerified ? t('simulation.s3.verifyFirst') : 'POST /api/simulation/run'}
          >
            {isRunning ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            <span>{isRunning ? t('simulation.s3.running') : t('simulation.s3.run')}</span>
          </button>

          <div>
            <div className="flex items-center justify-between text-[11px] font-mono mb-2">
              <span className="text-slate-300 font-bold">{t('simulation.s3.lights')}</span>
              <span className="text-slate-500">
                {eligibilityVerdict ? (eligibilityVerdict.real_trading_eligible ? t('simulation.s3.eligible') : t('simulation.s3.notEligible')) : t('simulation.s3.notEvaluated')}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {ELIGIBILITY_CONDITIONS.map(c => (
                <Light
                  key={c.key}
                  state={eligibilityConditions ? eligibilityConditions[c.key] === true : null}
                  label={t(c.label)}
                  hint={c.source === 'backend' ? t('simulation.cond.byBackend') : t('simulation.cond.byPage')}
                />
              ))}
            </div>
            {eligibilityError && <div className="mt-2 text-[11px] font-mono text-rose-400">{t('simulation.s3.eligibilityFailed', { error: eligibilityError })}</div>}
          </div>

          {simResult && (
            <div className={`p-3 rounded-lg border text-[11px] font-mono space-y-1 ${simResult.success ? 'bg-emerald-950/30 border-emerald-800' : 'bg-rose-950/30 border-rose-800'}`}>
              <div className="flex items-center space-x-1.5 font-bold">
                {simResult.success ? <ShieldCheck className="w-4 h-4 text-emerald-400" /> : <AlertCircle className="w-4 h-4 text-rose-400" />}
                <span className={simResult.success ? 'text-emerald-300' : 'text-rose-300'}>
                  {simResult.success ? t('simulation.s3.completed') : t('simulation.s3.stopped')}{t('simulation.s3.stage', { stage: simResult.stage_reached ?? '--' })}
                </span>
              </div>
              <div className="text-slate-400">
                {t('simulation.s3.gates', {
                  intent: gateLabel(t, simResult.intent_gate_passed),
                  authority: gateLabel(t, simResult.execution_authority_passed),
                })}
              </div>
              {simResult.intent?.intent_id && <div className="text-slate-400">{t('simulation.s3.intentId', { id: simResult.intent.intent_id })}</div>}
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
          <StepHeader n={4} title={t('simulation.s4.title')} done={!!exec} subtitle={t('simulation.s4.subtitle')} />

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs font-mono">
            {[
              [t('simulation.s4.requested'), formatUsdt(requestedPrice)],
              [t('simulation.s4.fillPrice'), formatUsdt(fillPrice)],
              [t('simulation.s4.fillVsReq'), formatBps(priceDiffBps)],
              [t('simulation.s4.filledQty'), isNum(exec?.filled_qty) ? String(exec.filled_qty) : '--'],
              [t('simulation.s4.slippage'), formatBps(exec?.realized_slippage_bps)],
              [t('simulation.s4.slippageCost'), formatUsdt(exec?.total_slippage_usdt, 4)],
              [t('simulation.s4.fees'), formatUsdt(exec?.total_fee_usdt, 4)],
              [t('simulation.s4.netPnl'), formatUsdt(econ?.net_pnl_usdt, 4)],
              [t('simulation.s4.netEdge'), formatBps(econ?.net_edge_bps)],
            ].map(([label, value]) => (
              <div key={label} className="p-2 rounded-lg bg-slate-950/70 border border-slate-800">
                <div className="text-[10px] text-slate-400">{label}</div>
                <div className="text-slate-100 font-bold mt-0.5">{value}</div>
              </div>
            ))}
          </div>
          {exec?.execution_environment && (
            <div className="text-[10px] font-mono text-slate-500 flex items-center gap-1">
              <FlaskConical className="w-3 h-3" /> {t('simulation.s4.environment', { env: exec.execution_environment })}
            </div>
          )}

          <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-[11px] font-mono space-y-1">
            <div className="flex items-center space-x-1.5 text-slate-200 font-bold">
              <Database className="w-3.5 h-3.5 text-cyan-400" />
              <span>{t('simulation.s4.wal')}</span>
            </div>
            {walError && <div className="text-rose-400">{t('simulation.s4.ledgerUnavailable', { error: walError })}</div>}
            <div className="grid grid-cols-2 gap-x-4 gap-y-0.5 text-slate-400">
              <span>{t('simulation.s4.records')}<strong className="text-slate-200">{ledgerState?.total_records_count ?? '--'}</strong></span>
              <span>{t('simulation.s4.lastSeq')}<strong className="text-slate-200">{ledgerState?.last_sequence_num ?? '--'}</strong></span>
              <span>
                {t('simulation.s4.balanced')}
                <strong className={ledgerState?.reconciliation_balanced === true ? 'text-emerald-400' : ledgerState?.reconciliation_balanced === false ? 'text-rose-400' : 'text-slate-200'}>
                  {ledgerState?.reconciliation_balanced === true ? t('simulation.s4.yes') : ledgerState?.reconciliation_balanced === false ? t('simulation.s4.no') : '--'}
                </strong>
              </span>
              <span>{t('simulation.s4.discrepancies')}<strong className="text-slate-200">{ledgerState?.unresolved_discrepancies_count ?? '--'}</strong></span>
              <span className="col-span-2 truncate">{t('simulation.s4.checksum')}<strong className="text-slate-300">{ledgerState?.last_wal_checksum ?? '--'}</strong></span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-[11px] font-mono">
              <thead>
                <tr className="text-slate-400 border-b border-slate-800">
                  <th className="py-1.5 pr-2">#</th>
                  <th className="py-1.5 pr-2">{t('simulation.s4.col.symbol')}</th>
                  <th className="py-1.5 pr-2">{t('simulation.s4.col.side')}</th>
                  <th className="py-1.5 pr-2 text-right">{t('simulation.s4.col.fill')}</th>
                  <th className="py-1.5 pr-2 text-right">{t('simulation.s4.col.slippage')}</th>
                  <th className="py-1.5 pr-2 text-right">{t('simulation.s4.col.fee')}</th>
                  <th className="py-1.5 text-right">{t('simulation.s4.col.net')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {walRecords.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-4 text-center text-slate-500">
                      {walLoading ? t('simulation.s4.loading') : t('simulation.s4.empty')}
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
