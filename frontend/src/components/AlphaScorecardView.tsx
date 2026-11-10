import React, { useEffect, useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { AlphaHypothesis, MarketSymbol, RegimeType } from '../types';
import { formatBps, formatNum, formatPercent, isNum } from '../utils/math';
import { useI18n, type MessageKey } from '../i18n';
import { useCostModel } from '../hooks/useCostModel';
import { Plus, XCircle } from 'lucide-react';

import { StrategyLifecycleView } from './StrategyLifecycleView';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

const stages: { key: AlphaHypothesis['status']; label: MessageKey; tone: TagTone }[] = [
  { key: 'backlog', label: 'scorecard.stage.backlog', tone: 'neutral' },
  { key: 'validating', label: 'scorecard.stage.validating', tone: 'tide' },
  { key: 'passed', label: 'scorecard.stage.passed', tone: 'up' },
  { key: 'shadow', label: 'scorecard.stage.shadow', tone: 'sim' },
  { key: 'small_capital', label: 'scorecard.stage.small_capital', tone: 'warn' },
  { key: 'production', label: 'scorecard.stage.production', tone: 'up' },
  { key: 'killed', label: 'scorecard.stage.killed', tone: 'down' },
];

export const AlphaScorecardView: React.FC = () => {
  // Hypotheses come from the Alpha Lifecycle Ledger; the certification constants from the backend.
  const { hypotheses, hypothesesSource, promoteHypothesis, addAuditLog } = useSigForge();
  const { t } = useI18n();
  const standard = useCostModel()?.certification_standard ?? null;
  const num = (v: unknown): string | null => (isNum(v) ? String(v) : null);
  const [subTab, setSubTab] = useState<'lifecycle' | 'matrix'>('lifecycle');
  const [selectedHypo, setSelectedHypo] = useState<AlphaHypothesis | null>(hypotheses[0] ?? null);
  // The ledger answers after mount: select the first hypothesis once it arrives, drop a selection that left.
  useEffect(() => {
    if (!selectedHypo || !hypotheses.some(h => h.id === selectedHypo.id)) setSelectedHypo(hypotheses[0] ?? null);
  }, [hypotheses]);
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
    <div className="space-y-7">
      <ScreenHead
        title={t('scorecard.title')}
        lede={t('scorecard.subtitle')}
        actions={
          <button
            onClick={() => setShowNewHypoModal(true)}
            className="sf-btn sf-btn-primary"
          >
            <Plus className="w-4 h-4" aria-hidden="true" />
            <span>{t('scorecard.register')}</span>
          </button>
        }
      >
        {/* The standard every hypothesis is judged by */}
        <Readout label={t('scorecard.title')}>
          <ReadoutItem
            lead
            label={t('scorecard.inv.edgeTitle')}
            value={t('scorecard.inv.edgeValue', { version: standard?.rules_version })}
            note={t('scorecard.inv.edgeNote')}
          />
          <ReadoutItem
            label={t('scorecard.inv.oosTitle')}
            value={t('scorecard.inv.oosValue', { n: num(standard?.min_samples) })}
            note={t('scorecard.inv.oosNote')}
          />
          <ReadoutItem
            label={t('scorecard.inv.ciTitle')}
            value={t('scorecard.inv.ciValue', { dsr: num(standard?.dsr_min) })}
            note={t('scorecard.inv.ciNote', { trials: num(standard?.dsr_trials) })}
          />
          <ReadoutItem
            label={t('scorecard.inv.truthTitle')}
            value={t('scorecard.inv.truthValue')}
            note={t('scorecard.inv.truthNote')}
          />
        </Readout>
      </ScreenHead>

      {/* Subtab navigation: strategy lifecycle vs hypothesis scorecard */}
      <div className="sf-seg">
        <button
          onClick={() => setSubTab('lifecycle')}
          aria-pressed={subTab === 'lifecycle'}
        >
          {t('scorecard.tabLifecycle')}
        </button>

        <button
          onClick={() => setSubTab('matrix')}
          aria-pressed={subTab === 'matrix'}
        >
          {t('scorecard.tabMatrix')}
        </button>
      </div>

      {subTab === 'lifecycle' ? (
        <StrategyLifecycleView embedded />
      ) : (
        /* Main Split: Candidate Hypotheses and Detailed Scorecard Inspector */
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-7">
          {/* Left: Hypotheses List */}
          <Panel
            title={t('scorecard.registry', { n: filteredHypotheses.length })}
            className="lg:col-span-2"
            actions={
              <div className="flex items-center gap-2">
                <label htmlFor="scorecard-stage-filter" className="text-[13px] text-ink-3">{t('scorecard.stageFilter')}</label>
                <select
                  id="scorecard-stage-filter"
                  value={filterStage}
                  onChange={e => setFilterStage(e.target.value)}
                  className="sf-field w-auto"
                >
                  <option value="all">{t('scorecard.allStages')}</option>
                  {stages.map(s => (
                    <option key={s.key} value={s.key}>
                      {t(s.label)}
                    </option>
                  ))}
                </select>
              </div>
            }
          >
            {hypotheses.length === 0 && (
              <p className="sf-empty">{t('scorecard.empty', { source: hypothesesSource })}</p>
            )}
            <ul className="sf-rows">
              {filteredHypotheses.map(hypo => {
                const isSelected = selectedHypo?.id === hypo.id;
                const stageMeta = stages.find(s => s.key === hypo.status) || stages[0];

                return (
                  <li
                    key={hypo.id}
                    onClick={() => setSelectedHypo(hypo)}
                    onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSelectedHypo(hypo); } }}
                    role="button"
                    tabIndex={0}
                    aria-pressed={isSelected}
                    className={`py-3 px-3 -mx-3 cursor-pointer rounded-md transition-colors hover:bg-hover ${isSelected ? 'bg-tide-soft' : ''}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-x-2 min-w-0">
                        <span className="font-code text-[13px] text-tide break-all">{hypo.id}</span>
                        <span className="font-medium text-ink">{hypo.name}</span>
                      </div>
                      <Tag tone={stageMeta.tone}>{t(stageMeta.label)}</Tag>
                    </div>

                    <p className="text-xs text-ink-3 mt-1 line-clamp-1">{hypo.description}</p>

                    <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-ink-2 tabular-nums">
                      <span>{t('scorecard.target')}<strong className="font-medium text-ink">{hypo.targetSymbol ?? '--'}</strong> ({hypo.timeframe ?? '--'})</span>
                      <span>
                        {t('scorecard.netEdge')}
                        <strong className="font-medium text-ink">
                          {formatBps(hypo.scorecard.netEdgeBps)}
                        </strong>
                      </span>
                      <span>
                        {t('scorecard.oos')}<strong className="font-medium text-ink">{formatNum(hypo.scorecard.oosSamples, 0)}</strong>
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          </Panel>

          {/* Right: Selected Hypothesis Scorecard Inspector */}
          {selectedHypo && (
            <Panel
              title={selectedHypo.name}
              meta={
                <>
                  <span className="font-code text-tide break-all">{selectedHypo.id}</span>
                  <span className="ml-2">{t('scorecard.by', { author: selectedHypo.author })}</span>
                </>
              }
              className="space-y-4"
            >
              <p className="text-xs text-ink-3 leading-relaxed">{selectedHypo.description}</p>

              <div>
                <h4 className="sf-subhead mb-2">{t('scorecard.metrics')}</h4>
                <dl className="sf-kv">
                  <dt>{t('scorecard.ic')}</dt>
                  <dd>{formatNum(selectedHypo.scorecard.ic, 3)}</dd>
                  <dt>{t('scorecard.icir')}</dt>
                  <dd>{formatNum(selectedHypo.scorecard.ic_ir, 2)}</dd>
                  <dt>{t('scorecard.netExpected')}</dt>
                  <dd>{formatBps(selectedHypo.scorecard.netEdgeBps)}</dd>
                  <dt>{t('scorecard.oosCount')}</dt>
                  <dd className={isNum(selectedHypo.scorecard.oosSamples) && selectedHypo.scorecard.oosSamples >= 50 ? 'text-up' : 'text-warn'}>
                    {formatNum(selectedHypo.scorecard.oosSamples, 0)}{t('scorecard.min50')}
                  </dd>
                  <dt>{t('scorecard.sharpe')}</dt>
                  <dd>{formatNum(selectedHypo.scorecard.sharpeRatio, 2)}</dd>
                  <dt>{t('scorecard.maxDd')}</dt>
                  <dd className="text-down">{formatPercent(selectedHypo.scorecard.maxDrawdownPct)}</dd>
                  <dt>{t('scorecard.calmar')}</dt>
                  <dd>{formatNum(selectedHypo.scorecard.calmarRatio, 2)}</dd>
                  <dt>{t('scorecard.stability')}</dt>
                  <dd>{isNum(selectedHypo.scorecard.stability) ? `${(selectedHypo.scorecard.stability * 100).toFixed(0)}%` : '--'}</dd>
                  <dt>{t('scorecard.halfLife')}</dt>
                  <dd>{formatNum(selectedHypo.scorecard.decayHalfLifeHours, 0, t('scorecard.hours'))}</dd>
                </dl>
              </div>

              {/* Targeted Regimes */}
              <div>
                <h4 className="sf-subhead mb-2">{t('scorecard.regimes')}</h4>
                <div className="flex flex-wrap gap-1.5">
                  {selectedHypo.regimeTarget.map(r => (
                    <Tag key={r}>{r.replace('_', ' ')}</Tag>
                  ))}
                </div>
              </div>

              {/* Promotion Action */}
              <div>
                <button
                  onClick={() => promoteHypothesis(selectedHypo.id)}
                  title={t('safety.promotionExternalOnly')}
                  className="sf-btn sf-btn-secondary w-full"
                >
                  <span>{t('scorecard.promotion')}</span>
                </button>
              </div>
            </Panel>
          )}
        </div>
      )}

      {/* New Hypothesis Modal */}
      {showNewHypoModal && (
        <div className="fixed inset-0 z-50 bg-scrim backdrop-blur-[2px] flex items-center justify-center p-4">
          <div role="dialog" aria-modal="true" aria-label={t('scorecard.modal.title')} className="sf-panel max-w-md w-full max-h-full overflow-y-auto">
            <div className="flex items-center justify-between gap-3 mb-4">
              <h3>{t('scorecard.modal.title')}</h3>
              <button onClick={() => setShowNewHypoModal(false)} title={t('common.actions.close')} aria-label={t('common.actions.close')} className="sf-btn sf-btn-quiet sf-btn-sm">
                <XCircle className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>

            <form onSubmit={handleCreateHypo} className="space-y-4">
              <div>
                <label className="sf-label">{t('scorecard.modal.name')}</label>
                <input
                  type="text"
                  required
                  placeholder={t('scorecard.modal.namePlaceholder')}
                  value={newName}
                  onChange={e => setNewName(e.target.value)}
                  className="sf-field"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="sf-label">{t('scorecard.modal.symbol')}</label>
                  <select
                    value={newSymbol}
                    onChange={e => setNewSymbol(e.target.value as MarketSymbol)}
                    className="sf-field"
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
                  <label className="sf-label">{t('scorecard.modal.timeframe')}</label>
                  <select
                    value={newTimeframe}
                    onChange={e => setNewTimeframe(e.target.value)}
                    className="sf-field"
                  >
                    <option value="15m">15m</option>
                    <option value="1h">1h</option>
                    <option value="4h">4h</option>
                    <option value="1d">1d</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="sf-label">{t('scorecard.modal.rationale')}</label>
                <textarea
                  rows={3}
                  placeholder={t('scorecard.modal.rationalePlaceholder')}
                  value={newDesc}
                  onChange={e => setNewDesc(e.target.value)}
                  className="sf-field"
                ></textarea>
              </div>

              <div className="flex flex-wrap justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowNewHypoModal(false)}
                  className="sf-btn sf-btn-quiet"
                >
                  {t('scorecard.modal.cancel')}
                </button>
                <button
                  type="submit"
                  className="sf-btn sf-btn-action"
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
