import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Compass, Cpu, FlaskConical, PlayCircle } from 'lucide-react';

import { useI18n } from '../i18n';
import { ResearchOverviewView } from './ResearchOverviewView';
import { WorkflowOverview } from './WorkflowOverview';
import { CornerMarks } from './ui/CornerMarks';
import { Go } from './ui/Go';
import { Panel } from './ui/Panel';
import { Tag } from './ui/Tag';

/**
 * Unified system home (#/workflow): combines quick-start orientation (clarifying
 * factor research vs. strategy rules vs. live trading), the live 6-stage research
 * overview, and an on-demand collapsible architecture schematic.
 */
export const SystemHomeView: React.FC = () => {
  const { t } = useI18n();
  const [diagramOpen, setDiagramOpen] = useState(false);

  const cards = [
    {
      step: '01',
      title: t('app.home.step1Title'),
      badge: t('app.home.step1Badge'),
      desc: t('app.home.step1Desc'),
      to: '#/research/validation',
      cta: t('app.home.step1Cta'),
      icon: FlaskConical,
    },
    {
      step: '02',
      title: t('app.home.step2Title'),
      badge: t('app.home.step2Badge'),
      desc: t('app.home.step2Desc'),
      to: '#/models/backtests',
      cta: t('app.home.step2Cta'),
      icon: Cpu,
    },
    {
      step: '03',
      title: t('app.home.step3Title'),
      badge: t('app.home.step3Badge'),
      desc: t('app.home.step3Desc'),
      to: '#/trading/cockpit',
      cta: t('app.home.step3Cta'),
      icon: PlayCircle,
    },
  ];

  return (
    <div className="space-y-7">
      <Panel
        title={t('app.home.guideTitle')}
        meta={t('app.home.guideMeta')}
        badge={<Tag tone="tide"><Compass className="w-3 h-3 mr-1 inline" aria-hidden="true" />{t('app.home.guideBadge')}</Tag>}
        className="min-w-0"
        marks
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {cards.map(c => {
            const Icon = c.icon;
            return (
              <div key={c.step} className="group relative flex flex-col justify-between rounded-lg border border-border-1 bg-surface-2/40 p-4 space-y-3">
                <CornerMarks interactive />
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-code text-[12px] text-ink-4">
                      <Icon className="w-3.5 h-3.5 text-tide" aria-hidden="true" />
                      STEP {c.step}
                    </span>
                    <Tag>{c.badge}</Tag>
                  </div>
                  <h3 className="m-0 text-[14px] font-semibold text-ink">{c.title}</h3>
                  <p className="m-0 text-[12px] leading-relaxed text-ink-3">{c.desc}</p>
                </div>
                <div>
                  <Go to={c.to}>{c.cta}</Go>
                </div>
              </div>
            );
          })}
        </div>
      </Panel>

      <ResearchOverviewView />

      <Panel
        title={t('app.home.diagramTitle')}
        meta={t('app.home.diagramMeta')}
        actions={
          <button
            type="button"
            className="sf-btn sf-btn-secondary sf-btn-sm"
            aria-expanded={diagramOpen}
            onClick={() => setDiagramOpen(v => !v)}
          >
            {diagramOpen ? <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />}
            <span>{diagramOpen ? t('app.home.diagramClose') : t('app.home.diagramOpen')}</span>
          </button>
        }
        className="min-w-0"
        marks
      >
        {diagramOpen && <WorkflowOverview />}
      </Panel>
    </div>
  );
};
