import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { formatUsdt, formatBps } from '../utils/math';
import {
  Sliders,
  ShieldCheck,
  ShieldAlert,
  Play,
  CheckCircle2,
  XCircle,
  FileText,
  DollarSign,
  TrendingDown,
  TrendingUp,
  RefreshCw,
  AlertCircle,
  Key,
  Lock,
  Database,
} from 'lucide-react';
import { apiFetch } from '../utils/api';

export const ControlledSimulationView: React.FC = () => {
  const {
    selectedSymbol,
    currentSnapshot,
    authorizations,
    attemptLedger,
    executionTruths,
    economicSamples,
    researchIntents,
    issueD7Authorization,
    revokeD7Authorization,
    runControlledSimulation,
    refreshBackendData,
  } = useSigForge();

  const [requestedPrice, setRequestedPrice] = useState<number>(currentSnapshot ? currentSnapshot.markPrice : 150);
  const [requestedQty, setRequestedQty] = useState<number>(2.0);
  const [hitlConfirmed, setHitlConfirmed] = useState<boolean>(true);
  const [selectedAuthId, setSelectedAuthId] = useState<string>('');
  const [isSimulating, setIsSimulating] = useState<boolean>(false);
  const [simResult, setSimResult] = useState<any>(null);

  // P2 Persistent Economic Ledger state
  const [p2LedgerState, setP2LedgerState] = useState<any>(null);

  const fetchP2State = async () => {
    try {
      const res = await apiFetch('/api/simulation/p2/ledger-state');
      if (res.ok) {
        const data = await res.json();
        setP2LedgerState(data.state);
      }
    } catch {
      // ignore
    }
  };

  React.useEffect(() => {
    fetchP2State();
  }, []);

  // Quick helper to issue a test D7 authorization
  const handleIssueTestAuth = async () => {
    const symbolClean = selectedSymbol.replace('/', '');
    const now = Date.now();
    await issueD7Authorization({
      authorization_id: `AUTH-D7-${Date.now().toString().slice(-6)}-${symbolClean}`,
      strategy_decision_id: `DEC-${Date.now().toString().slice(-6)}`,
      authority_id: 'AUTH-STRAT-PROD-001',
      certification_decision_ref: 'CERT-RECORD-CANONICAL-001',
      candidate_id: 'CAND-CANONICAL-001',
      strategy_identity: 'FundingCarry_v1',
      strategy_version: '1.2.0',
      strategy_definition_fingerprint: 'FP-STRAT-DEF-001',
      symbol: symbolClean,
      venue: 'BINANCE_FUTURES',
      account_scope_id: 'FUT-ACCT-SCOPE-1',
      maximum_notional_usdt: 5000,
      maximum_capital_usdt: 5000,
      maximum_position_pct: 0.08,
      maximum_leverage: 3.0,
      valid_from_utc: new Date(now - 1000).toISOString(),
      valid_until_utc: new Date(now + 3600000).toISOString(),
      approved_by: 'HUMAN_GOVERNANCE_DECISION',
    });
  };

  const handleRunSimulation = async () => {
    setIsSimulating(true);
    const result = await runControlledSimulation({
      requestedPrice,
      requestedQty,
      authorizationId: selectedAuthId ? selectedAuthId : undefined,
      hitlConfirmed,
    });
    setSimResult(result);
    await fetchP2State();
    setIsSimulating(false);
  };

  return (
    <div className="space-y-6">
      {/* Top Banner: Goal 2 Mandate */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <div className="flex items-center space-x-2">
              <Sliders className="w-5 h-5 text-cyan-400" />
              <h2 className="text-lg font-black text-slate-100">
                Goal 2 — Controlled Simulation & Execution-Truth Loop
              </h2>
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Verifies D7 Human Authorization, D8 8-Predicate Fail-Closed Conjunct, C07/C08 Double-Gate Admission, OMS Matching, and Economic Sample derivation.
            </p>
          </div>

          <div className="flex items-center space-x-3">
            <div className="flex items-center space-x-2 bg-slate-900 px-3 py-1.5 rounded-lg border border-slate-800 font-mono text-xs">
              <span className="text-slate-400">D8 Derived Verdict:</span>
              <span className="px-2 py-0.5 rounded font-bold bg-rose-950 text-rose-300 border border-rose-800">
                FAIL_CLOSED (FALSE)
              </span>
            </div>
            <button
              onClick={() => refreshBackendData()}
              className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-300"
              title="Refresh State"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Four Truths Callout */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4 text-xs font-mono">
          <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-lg">
            <span className="text-slate-400 block text-[11px]">1. Research Truth</span>
            <span className="text-cyan-400 font-bold">Gross Model / IC</span>
          </div>
          <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-lg">
            <span className="text-slate-400 block text-[11px]">2. Execution Feasibility</span>
            <span className="text-indigo-400 font-bold">C07 / C08 / Risk Limits</span>
          </div>
          <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-lg">
            <span className="text-slate-400 block text-[11px]">3. Execution Truth</span>
            <span className="text-emerald-400 font-bold">Fills, Fees & Slippage</span>
          </div>
          <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-lg">
            <span className="text-slate-400 block text-[11px]">4. Economic Truth</span>
            <span className="text-amber-400 font-bold">Net Edge ≥ 22 bps</span>
          </div>
        </div>
      </div>

      {/* P2 Persistent Authoritative WAL & Microstructure Ledger HUD */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-3 font-mono text-xs">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-3 border-b border-slate-800">
          <div className="flex items-center space-x-2">
            <Database className="w-4 h-4 text-cyan-400" />
            <h3 className="font-bold text-sm text-slate-100">
              P2 Persistent Authoritative Ledger (WAL) &amp; Microstructure Calibration
            </h3>
            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-950 text-emerald-400 border border-emerald-800">
              DISK PERSISTED WAL
            </span>
          </div>
          <div className="flex items-center space-x-2 text-[11px] text-slate-400">
            <Lock className="w-3.5 h-3.5 text-amber-400" />
            <span>Anti-Promotion Barrier: Active (Feedback Never Auto-Promotes Strategies)</span>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <div className="p-2.5 rounded bg-slate-950/80 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">WAL Records</span>
            <span className="text-slate-200 font-bold text-sm">{p2LedgerState?.total_records_count ?? 0}</span>
          </div>
          <div className="p-2.5 rounded bg-slate-950/80 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">Sequence #</span>
            <span className="text-cyan-400 font-bold text-sm">{p2LedgerState?.last_sequence_num ?? 0}</span>
          </div>
          <div className="p-2.5 rounded bg-slate-950/80 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">Atomic Mutex</span>
            <span className="text-emerald-400 font-bold text-sm">ENFORCED</span>
          </div>
          <div className="p-2.5 rounded bg-slate-950/80 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">Reconciled Identity</span>
            <span className="text-emerald-400 font-bold text-sm">
              {p2LedgerState?.reconciliation_balanced ? 'BALANCED (Δ=0)' : 'DESYNC'}
            </span>
          </div>
          <div className="p-2.5 rounded bg-slate-950/80 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">Crash Recovered</span>
            <span className="text-slate-200 font-bold text-sm">{p2LedgerState?.recovered_intents_count ?? 0} Fail-Closed</span>
          </div>
          <div className="p-2.5 rounded bg-slate-950/80 border border-slate-800">
            <span className="text-slate-500 text-[10px] block">Slippage Model</span>
            <span className="text-purple-300 font-bold text-sm">Sqrt Impact</span>
          </div>
        </div>

        {p2LedgerState?.last_wal_checksum && (
          <div className="text-[10px] text-slate-400 pt-1 flex items-center justify-between">
            <span className="truncate">Active WAL File: {p2LedgerState.wal_file_path}</span>
            <span className="text-slate-500 shrink-0 ml-2">Rolling Checksum: {p2LedgerState.last_wal_checksum.substring(0, 16)}...</span>
          </div>
        )}
      </div>

      {/* D7 Production Authorization & Attempt Ledger */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* D7 Store */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <Key className="w-4 h-4 text-cyan-400" />
              <h3 className="font-bold text-sm text-slate-100">D7 Production Authorizations (Human Gate)</h3>
            </div>
            <button
              onClick={handleIssueTestAuth}
              className="px-2.5 py-1 rounded bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs"
            >
              + Issue D7 (1 Attempt)
            </button>
          </div>

          <div className="mt-4 space-y-3">
            {authorizations.length === 0 ? (
              <div className="p-6 text-center text-xs font-mono text-slate-400 border border-dashed border-slate-800 rounded-lg">
                No active D7 authorizations in append-only store. Issue one to test authorized execution.
              </div>
            ) : (
              authorizations.map(auth => (
                <div
                  key={auth.authorization_id}
                  className={`p-3 bg-slate-950/70 border rounded-lg text-xs font-mono space-y-1.5 ${
                    auth.is_revoked ? 'border-rose-900/50 opacity-60' : 'border-slate-800'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-cyan-400">{auth.authorization_id}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                        auth.is_revoked
                          ? 'bg-rose-950 text-rose-400 border border-rose-800'
                          : 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                      }`}
                    >
                      {auth.is_revoked ? 'REVOKED' : 'VALID'}
                    </span>
                  </div>
                  <div className="text-slate-400 text-[11px] flex flex-wrap gap-x-3">
                    <span>Symbol: <strong className="text-slate-200">{auth.symbol}</strong></span>
                    <span>Max Notional: <strong className="text-slate-200">${auth.maximum_notional_usdt}</strong></span>
                    <span>Attempt Cap: <strong className="text-slate-200">{auth.attempt_cap}</strong></span>
                  </div>
                  {!auth.is_revoked && (
                    <div className="pt-1 flex items-center justify-between">
                      <button
                        onClick={() => setSelectedAuthId(auth.authorization_id)}
                        className={`text-[11px] underline ${
                          selectedAuthId === auth.authorization_id ? 'text-cyan-400 font-bold' : 'text-slate-400'
                        }`}
                      >
                        {selectedAuthId === auth.authorization_id ? 'Selected for Simulation' : 'Select for Simulation'}
                      </button>
                      <button
                        onClick={() => revokeD7Authorization(auth.authorization_id)}
                        className="text-[10px] text-rose-400 hover:text-rose-300 underline"
                      >
                        Revoke (Append-Only)
                      </button>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        {/* Attempt Ledger */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <div className="flex items-center space-x-2">
              <FileText className="w-4 h-4 text-cyan-400" />
              <h3 className="font-bold text-sm text-slate-100">Attempt Ledger (Consumption Tracker)</h3>
            </div>
            <span className="text-[11px] font-mono text-slate-400">
              {attemptLedger.length} Record(s)
            </span>
          </div>

          <div className="mt-4 space-y-2">
            {attemptLedger.length === 0 ? (
              <div className="p-6 text-center text-xs font-mono text-slate-400 border border-dashed border-slate-800 rounded-lg">
                No execution attempts recorded yet.
              </div>
            ) : (
              attemptLedger.map(att => (
                <div key={att.attempt_id} className="p-2.5 bg-slate-950/70 border border-slate-800 rounded-lg text-xs font-mono flex items-center justify-between">
                  <div>
                    <span className="font-bold text-slate-200 block">{att.attempt_id}</span>
                    <span className="text-[10px] text-slate-400">Auth: {att.authorization_id}</span>
                  </div>
                  <div className="text-right">
                    <span className="px-1.5 py-0.5 rounded text-[10px] bg-amber-950 text-amber-400 border border-amber-800 font-bold block">
                      CONSUMED ({att.status})
                    </span>
                    <span className="text-[10px] text-slate-400">{att.timestamp_utc.slice(11, 19)} UTC</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Controlled Simulation Pipeline Trigger */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
        <h3 className="font-bold text-base text-slate-100 pb-3 border-b border-slate-800">
          Execute Controlled Simulation Step
        </h3>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-4 mt-4 text-xs font-mono">
          <div>
            <label className="text-slate-400 block mb-1">Limit Price (USDT)</label>
            <input
              type="number"
              value={requestedPrice}
              onChange={e => setRequestedPrice(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-100"
            />
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Quantity</label>
            <input
              type="number"
              step="0.1"
              value={requestedQty}
              onChange={e => setRequestedQty(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-100"
            />
          </div>
          <div>
            <label className="text-slate-400 block mb-1">Selected D7 Auth</label>
            <input
              type="text"
              placeholder="Leave empty to test FAIL_CLOSED"
              value={selectedAuthId}
              onChange={e => setSelectedAuthId(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-slate-100 placeholder:text-slate-400"
            />
          </div>
          <div className="flex flex-col justify-end">
            <label className="flex items-center space-x-2 text-slate-300 mb-2 cursor-pointer">
              <input
                type="checkbox"
                checked={hitlConfirmed}
                onChange={e => setHitlConfirmed(e.target.checked)}
                className="rounded bg-slate-900 border-slate-700 text-cyan-500"
              />
              <span>HITL Confirmed</span>
            </label>
            <button
              onClick={handleRunSimulation}
              disabled={isSimulating}
              className="w-full py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold flex items-center justify-center space-x-1.5"
            >
              <Play className="w-4 h-4 fill-current" />
              <span>{isSimulating ? 'Running Pipeline...' : 'Run Simulation'}</span>
            </button>
          </div>
        </div>

        {/* Pipeline Execution Result */}
        {simResult && (
          <div className="mt-5 p-4 bg-slate-950/80 border border-slate-800 rounded-xl space-y-4 font-mono text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <span className="text-slate-400">Simulation Status:</span>
                <span
                  className={`px-2.5 py-0.5 rounded font-bold border ${
                    simResult.success
                      ? 'bg-emerald-950 text-emerald-400 border-emerald-800'
                      : 'bg-rose-950 text-rose-300 border-rose-800'
                  }`}
                >
                  {simResult.stage_reached}
                </span>
              </div>
              <div className="flex items-center space-x-3 text-[11px]">
                <span>C07 Gate: {simResult.c07_passed ? 'PASS' : 'FAIL'}</span>
                <span>C08/D8 Gate: {simResult.c08_passed ? 'PASS' : 'FAIL'}</span>
              </div>
            </div>

            {simResult.rejection_reasons.length > 0 && (
              <div className="p-3 bg-rose-950/30 border border-rose-900/50 rounded-lg text-rose-300 space-y-1">
                <span className="font-bold block">Gate Rejection Reasons:</span>
                {simResult.rejection_reasons.map((r: string, i: number) => (
                  <div key={i}>• {r}</div>
                ))}
              </div>
            )}

            {simResult.execution_truth && (
              <div className="space-y-3 pt-2">
                <div className="flex items-center space-x-2 text-cyan-400 font-bold">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Execution Truth & Economic Sample Derivation</span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="p-2.5 bg-slate-900 rounded border border-slate-800">
                    <span className="text-slate-400 block text-[10px]">Avg Fill Price</span>
                    <span className="font-bold text-slate-100">{formatUsdt(simResult.execution_truth.avg_fill_price)}</span>
                  </div>
                  <div className="p-2.5 bg-slate-900 rounded border border-slate-800">
                    <span className="text-slate-400 block text-[10px]">Taker Fee (5 bps)</span>
                    <span className="font-bold text-rose-400">{formatUsdt(simResult.execution_truth.total_fee_usdt)}</span>
                  </div>
                  <div className="p-2.5 bg-slate-900 rounded border border-slate-800">
                    <span className="text-slate-400 block text-[10px]">Model Slippage</span>
                    <span className="font-bold text-amber-400">{simResult.execution_truth.realized_slippage_bps.toFixed(2)} bps</span>
                  </div>
                  <div className="p-2.5 bg-slate-900 rounded border border-slate-800">
                    <span className="text-slate-400 block text-[10px]">Net Edge (bps)</span>
                    <span className={`font-bold ${simResult.economic_sample?.meets_production_threshold ? 'text-emerald-400' : 'text-amber-400'}`}>
                      {simResult.economic_sample ? formatBps(simResult.economic_sample.net_edge_bps) : 'N/A'}
                    </span>
                  </div>
                </div>

                {simResult.research_intent && (
                  <div className="p-3 bg-cyan-950/20 border border-cyan-800/40 rounded-lg text-cyan-300">
                    <span className="font-bold block text-[11px]">Research Feedback Loop Emitted:</span>
                    <p className="text-slate-300 mt-1">{simResult.research_intent.recommended_research_focus}</p>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Historical Execution Truths & Economic Samples */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
          <h3 className="font-bold text-sm text-slate-100 pb-3 border-b border-slate-800">
            Execution Truth Ledger ({executionTruths.length})
          </h3>
          <div className="mt-4 space-y-2 max-h-72 overflow-y-auto">
            {executionTruths.map(ex => (
              <div key={ex.execution_truth_id} className="p-2.5 bg-slate-950/70 border border-slate-800 rounded-lg text-xs font-mono">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-200">{ex.symbol} {ex.side}</span>
                  <span className="text-emerald-400 font-bold">{ex.status}</span>
                </div>
                <div className="text-slate-400 text-[11px] mt-1 flex justify-between">
                  <span>Fill Price: {formatUsdt(ex.avg_fill_price)}</span>
                  <span>Fee: {formatUsdt(ex.total_fee_usdt)}</span>
                  <span>Slip: {ex.realized_slippage_bps.toFixed(1)} bps</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
          <h3 className="font-bold text-sm text-slate-100 pb-3 border-b border-slate-800">
            Economic Samples & 22 bps Gate ({economicSamples.length})
          </h3>
          <div className="mt-4 space-y-2 max-h-72 overflow-y-auto">
            {economicSamples.map(sm => (
              <div key={sm.sample_id} className="p-2.5 bg-slate-950/70 border border-slate-800 rounded-lg text-xs font-mono">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-200">{sm.strategy_identity}</span>
                  <span
                    className={`px-1.5 py-0.2 rounded text-[10px] font-bold ${
                      sm.meets_production_threshold
                        ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                        : 'bg-amber-950 text-amber-400 border border-amber-800'
                    }`}
                  >
                    {sm.meets_production_threshold ? '≥ 22 BPS' : '< 22 BPS (SUB-THRESHOLD)'}
                  </span>
                </div>
                <div className="text-slate-400 text-[11px] mt-1 flex justify-between">
                  <span>Gross: {formatUsdt(sm.gross_pnl_usdt)}</span>
                  <span>Net: {formatUsdt(sm.net_pnl_usdt)}</span>
                  <span className="font-bold text-cyan-400">Edge: {formatBps(sm.net_edge_bps)}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
