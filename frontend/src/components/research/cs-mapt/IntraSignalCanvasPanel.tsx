import React from 'react';
import { ArrowRight, Info } from 'lucide-react';

import { useI18n } from '../../../i18n';
import { Panel } from '../../ui/Panel';
import { Tag } from '../../ui/Tag';
import { INTRA_VARIANTS } from './csMaptDomainMeta';

interface IntraSignalCanvasPanelProps {
  params: Record<string, unknown>;
  onUpdateParam: (paramId: string, val: unknown) => void;
  onJumpToGroup: (groupKey: string) => void;
  onJumpToParam?: (paramId: string) => void;
}

export const IntraSignalCanvasPanel: React.FC<IntraSignalCanvasPanelProps> = ({
  params,
  onUpdateParam,
  onJumpToGroup,
  onJumpToParam,
}) => {
  const { t, locale } = useI18n();
  const isEn = locale === 'en';
  const variant = String(params['intra.model'] ?? 'STRUCTURE');
  const currentVar = INTRA_VARIANTS.find(v => v.id === variant) ?? INTRA_VARIANTS[0];
  const isStructure = variant === 'STRUCTURE';

  const trend4h = Number(params['intra.trend_4h_bars'] ?? 6);
  const vpRolling = Boolean(params['intra.vp.rolling']);
  const vpVaPct = Number(params['intra.vp.value_area_pct'] ?? 0.7);
  const breakoutBuf = Number(params['intra.structure.breakout_atr_buffer'] ?? 0.0);
  const pullbackMax = Number(params['intra.structure.pullback_retracement_max'] ?? 0.8);
  const exitMode = String(params['intra.structure.exit_mode'] ?? 'FIXED_2R');
  const rrMultiple = Number(params['intra.structure.rr_multiple'] ?? 2.0);
  const stopAtrFloor = Number(params['intra.structure.stop_atr_floor'] ?? 0.5);
  const holdingBars = Number(params['intra.holding_horizon_hours'] ?? 24);
  const virtualEnabled = Boolean(params['intra.virtual.enable_serial_loss_filter']);
  const virtualThresh = Number(params['intra.virtual.serial_loss_k'] ?? 1);

  const stageActive = (stage: string) => (currentVar.activeStages as readonly string[]).includes(stage);
  const vpLabel = vpRolling ? t('csMaptWorkbench.intraCanvas.vpRolling') : t('csMaptWorkbench.intraCanvas.vpPriorDay');
  const focusParamOrGroup = (paramId: string, groupKey: string) => {
    if (onJumpToParam) onJumpToParam(paramId);
    else onJumpToGroup(groupKey);
  };

  return (
    <div className="space-y-3.5">
      <Panel
        title={t('csMaptWorkbench.intraCanvas.title')}
        meta={t('csMaptWorkbench.intraCanvas.meta')}
        badge={<Tag tone="sim">{t('csMaptWorkbench.intraCanvas.variantBadge', { variant })}</Tag>}
        marks
      >
        <div className="grid grid-cols-1 gap-2 md:grid-cols-3 mb-3" data-testid="intra-variant-switcher">
          {INTRA_VARIANTS.map(v => {
            const active = variant === v.id;
            return (
              <button
                key={v.id}
                type="button"
                onClick={() => onUpdateParam('intra.model', v.id)}
                className={`text-left border p-2.5 transition-colors cursor-pointer ${
                  active ? 'border-sim bg-sim-soft' : 'border-line bg-surface hover:bg-surface-sunk'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-[12.5px] font-medium ${active ? 'text-sim' : 'text-ink'}`}>
                    {isEn ? v.nameEn : v.nameZh}
                  </span>
                  {active && (
                    <Tag tone="sim" className="whitespace-nowrap shrink-0">
                      {t('csMaptWorkbench.intraCanvas.currentTag')}
                    </Tag>
                  )}
                </div>
                <p className="mt-1 text-[11.5px] text-ink-2 leading-snug">{isEn ? v.descEn : v.descZh}</p>
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-1 gap-2 lg:grid-cols-4" data-testid="intra-signal-chain">
          <button
            type="button"
            onClick={() => focusParamOrGroup('intra.trend_4h_bars', 'clock')}
            className={`text-left border p-2.5 transition-colors cursor-pointer ${
              stageActive('4h') ? 'border-sim bg-surface hover:bg-surface-sunk' : 'border-line bg-surface-sunk opacity-50'
            }`}
          >
            <div className="flex items-center justify-between gap-1.5">
              <span className="font-code text-[11px] font-semibold text-sim truncate">
                {t('csMaptWorkbench.intraCanvas.stage1Title')}
              </span>
              <Tag tone={stageActive('4h') ? 'up' : 'neutral'} className="whitespace-nowrap shrink-0">
                {stageActive('4h')
                  ? t('csMaptWorkbench.intraCanvas.enabledTag')
                  : t('csMaptWorkbench.intraCanvas.notCalledTag')}
              </Tag>
            </div>
            <div className="mt-1.5 text-[12px] text-ink">
              {t('csMaptWorkbench.intraCanvas.lookback4h', { bars: trend4h })}
            </div>
            <div className="mt-0.5 text-[11px] text-ink-3">{t('csMaptWorkbench.intraCanvas.stage1Hint')}</div>
          </button>

          <button
            type="button"
            onClick={() => focusParamOrGroup('intra.min_quote_24h', 'clock')}
            className={`text-left border p-2.5 transition-colors cursor-pointer ${
              stageActive('1h') ? 'border-sim bg-surface hover:bg-surface-sunk' : 'border-line bg-surface-sunk opacity-50'
            }`}
          >
            <div className="flex items-center justify-between gap-1.5">
              <span className="font-code text-[11px] font-semibold text-sim truncate">
                {t('csMaptWorkbench.intraCanvas.stage2Title')}
              </span>
              <Tag tone="up" className="whitespace-nowrap shrink-0">
                {t('csMaptWorkbench.intraCanvas.enabledTag')}
              </Tag>
            </div>
            <div className="mt-1.5 text-[12px] text-ink">{t('csMaptWorkbench.intraCanvas.stage2Main')}</div>
            <div className="mt-0.5 text-[11px] text-ink-3">
              {variant === 'CSMOM'
                ? t('csMaptWorkbench.intraCanvas.stage2HintCsmom')
                : t('csMaptWorkbench.intraCanvas.stage2HintTrend')}
            </div>
          </button>

          <button
            type="button"
            onClick={() =>
              focusParamOrGroup(
                isStructure ? 'intra.vp.value_area_pct' : 'intra.holding_horizon_hours',
                isStructure ? 'volume_profile' : 'holding',
              )
            }
            className={`text-left border p-2.5 transition-colors cursor-pointer ${
              stageActive('15m_vp')
                ? 'border-sim bg-surface hover:bg-surface-sunk'
                : 'border-line bg-surface-sunk opacity-50'
            }`}
          >
            <div className="flex items-center justify-between gap-1.5">
              <span className="font-code text-[11px] font-semibold text-sim truncate">
                {t('csMaptWorkbench.intraCanvas.stage3Title')}
              </span>
              <Tag tone={stageActive('15m_vp') ? 'up' : 'neutral'} className="whitespace-nowrap shrink-0">
                {stageActive('15m_vp')
                  ? t('csMaptWorkbench.intraCanvas.enabledTag')
                  : t('csMaptWorkbench.intraCanvas.skippedTag')}
              </Tag>
            </div>
            <div className="mt-1.5 text-[12px] text-ink">
              {isStructure ? (
                <>
                  {vpLabel} · VA <span className="font-code font-semibold">{(vpVaPct * 100).toFixed(0)}%</span>
                </>
              ) : (
                <span>{t('csMaptWorkbench.intraCanvas.stage3HoldFallback', { bars: holdingBars })}</span>
              )}
            </div>
            <div className="mt-0.5 text-[11px] text-ink-3">
              {isStructure
                ? t('csMaptWorkbench.intraCanvas.stage3HintStruct')
                : t('csMaptWorkbench.intraCanvas.stage3HintOther')}
            </div>
          </button>

          <button
            type="button"
            onClick={() =>
              focusParamOrGroup(
                isStructure ? 'intra.structure.exit_mode' : 'intra.baseline_exit_rule',
                isStructure ? 'structure' : 'holding',
              )
            }
            className="text-left border border-sim bg-surface hover:bg-surface-sunk p-2.5 transition-colors cursor-pointer"
          >
            <div className="flex items-center justify-between gap-1.5">
              <span className="font-code text-[11px] font-semibold text-sim truncate">
                {t('csMaptWorkbench.intraCanvas.stage4Title')}
              </span>
              <Tag tone="up" className="whitespace-nowrap shrink-0">
                {t('csMaptWorkbench.intraCanvas.enabledTag')}
              </Tag>
            </div>
            <div className="mt-1.5 text-[12px] text-ink">
              {isStructure ? (
                <>
                  {exitMode} · RR <span className="font-code font-semibold">{rrMultiple.toFixed(1)}R</span>
                </>
              ) : (
                <span>{t('csMaptWorkbench.intraCanvas.fixedHold', { bars: holdingBars })}</span>
              )}
            </div>
            <div className="mt-0.5 text-[11px] text-ink-3">
              {virtualEnabled
                ? t('csMaptWorkbench.intraCanvas.streakOn', { k: virtualThresh })
                : t('csMaptWorkbench.intraCanvas.streakOff')}
            </div>
          </button>
        </div>
      </Panel>

      <Panel
        title={t('csMaptWorkbench.intraCanvas.smTitle')}
        meta={
          isStructure
            ? t('csMaptWorkbench.intraCanvas.smMetaActive', {
                buf: breakoutBuf.toFixed(2),
                pb: (pullbackMax * 100).toFixed(1),
                sl: stopAtrFloor.toFixed(1),
                rr: rrMultiple.toFixed(1),
              })
            : t('csMaptWorkbench.intraCanvas.smMetaBypass', { variant })
        }
        badge={<Tag tone="neutral">{t('csMaptWorkbench.intraCanvas.smTeachingTag')}</Tag>}
      >
        <div className={`space-y-2.5 ${isStructure ? '' : 'opacity-55'}`}>
          <svg
            viewBox="0 0 760 104"
            className="w-full h-auto block border border-line bg-surface-sunk"
            role="img"
            aria-label="Causal swing structure state machine schematic"
          >
            <g className="cursor-pointer" onClick={() => focusParamOrGroup('intra.vp.value_area_pct', 'volume_profile')}>
              <rect x="16" y="18" width="150" height="66" fill="var(--color-surface)" stroke="var(--color-line-strong)" />
              <text x="28" y="38" fontSize="11.5" fontWeight="600" fill="var(--color-ink)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.intraCanvas.smIdleTitle')}
              </text>
              <text x="28" y="56" fontSize="10.5" fill="var(--color-ink-2)">
                {t('csMaptWorkbench.intraCanvas.smIdleSub')}
              </text>
              <text x="28" y="72" fontSize="10" fill="var(--color-ink-3)" fontFamily="var(--font-code)">
                {vpLabel} · VA={(vpVaPct * 100).toFixed(0)}%
              </text>
            </g>

            <line x1="166" y1="51" x2="206" y2="51" stroke="var(--color-sim)" strokeWidth="1.4" />
            <polygon points="206,47 214,51 206,55" fill="var(--color-sim)" />

            <g className="cursor-pointer" onClick={() => focusParamOrGroup('intra.structure.breakout_atr_buffer', 'structure')}>
              <rect x="214" y="18" width="156" height="66" fill="var(--color-surface)" stroke="var(--color-sim)" />
              <text x="226" y="38" fontSize="11.5" fontWeight="600" fill="var(--color-sim)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.intraCanvas.smImpulseTitle')}
              </text>
              <text x="226" y="56" fontSize="10.5" fill="var(--color-ink-2)">
                {t('csMaptWorkbench.intraCanvas.smImpulseSub')}
              </text>
              <text x="226" y="72" fontSize="10" fill="var(--color-ink-3)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.intraCanvas.smImpulseFoot', { buf: breakoutBuf.toFixed(2) })}
              </text>
            </g>

            <line x1="370" y1="51" x2="410" y2="51" stroke="var(--color-sim)" strokeWidth="1.4" />
            <polygon points="410,47 418,51 410,55" fill="var(--color-sim)" />

            <g className="cursor-pointer" onClick={() => focusParamOrGroup('intra.structure.pullback_retracement_max', 'structure')}>
              <rect x="418" y="18" width="156" height="66" fill="var(--color-surface)" stroke="var(--color-sim)" />
              <text x="430" y="38" fontSize="11.5" fontWeight="600" fill="var(--color-sim)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.intraCanvas.smPullbackTitle')}
              </text>
              <text x="430" y="56" fontSize="10.5" fill="var(--color-ink-2)">
                {t('csMaptWorkbench.intraCanvas.smPullbackSub')}
              </text>
              <text x="430" y="72" fontSize="10" fill="var(--color-ink-3)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.intraCanvas.smPullbackFoot', { pb: (pullbackMax * 100).toFixed(1) })}
              </text>
            </g>

            <line x1="574" y1="51" x2="606" y2="51" stroke="var(--color-up)" strokeWidth="1.4" />
            <polygon points="606,47 614,51 606,55" fill="var(--color-up)" />

            <g className="cursor-pointer" onClick={() => focusParamOrGroup('intra.structure.rr_multiple', 'structure')}>
              <rect x="614" y="18" width="130" height="66" fill="var(--color-up-soft)" stroke="var(--color-up)" />
              <text x="624" y="38" fontSize="11.5" fontWeight="600" fill="var(--color-up)" fontFamily="var(--font-code)">
                {t('csMaptWorkbench.intraCanvas.smSignalTitle')}
              </text>
              <text x="624" y="56" fontSize="10.5" fill="var(--color-ink-2)">
                {t('csMaptWorkbench.intraCanvas.smSignalSub', { sl: stopAtrFloor.toFixed(1) })}
              </text>
              <text x="624" y="72" fontSize="10" fill="var(--color-ink-3)" fontFamily="var(--font-code)">
                {exitMode} · {rrMultiple.toFixed(1)}R
              </text>
            </g>
          </svg>

          <div className="flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-ink-3">
            <span className="inline-flex items-center gap-1.5">
              <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{t('csMaptWorkbench.intraCanvas.smFooterNote')}</span>
            </span>
            <button type="button" className="sf-btn sf-btn-ghost sf-btn-sm" onClick={() => onJumpToGroup('structure')}>
              <span>{t('csMaptWorkbench.intraCanvas.smJumpBtn')}</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </Panel>
    </div>
  );
};
