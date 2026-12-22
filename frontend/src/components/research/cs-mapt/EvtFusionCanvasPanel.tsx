import React from 'react';
import { AlertTriangle, ArrowRight, Lock, ShieldCheck } from 'lucide-react';

import { useI18n } from '../../../i18n';
import { Panel } from '../../ui/Panel';
import { Tag } from '../../ui/Tag';
import { ARCHIVED_EVT_20261221_01 } from './csMaptDomainMeta';

interface EvtFusionCanvasPanelProps {
  mode: string;
  params: Record<string, unknown>;
  onUpdateParam: (paramId: string, val: unknown) => void;
  onModeChange: (nextMode: string) => void;
  onJumpToGroup: (groupKey: string) => void;
}

export const EvtFusionCanvasPanel: React.FC<EvtFusionCanvasPanelProps> = ({
  mode,
  params,
  onUpdateParam,
  onModeChange,
  onJumpToGroup,
}) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';
  const csShare = Number(params['evt.fusion.cs_risk_share'] ?? 0.6);
  const intraShare = Math.max(0, 1 - csShare);
  const csPreset = String(params['evt.fusion.cs_preset_id'] ?? 'cs_f1_f6_l2_baseline');
  const intraPreset = String(params['evt.fusion.intra_preset_id'] ?? 'intra_structure_2r');
  const initialCapital = Number(params['capital.initial_usdt'] ?? 100000);
  const portEsBudget = Number(params['risk.portfolio_es_budget'] ?? 0.03);
  const singleEsBudget = Number(params['evt.tail.single_symbol_es_budget'] ?? 0.01);
  const maxLevCap = Number(params['evt.tail.max_leverage_cap'] ?? 1.0);

  const enableEvtSizing = Boolean(params['evt.tail.enable_evt_sizing']);
  const enableProbGate = Boolean(params['evt.prob.enable_probability_gate']);
  const enableKelly = Boolean(params['evt.fusion.enable_kelly']);
  const enableBocpd = Boolean(params['evt.fusion.enable_regime_switch']);

  const isL1Calib = mode === 'L1_RISK_CALIBRATION';
  const isL2 = mode === 'L2';
  const activeOverlayNames = [
    enableEvtSizing ? 'EVT' : null,
    enableProbGate ? 'ProbGate' : null,
    enableBocpd ? 'BOCPD' : null,
  ].filter(Boolean) as string[];
  const anyAdvancedOn = activeOverlayNames.length > 0;

  const modules = [
    {
      name: t('csMaptWorkbench.evtCanvas.modEvt'),
      group: 'tail_risk',
      configured: true,
      enabled: isL1Calib || enableEvtSizing,
      activeInRun: isL1Calib || (isL2 && enableEvtSizing),
      evidenced: t('csMaptWorkbench.evtCanvas.modEvtEv'),
      evidencedTone: 'up' as const,
      toggleParam: isL2 ? 'evt.tail.enable_evt_sizing' : null,
      blocked: false,
    },
    {
      name: t('csMaptWorkbench.evtCanvas.modScen'),
      group: 'scenarios',
      configured: true,
      enabled: isL1Calib || enableEvtSizing,
      activeInRun: isL1Calib || (isL2 && enableEvtSizing),
      evidenced: t('csMaptWorkbench.evtCanvas.modScenEv'),
      evidencedTone: 'warn' as const,
      toggleParam: null,
      blocked: false,
    },
    {
      name: t('csMaptWorkbench.evtCanvas.modProb'),
      group: 'probability',
      configured: true,
      enabled: enableProbGate,
      activeInRun: isL2 && enableProbGate,
      evidenced: t('csMaptWorkbench.evtCanvas.modProbEv'),
      evidencedTone: 'neutral' as const,
      toggleParam: 'evt.prob.enable_probability_gate',
      blocked: false,
    },
    {
      name: t('csMaptWorkbench.evtCanvas.modBocpd'),
      group: 'bocpd',
      configured: true,
      enabled: enableBocpd,
      activeInRun: isL2 && enableBocpd,
      evidenced: t('csMaptWorkbench.evtCanvas.modBocpdEv'),
      evidencedTone: 'neutral' as const,
      toggleParam: 'evt.fusion.enable_regime_switch',
      blocked: false,
    },
    {
      name: t('csMaptWorkbench.evtCanvas.modKelly'),
      group: 'fusion',
      configured: false,
      enabled: enableKelly,
      activeInRun: false,
      evidenced: t('csMaptWorkbench.evtCanvas.modKellyEv'),
      evidencedTone: 'down' as const,
      toggleParam: 'evt.fusion.enable_kelly',
      blocked: true,
    },
  ];

  return (
    <div className="space-y-3.5">
      <Panel
        title={t('csMaptWorkbench.evtCanvas.title')}
        badge={
          <Tag tone={isL1Calib ? 'tide' : anyAdvancedOn ? 'sim' : 'warn'}>
            {isL1Calib
              ? t('csMaptWorkbench.evtCanvas.badgeL1')
              : anyAdvancedOn
                ? t('csMaptWorkbench.evtCanvas.badgeAblation')
                : t('csMaptWorkbench.evtCanvas.badgeBasic')}
          </Tag>
        }
        actions={
          <div className="sf-wb-seg">
            <button
              type="button"
              data-active={mode === 'L1_RISK_CALIBRATION'}
              onClick={() => onModeChange('L1_RISK_CALIBRATION')}
            >
              {t('csMaptWorkbench.evtCanvas.btnL1')}
            </button>
            <button type="button" data-active={mode === 'L2'} onClick={() => onModeChange('L2')}>
              {t('csMaptWorkbench.evtCanvas.btnL2')}
            </button>
          </div>
        }
        marks
      >
        {/* Compact actual execution pipeline strip */}
        <div
          className="mb-3 flex flex-wrap items-center gap-1.5 border border-line bg-surface-sunk px-3 py-1.5 text-[11.5px] font-code"
          data-testid="evt-execution-flow"
        >
          <span className="text-ink-3 font-sans">{t('csMaptWorkbench.evtCanvas.flowTitle')}</span>
          <span className="text-ink">{t('csMaptWorkbench.evtCanvas.flowStep1')}</span>
          <ArrowRight className="h-3 w-3 text-ink-3 shrink-0" aria-hidden="true" />
          <span className="text-sim font-semibold">{t('csMaptWorkbench.evtCanvas.flowStep2')}</span>
          <ArrowRight className="h-3 w-3 text-ink-3 shrink-0" aria-hidden="true" />
          <span className={anyAdvancedOn ? 'text-up font-semibold' : 'text-warn'}>
            {anyAdvancedOn
              ? t('csMaptWorkbench.evtCanvas.flowStep3Active', { modules: activeOverlayNames.join(' + ') })
              : t('csMaptWorkbench.evtCanvas.flowStep3Off')}
          </span>
        </div>

        {isL2 && !anyAdvancedOn && (
          <div
            className="mb-3 flex items-center gap-2 border border-warn-border bg-warn-soft/70 px-3 py-1.5 text-[12px] text-ink-2"
            data-testid="evt-basic-fusion-notice"
          >
            <AlertTriangle className="h-3.5 w-3.5 text-warn shrink-0" aria-hidden="true" />
            <span>{t('csMaptWorkbench.evtCanvas.basicInlineWarn')}</span>
          </div>
        )}

        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 mb-3">
          <div className="border border-line p-2.5 space-y-2">
            <div className="flex items-center justify-between text-[12px]">
              <span className="font-medium text-ink">{t('csMaptWorkbench.evtCanvas.subRefsTitle')}</span>
              <span className="font-code text-sim">
                CS {(csShare * 100).toFixed(0)}% / INTRA {(intraShare * 100).toFixed(0)}%
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 text-[12px]">
              <div>
                <div className="text-[11px] text-ink-3 mb-1">{t('csMaptWorkbench.evtCanvas.alpha1Label')}</div>
                <select
                  className="sf-input w-full text-[12px] py-1"
                  value={csPreset}
                  onChange={e => onUpdateParam('evt.fusion.cs_preset_id', e.target.value)}
                >
                  <option value="cs_f1_f6_l2_baseline">{t('csMaptWorkbench.evtCanvas.csPreset1')}</option>
                  <option value="cs_multiscale_ls">{t('csMaptWorkbench.evtCanvas.csPreset2')}</option>
                  <option value="cs_f1_only_lo">{t('csMaptWorkbench.evtCanvas.csPreset3')}</option>
                </select>
              </div>
              <div>
                <div className="text-[11px] text-ink-3 mb-1">{t('csMaptWorkbench.evtCanvas.alpha2Label')}</div>
                <select
                  className="sf-input w-full text-[12px] py-1"
                  value={intraPreset}
                  onChange={e => onUpdateParam('evt.fusion.intra_preset_id', e.target.value)}
                >
                  <option value="intra_structure_2r">{t('csMaptWorkbench.evtCanvas.intraPreset1')}</option>
                  <option value="intra_tsmom_baseline">{t('csMaptWorkbench.evtCanvas.intraPreset2')}</option>
                  <option value="intra_csmom_baseline">{t('csMaptWorkbench.evtCanvas.intraPreset3')}</option>
                </select>
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-[11px] text-ink-3 font-code">
                <span>{t('csMaptWorkbench.evtCanvas.shareMin')}</span>
                <span>{t('csMaptWorkbench.evtCanvas.shareCur', { pct: (csShare * 100).toFixed(0) })}</span>
                <span>80%</span>
              </div>
              <input
                type="range"
                aria-label="CS vs INTRA notional weight split"
                min={0.2}
                max={0.8}
                step={0.05}
                value={csShare}
                onChange={e => onUpdateParam('evt.fusion.cs_risk_share', Number(e.target.value))}
                className="w-full accent-[var(--color-sim)]"
              />
              <div className="flex h-2 w-full overflow-hidden border border-line">
                <div style={{ width: `${(csShare * 100).toFixed(1)}%`, backgroundColor: 'var(--color-tide)' }} />
                <div style={{ width: `${(intraShare * 100).toFixed(1)}%`, backgroundColor: 'var(--color-sim)' }} />
              </div>
            </div>
          </div>

          <div className="border border-line p-2.5" data-testid="evt-five-concepts-card">
            <div className="text-[12px] font-medium text-ink mb-1.5">
              {t('csMaptWorkbench.evtCanvas.fiveConceptsTitle')}
            </div>
            <div className="space-y-1 text-[11.5px]">
              <div className="flex justify-between border-b border-line-soft pb-1">
                <span className="text-ink-2">{t('csMaptWorkbench.evtCanvas.concept1')}</span>
                <span className="font-code text-ink">
                  CS {(csShare * 100).toFixed(0)}% · INTRA {(intraShare * 100).toFixed(0)}%
                </span>
              </div>
              <div className="flex justify-between border-b border-line-soft pb-1">
                <span className="text-ink-2">{t('csMaptWorkbench.evtCanvas.concept2')}</span>
                <span className="font-code text-ink">
                  {t('csMaptWorkbench.evtCanvas.concept2Val', { cap: initialCapital.toLocaleString() })}
                </span>
              </div>
              <div className="flex justify-between border-b border-line-soft pb-1">
                <span className="text-ink-2">{t('csMaptWorkbench.evtCanvas.concept3')}</span>
                <span className={`font-code ${enableEvtSizing ? 'text-up' : 'text-ink-3'}`}>
                  {(portEsBudget * 100).toFixed(2)}%
                  {!enableEvtSizing && t('csMaptWorkbench.evtCanvas.inactiveSuffix')}
                </span>
              </div>
              <div className="flex justify-between border-b border-line-soft pb-1">
                <span className="text-ink-2">{t('csMaptWorkbench.evtCanvas.concept4')}</span>
                <span className={`font-code ${enableEvtSizing ? 'text-up' : 'text-ink-3'}`}>
                  {(singleEsBudget * 100).toFixed(2)}%
                  {!enableEvtSizing && t('csMaptWorkbench.evtCanvas.inactiveSuffix')}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-ink-2">{t('csMaptWorkbench.evtCanvas.concept5')}</span>
                <span className="font-code text-ink">
                  {t('csMaptWorkbench.evtCanvas.concept5Val', {
                    lev: maxLevCap.toFixed(1),
                    cap: (initialCapital * maxLevCap).toLocaleString(),
                  })}
                </span>
              </div>
            </div>
          </div>
        </div>

        <div className="overflow-x-auto border border-line" data-testid="evt-module-status-matrix">
          <table className="sf-table text-[12px]">
            <thead>
              <tr>
                <th>{t('csMaptWorkbench.evtCanvas.colModule')}</th>
                <th className="text-center">{t('csMaptWorkbench.evtCanvas.colConfigured')}</th>
                <th className="text-center">{t('csMaptWorkbench.evtCanvas.colEnabled')}</th>
                <th className="text-center">{t('csMaptWorkbench.evtCanvas.colActive')}</th>
                <th>{t('csMaptWorkbench.evtCanvas.colEvidence')}</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colToggle')}</th>
              </tr>
            </thead>
            <tbody>
              {modules.map(m => (
                <tr key={m.name} className={m.activeInRun ? '' : 'opacity-70'}>
                  <td className="font-medium text-ink">{m.name}</td>
                  <td className="text-center font-code text-ink-2">
                    {m.configured ? t('csMaptWorkbench.evtCanvas.yes') : t('csMaptWorkbench.evtCanvas.no')}
                  </td>
                  <td className="text-center">
                    <Tag tone={m.enabled ? 'up' : 'neutral'}>
                      {m.enabled ? t('csMaptWorkbench.evtCanvas.onTag') : t('csMaptWorkbench.evtCanvas.offTag')}
                    </Tag>
                  </td>
                  <td className="text-center">
                    <Tag tone={m.activeInRun ? 'sim' : 'warn'}>
                      {m.activeInRun
                        ? t('csMaptWorkbench.evtCanvas.activeTag')
                        : t('csMaptWorkbench.evtCanvas.inactiveTag')}
                    </Tag>
                  </td>
                  <td>
                    <Tag tone={m.evidencedTone}>{m.evidenced}</Tag>
                  </td>
                  <td className="text-right whitespace-nowrap">
                    <div className="inline-flex items-center gap-2">
                      {m.toggleParam && !m.blocked && (
                        <label className="inline-flex items-center gap-1 cursor-pointer text-[11.5px]">
                          <input
                            type="checkbox"
                            checked={Boolean(params[m.toggleParam])}
                            onChange={e => onUpdateParam(m.toggleParam!, e.target.checked)}
                          />
                          <span>{t('csMaptWorkbench.evtCanvas.enableLabel')}</span>
                        </label>
                      )}
                      {m.blocked && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-down font-code">
                          <Lock className="h-3 w-3" aria-hidden="true" />
                          {t('csMaptWorkbench.evtCanvas.permBlocked')}
                        </span>
                      )}
                      <button
                        type="button"
                        className="sf-btn sf-btn-ghost sf-btn-sm"
                        onClick={() => onJumpToGroup(m.group)}
                      >
                        {t('csMaptWorkbench.evtCanvas.tuneBtn')}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel
        title={t('csMaptWorkbench.evtCanvas.archivedTitle')}
        meta={t('csMaptWorkbench.evtCanvas.archivedMeta')}
        badge={
          <Tag tone="up">
            <ShieldCheck className="h-3 w-3 inline mr-1" aria-hidden="true" />
            {t('csMaptWorkbench.evtCanvas.archivedBadge')}
          </Tag>
        }
      >
        <div className="overflow-x-auto">
          <table className="sf-table text-[11.5px]">
            <thead>
              <tr>
                <th>{t('csMaptWorkbench.evtCanvas.colCell')}</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colR02')}</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colR03')}</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colDelta')}</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colBeats')}</th>
                <th className="text-right">Kupiec</th>
                <th className="text-right">Christoffersen</th>
                <th className="text-right">{t('csMaptWorkbench.evtCanvas.colMeanXi')}</th>
              </tr>
            </thead>
            <tbody>
              {ARCHIVED_EVT_20261221_01.cells1h.map(c => (
                <tr key={c.labelEn}>
                  <td className="font-medium text-ink">{isEn ? c.labelEn : c.labelZh}</td>
                  <td className="font-code text-right text-ink-2">{c.r02Fz0.toFixed(3)}</td>
                  <td className="font-code text-right text-ink">{c.r03Fz0.toFixed(3)}</td>
                  <td className="font-code text-right text-up font-medium">{c.deltaFz0.toFixed(4)}</td>
                  <td className="font-code text-right text-up">{c.beatsR02}</td>
                  <td className="font-code text-right">{c.kupiec}</td>
                  <td className={`font-code text-right ${c.christoffersenWarn ? 'text-warn font-medium' : ''}`}>
                    {isEn ? c.christoffersenEn : c.christoffersenZh}
                  </td>
                  <td className="font-code text-right">{c.meanXi.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
};
