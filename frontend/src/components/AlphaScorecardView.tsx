import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { AlphaHypothesis, MarketSymbol, RegimeType } from '../types';
import { formatBps, formatNum, formatPercent, isNum } from '../utils/math';
import { useI18n, type MessageKey } from '../i18n';
import {
  BookOpen,
  CheckCircle2,
  XCircle,
  ArrowRight,
  ShieldAlert,
  Award,
  Layers,
  Sparkles,
  Plus,
  Filter,
  Check,
} from 'lucide-react';

import { StrategyLifecycleView } from './StrategyLifecycleView';

const stages: { key: AlphaHypothesis['status']; label: MessageKey; color: string }[] = [
  { key: 'backlog', label: 'scorecard.stage.backlog', color: 'border-slate-700 bg-slate-900/60 text-slate-400' },
  { key: 'validating', label: 'scorecard.stage.validating', color: 'border-blue-700 bg-blue-950/40 text-blue-400' },
  { key: 'passed', label: 'scorecard.stage.passed', color: 'border-emerald-700 bg-emerald-950/40 text-emerald-400' },
  { key: 'shadow', label: 'scorecard.stage.shadow', color: 'border-indigo-700 bg-indigo-950/40 text-indigo-400' },
  { key: 'small_capital', label: 'scorecard.stage.small_capital', color: 'border-amber-700 bg-amber-950/40 text-amber-400' },
  { key: 'production', label: 'scorecard.stage.production', color: 'border-emerald-500 bg-emerald-900/60 text-emerald-300' },
];

export const AlphaScorecardView: React.FC = () => {
  const { hypotheses, promoteHypothesis, addAuditLog } = useSigForge();
  const { t } = useI18n();
  const [subTab, setSubTab] = useState<'lifecycle' | 'matrix'>('lifecycle');
  const [selectedHypo, setSelectedHypo] = useState<AlphaHypothesis | null>(hypotheses[0]);
  const [filterStage, setFilterStage] = useState<string>('all');
  const [showNewHypoModal, setShowNewHypoModal] = useState<boolean>(false);

  // New hypo form state
  const [newName, setNewName] = useState('');
  const [newSymbol, setNewSymbol] = useState<MarketSymbol>('BTC/USDT');
  const [newTimeframe, setNewTimeframe] = useState('4h');
  const [newDesc, setNewDesc] = useState('');

  const filteredHypotheses = filterStage === 'all'
    ? hypotheses
    : hypotheses.filter(h => h.status === filterStage);

  const handleCreateHypo = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName) return;

    const id = `H-CUSTOM-${Date.now().toString(36).toUpperCase()}`;
    const newHypo: AlphaHypothesis = {
      id,
      name: newName,
      author: t('scorecard.author'),
      targetSymbol: newSymbol,
      timeframe: newTimeframe,
      description: newDesc || t('scorecard.defaultDesc'),
      // A new hypothesis is unvalidated: no metric is measured until a real
      // research run produces evidence, and no gate passes by default.
      status: 'backlog',
      regimeTarget: ['trending', 'ranging'],
      scorecard: {
        ic: null,
        ic_ir: null,
        netEdgeBps: null,
        oosSamples: null,
        sharpeRatio: null,
        maxDrawdownPct: null,
        calmarRatio: null,
        stability: null,
        decayHalfLifeHours: null,
      },
      gates: {
        edgeGatePassed: false,
        sampleGatePassed: false,
        confidenceGatePassed: false,
        regimeSlicedPassed: false,
      },
    };

    hypotheses.unshift(newHypo);
    setSelectedHypo(newHypo);
    setShowNewHypoModal(false);
    setNewName('');
    setNewDesc('');

    addAuditLog({
      level: 'INFO',
      plane: 'Evolution',
      message: t('scorecard.draftAudit', { id, name: newHypo.name, symbol: newSymbol }),
    });
  };

  return (
    <div className="space-y-6">
      {/* Governance Gate Protocol Header */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 rounded-lg bg-indigo-950/80 border border-indigo-800 text-indigo-400">
              <Award className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="font-extrabold text-base text-slate-100">
                  {t('scorecard.title')}
                </h2>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-950 text-cyan-400 border border-cyan-800">
                  {t('scorecard.standard')}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                {t('scorecard.subtitle')}
              </p>
            </div>
          </div>

          <button
            onClick={() => setShowNewHypoModal(true)}
            className="px-3.5 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-extrabold text-xs flex items-center space-x-1.5 shadow-md shadow-cyan-600/20 transition-all"
          >
            <Plus className="w-4 h-4 stroke-[3]" />
            <span>{t('scorecard.register')}</span>
          </button>
        </div>

        {/* Gate Invariants Checklist */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 mt-4 text-xs font-mono">
          <div className="bg-slate-950/80 p-3 rounded-lg border border-slate-800">
            <div className="text-[10px] text-slate-400 uppercase">{t('scorecard.inv.edgeTitle')}</div>
            <div className="font-bold text-slate-100 text-sm mt-0.5">{t('scorecard.inv.edgeValue')}</div>
            <div className="text-[11px] text-slate-400 mt-1">{t('scorecard.inv.edgeNote')}</div>
          </div>
          <div className="bg-slate-950/80 p-3 rounded-lg border border-slate-800">
            <div className="text-[10px] text-slate-400 uppercase">{t('scorecard.inv.oosTitle')}</div>
            <div className="font-bold text-slate-100 text-sm mt-0.5">{t('scorecard.inv.oosValue')}</div>
            <div className="text-[11px] text-slate-400 mt-1">{t('scorecard.inv.oosNote')}</div>
          </div>
          <div className="bg-slate-950/80 p-3 rounded-lg border border-slate-800">
            <div className="text-[10px] text-slate-400 uppercase">{t('scorecard.inv.ciTitle')}</div>
            <div className="font-bold text-slate-100 text-sm mt-0.5">{t('scorecard.inv.ciValue')}</div>
            <div className="text-[11px] text-slate-400 mt-1">{t('scorecard.inv.ciNote')}</div>
          </div>
          <div className="bg-slate-950/80 p-3 rounded-lg border border-slate-800">
            <div className="text-[10px] text-slate-400 uppercase">{t('scorecard.inv.truthTitle')}</div>
            <div className="font-bold text-slate-100 text-sm mt-0.5">{t('scorecard.inv.truthValue')}</div>
            <div className="text-[11px] text-slate-400 mt-1">{t('scorecard.inv.truthNote')}</div>
          </div>
        </div>
      </div>

      {/* Subtab navigation: strategy lifecycle vs hypothesis scorecard */}
      <div className="flex items-center space-x-2 border-b border-slate-800 pb-2">
        <button
          onClick={() => setSubTab('lifecycle')}
          className={`flex items-center space-x-2 px-4 py-2 rounded-lg text-xs font-bold transition-all ${
            subTab === 'lifecycle'
              ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/20'
              : 'bg-slate-900 text-slate-400 hover:text-slate-200 border border-slate-800'
          }`}
        >
          <Layers className="w-4 h-4" />
          <span>{t('scorecard.tabLifecycle')}</span>
        </button>

        <button
          onClick={() => setSubTab('matrix')}
          className={`flex items-center space-x-2 px-4 py-2 rounded-lg text-xs font-bold transition-all ${
            subTab === 'matrix'
              ? 'bg-cyan-600 text-slate-950 shadow-md shadow-cyan-600/20'
              : 'bg-slate-900 text-slate-400 hover:text-slate-200 border border-slate-800'
          }`}
        >
          <BookOpen className="w-4 h-4" />
          <span>{t('scorecard.tabMatrix')}</span>
        </button>
      </div>

      {subTab === 'lifecycle' ? (
        <StrategyLifecycleView />
      ) : (
        /* Main Split: Candidate Hypotheses Table & Detailed Scorecard Inspector */
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left: Hypotheses List */}
          <div className="lg:col-span-2 bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-800">
              <div className="flex items-center space-x-2">
                <BookOpen className="w-4 h-4 text-cyan-400" />
              <h3 className="font-extrabold text-sm text-slate-100">
                {t('scorecard.registry', { n: filteredHypotheses.length })}
              </h3>
            </div>

            {/* Filter by stage */}
            <div className="flex items-center space-x-1.5 text-xs font-mono">
              <span className="text-slate-400 text-[11px]">{t('scorecard.stageFilter')}</span>
              <select
                value={filterStage}
                onChange={e => setFilterStage(e.target.value)}
                className="bg-slate-900 border border-slate-800 rounded px-2 py-1 text-slate-200 focus:outline-none focus:border-cyan-500"
              >
                <option value="all">{t('scorecard.allStages')}</option>
                {stages.map(s => (
                  <option key={s.key} value={s.key}>
                    {t(s.label)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="space-y-2.5">
            {filteredHypotheses.map(hypo => {
              const isSelected = selectedHypo?.id === hypo.id;
              const stageMeta = stages.find(s => s.key === hypo.status) || stages[0];
              const meetsGates = isNum(hypo.scorecard.netEdgeBps) && hypo.scorecard.netEdgeBps >= 22
                && isNum(hypo.scorecard.oosSamples) && hypo.scorecard.oosSamples >= 50;

              return (
                <div
                  key={hypo.id}
                  onClick={() => setSelectedHypo(hypo)}
                  className={`p-3.5 rounded-xl border cursor-pointer transition-all ${
                    isSelected
                      ? 'bg-slate-900/90 border-cyan-500 shadow-md shadow-cyan-950/30'
                      : 'bg-slate-950/60 border-slate-800/80 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center space-x-2">
                      <span className="font-mono font-bold text-xs text-cyan-400">{hypo.id}</span>
                      <span className="font-extrabold text-sm text-slate-100">{hypo.name}</span>
                    </div>
                    <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${stageMeta.color}`}>
                      {t(stageMeta.label)}
                    </span>
                  </div>

                  <p className="text-xs text-slate-400 mt-1 line-clamp-1">{hypo.description}</p>

                  <div className="mt-3 flex flex-wrap items-center justify-between text-xs font-mono text-slate-300 pt-2 border-t border-slate-900">
                    <div className="flex items-center space-x-3">
                      <span>{t('scorecard.target')}<strong className="text-slate-200">{hypo.targetSymbol}</strong> ({hypo.timeframe})</span>
                      <span className="text-slate-600">|</span>
                      <span>
                        {t('scorecard.netEdge')}
                        <strong className={isNum(hypo.scorecard.netEdgeBps) && hypo.scorecard.netEdgeBps >= 22 ? 'text-emerald-400' : 'text-amber-400'}>
                          {formatBps(hypo.scorecard.netEdgeBps)}
                        </strong>
                      </span>
                      <span className="text-slate-600">|</span>
                      <span>
                        {t('scorecard.oos')}<strong className={isNum(hypo.scorecard.oosSamples) && hypo.scorecard.oosSamples >= 50 ? 'text-emerald-400' : 'text-slate-400'}>{formatNum(hypo.scorecard.oosSamples, 0)}</strong>
                      </span>
                    </div>

                    <div className="flex items-center space-x-1.5 text-[11px]">
                      {meetsGates ? (
                        <span className="flex items-center gap-1 text-emerald-400 font-bold">
                          <CheckCircle2 className="w-3.5 h-3.5" /> {t('scorecard.gateOk')}
                        </span>
                      ) : (
                        <span className="flex items-center gap-1 text-amber-400">
                          <ShieldAlert className="w-3.5 h-3.5" /> {t('scorecard.gateBlocked')}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right: Selected Hypothesis Scorecard Inspector */}
        {selectedHypo && (
          <div className="bg-[#0f172a] border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <div className="pb-3 border-b border-slate-800">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono font-bold text-cyan-400">{selectedHypo.id}</span>
                <span className="text-xs text-slate-400">{t('scorecard.by', { author: selectedHypo.author })}</span>
              </div>
              <h3 className="font-extrabold text-base text-slate-100 mt-0.5">{selectedHypo.name}</h3>
              <p className="text-xs text-slate-400 mt-2 leading-relaxed">{selectedHypo.description}</p>
            </div>

            {/* Scorecard Table */}
            <div className="space-y-2 text-xs font-mono">
              <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
                {t('scorecard.metrics')}
              </div>

              <div className="bg-slate-950 p-3 rounded-xl border border-slate-800 space-y-2">
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.ic')}</span>
                  <span className="font-bold text-slate-100">{formatNum(selectedHypo.scorecard.ic, 3)}</span>
                </div>
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.icir')}</span>
                  <span className="font-bold text-slate-100">{formatNum(selectedHypo.scorecard.ic_ir, 2)}</span>
                </div>
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.netExpected')}</span>
                  <span className={`font-bold ${isNum(selectedHypo.scorecard.netEdgeBps) && selectedHypo.scorecard.netEdgeBps >= 22 ? 'text-emerald-400' : 'text-amber-400'}`}>
                    {formatBps(selectedHypo.scorecard.netEdgeBps)}{t('scorecard.min22')}
                  </span>
                </div>
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.oosCount')}</span>
                  <span className={`font-bold ${isNum(selectedHypo.scorecard.oosSamples) && selectedHypo.scorecard.oosSamples >= 50 ? 'text-emerald-400' : 'text-amber-400'}`}>
                    {formatNum(selectedHypo.scorecard.oosSamples, 0)}{t('scorecard.min50')}
                  </span>
                </div>
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.sharpe')}</span>
                  <span className="font-bold text-cyan-400">{formatNum(selectedHypo.scorecard.sharpeRatio, 2)}</span>
                </div>
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.maxDd')}</span>
                  <span className="font-bold text-rose-400">{formatPercent(selectedHypo.scorecard.maxDrawdownPct)}</span>
                </div>
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.calmar')}</span>
                  <span className="font-bold text-slate-100">{formatNum(selectedHypo.scorecard.calmarRatio, 2)}</span>
                </div>
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.stability')}</span>
                  <span className="font-bold text-slate-100">{isNum(selectedHypo.scorecard.stability) ? `${(selectedHypo.scorecard.stability * 100).toFixed(0)}%` : '--'}</span>
                </div>
                <div className="flex justify-between items-center py-0.5">
                  <span className="text-slate-400">{t('scorecard.halfLife')}</span>
                  <span className="font-bold text-slate-300">{formatNum(selectedHypo.scorecard.decayHalfLifeHours, 0, t('scorecard.hours'))}</span>
                </div>
              </div>
            </div>

            {/* Targeted Regimes */}
            <div>
              <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">
                {t('scorecard.regimes')}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {selectedHypo.regimeTarget.map(r => (
                  <span
                    key={r}
                    className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-slate-900 border border-slate-800 text-slate-300 uppercase"
                  >
                    {r.replace('_', ' ')}
                  </span>
                ))}
              </div>
            </div>

            {/* Promotion Action */}
            <div className="pt-2">
              <button
                onClick={() => promoteHypothesis(selectedHypo.id)}
                title={t('safety.promotionExternalOnly')}
                className="w-full py-2.5 rounded-xl text-xs font-extrabold font-mono bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition-all flex items-center justify-center space-x-1.5"
              >
                <span>{t('scorecard.promotion')}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
      )}

      {/* New Hypothesis Modal */}
      {showNewHypoModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-xl max-w-md w-full p-6 shadow-2xl">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
              <h3 className="font-extrabold text-base text-slate-100">{t('scorecard.modal.title')}</h3>
              <button onClick={() => setShowNewHypoModal(false)} title={t('common.actions.close')} aria-label={t('common.actions.close')} className="text-slate-400 hover:text-slate-200">
                <XCircle className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateHypo} className="space-y-4 text-xs font-mono">
              <div>
                <label className="block text-slate-400 mb-1">{t('scorecard.modal.name')}</label>
                <input
                  type="text"
                  required
                  placeholder={t('scorecard.modal.namePlaceholder')}
                  value={newName}
                  onChange={e => setNewName(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-3 py-2 text-slate-100 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 mb-1">{t('scorecard.modal.symbol')}</label>
                  <select
                    value={newSymbol}
                    onChange={e => setNewSymbol(e.target.value as MarketSymbol)}
                    className="w-full bg-slate-950 border border-slate-800 rounded px-2.5 py-2 text-slate-100 focus:outline-none focus:border-cyan-500"
                  >
                    <option value="BTC/USDT">BTC/USDT</option>
                    <option value="ETH/USDT">ETH/USDT</option>
                    <option value="SOL/USDT">SOL/USDT</option>
                    <option value="BNB/USDT">BNB/USDT</option>
                    <option value="DOGE/USDT">DOGE/USDT</option>
                    <option value="XRP/USDT">XRP/USDT</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">{t('scorecard.modal.timeframe')}</label>
                  <select
                    value={newTimeframe}
                    onChange={e => setNewTimeframe(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded px-2.5 py-2 text-slate-100 focus:outline-none focus:border-cyan-500"
                  >
                    <option value="15m">15m</option>
                    <option value="1h">1h</option>
                    <option value="4h">4h</option>
                    <option value="1d">1d</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-slate-400 mb-1">{t('scorecard.modal.rationale')}</label>
                <textarea
                  rows={3}
                  placeholder={t('scorecard.modal.rationalePlaceholder')}
                  value={newDesc}
                  onChange={e => setNewDesc(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded px-3 py-2 text-slate-100 focus:outline-none focus:border-cyan-500"
                ></textarea>
              </div>

              <div className="flex justify-end space-x-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowNewHypoModal(false)}
                  className="px-4 py-2 rounded text-slate-400 hover:bg-slate-800"
                >
                  {t('scorecard.modal.cancel')}
                </button>
                <button
                  type="submit"
                  className="px-5 py-2 rounded bg-cyan-600 text-slate-950 font-bold hover:bg-cyan-500"
                >
                  {t('scorecard.modal.submit')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
