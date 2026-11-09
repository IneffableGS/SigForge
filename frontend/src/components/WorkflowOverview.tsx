import React, { useLayoutEffect, useRef } from 'react';
import { Activity, ArrowRight, ChevronDown, Database, Layers, ScanSearch, ShieldCheck, type LucideIcon } from 'lucide-react';

import { useI18n, type MessageKey } from '../i18n';
import { SimBadge } from './ui/SimBadge';
import { DATA_LOOP, OVERVIEW_LINKS, PANEL_H, PANEL_W, pctX, pctY } from '../utils/workflowOverview';

// 工作流总览（#/workflow）：主线的只读阅读页（DESIGN.md "Workflow Overview"）。
// 没有任何下单、批准或改变风险的控件；链接只跳到已有的工作台；插图不是数据。

type CardId = 'data' | 'research' | 'portfolio' | 'execution';

interface CardSpec {
  id: CardId;
  stage: number;
  icon: LucideIcon;
  span: 'row' | 'half';
  mirror?: boolean;
  Panel: React.FC;
}

const EASE = 'cubic-bezier(0.22, 1, 0.36, 1)';
const RISE: Keyframe[] = [
  { opacity: 0, transform: 'translateY(8px)' },
  { opacity: 1, transform: 'none' },
];

const chip = 'inline-flex items-center gap-1 px-2 py-0.5 rounded-md ring-1 font-semibold whitespace-nowrap';

const DataPanel: React.FC = () => {
  const { t } = useI18n();
  const ring = { x: 260, y: 160, r: 30 };
  return (
    <div className="sf-ov-panel" role="img" aria-label={t('overview.data.panel.label')}>
      <div className="sf-ov-art" aria-hidden="true">
        <svg className="absolute inset-0 w-full h-full" viewBox={`0 0 ${PANEL_W} ${PANEL_H}`} fill="none">
          <path
            className="sf-ov-draw"
            pathLength={1}
            d={`M${DATA_LOOP.map((n) => `${n.x} ${n.y}`).join(' L')} Z`}
            stroke="#9aa6b5"
            strokeWidth={1.5}
            strokeLinejoin="round"
          />
          <circle cx={ring.x} cy={ring.y} r={ring.r} fill="#ffffff" stroke="#d2dae4" strokeWidth={1.5} />
        </svg>
        <div
          className="absolute -translate-x-1/2 -translate-y-1/2 text-ink-3"
          style={{ left: pctX(ring.x), top: pctY(ring.y) }}
        >
          <Database className="w-4 h-4" strokeWidth={1.8} />
        </div>
        <div
          className="sf-ov-wide absolute -translate-x-1/2 sf-ov-xs font-code text-ink-4"
          style={{ left: pctX(ring.x), top: pctY(ring.y + ring.r + 6) }}
        >
          daily_bars.db
        </div>
        {DATA_LOOP.map((n) => (
          <div
            key={n.key}
            className="absolute -translate-x-1/2 -translate-y-1/2 rounded-lg bg-surface ring-1 ring-line shadow-xs px-2.5 py-1.5 text-center"
            style={{ left: pctX(n.x), top: pctY(n.y) }}
          >
            <div className="sf-ov-sm font-semibold text-ink whitespace-nowrap">{t(`overview.data.panel.${n.key}` as MessageKey)}</div>
            <div className="sf-ov-wide sf-ov-xs font-code text-ink-4 whitespace-nowrap">{n.script}</div>
          </div>
        ))}
      </div>
    </div>
  );
};

const ResearchPanel: React.FC = () => {
  const { t } = useI18n();
  const rows = ['sample', 'net', 'oos'] as const;
  const states = [
    { code: 'PASS', cls: 'bg-emerald-950 text-emerald-400 ring-emerald-800' },
    { code: 'INSUFFICIENT', cls: 'bg-amber-950 text-amber-400 ring-amber-800' },
    { code: 'NOT_RUN', cls: 'bg-slate-900 text-slate-400 ring-slate-800' },
  ];
  return (
    <div className="sf-ov-panel" role="img" aria-label={t('overview.research.panel.label')}>
      <div className="sf-ov-flow" aria-hidden="true">
        <div className="flex items-center gap-3 rounded-lg bg-surface ring-1 ring-line-strong px-3 py-2 min-w-0">
          <span className="sf-ov-xs text-ink-4 shrink-0">{t('overview.research.panel.hypothesis')}</span>
          <span className="sf-ov-sm font-code text-ink flex-1 min-w-0 truncate">H-LOWVOL-1W</span>
          <ChevronDown className="w-3.5 h-3.5 text-ink-4 shrink-0" strokeWidth={1.8} />
        </div>
        <div className="flex items-center justify-between gap-2 rounded-lg bg-ink px-3 py-2 text-slate-950 sf-ov-sm font-semibold shadow-md">
          <span className="truncate">{t('overview.research.panel.run')}</span>
          <ArrowRight className="w-3.5 h-3.5 shrink-0" strokeWidth={1.8} />
        </div>
        <div className="rounded-lg bg-surface/70 ring-1 ring-line divide-y divide-line">
          {rows.map((r) => (
            <div key={r} className="sf-ov-row flex items-center justify-between gap-3 px-3 sf-ov-xs">
              <span className="text-ink-3 truncate">{t(`overview.research.panel.${r}`)}</span>
              <span className="text-ink-4 shrink-0">--</span>
            </div>
          ))}
        </div>
        <div className="sf-ov-wide flex flex-wrap gap-1.5">
          {states.map((s) => (
            <span key={s.code} className={`${chip} sf-ov-xs ${s.cls}`}>{s.code}</span>
          ))}
        </div>
      </div>
    </div>
  );
};

const PortfolioPanel: React.FC = () => {
  const { t } = useI18n();
  const steps = [
    { x: 110, y: 250, place: t('overview.portfolio.panel.demo'), tier: 0, sim: true },
    { x: 250, y: 170, place: t('overview.portfolio.panel.mainnet'), tier: 1, sim: false },
    { x: 400, y: 90, place: t('overview.portfolio.panel.mainnet'), tier: 2, sim: false },
  ];
  return (
    <div className="sf-ov-panel" role="img" aria-label={t('overview.portfolio.panel.label')}>
      <div className="sf-ov-art" aria-hidden="true">
        <svg className="absolute inset-0 w-full h-full" viewBox={`0 0 ${PANEL_W} ${PANEL_H}`} fill="none">
          <path
            className="sf-ov-draw"
            pathLength={1}
            d="M40 250 H180 V170 H320 V90 H480"
            stroke="#536176"
            strokeWidth={1.5}
            strokeLinejoin="round"
          />
          {[
            [40, 250],
            [180, 170],
            [320, 90],
          ].map(([x, y]) => (
            <circle key={`${x}`} cx={x} cy={y} r={3.5} fill="#ffffff" stroke="#536176" strokeWidth={1.5} />
          ))}
        </svg>
        {steps.map((s) => (
          <div
            key={s.tier}
            className="absolute -translate-x-1/2 -translate-y-full pb-1.5 text-center"
            style={{ left: pctX(s.x), top: pctY(s.y) }}
          >
            <div className="sf-ov-sm font-semibold text-ink whitespace-nowrap">{s.place}</div>
            <div className="flex items-center justify-center gap-1.5 sf-ov-xs text-ink-4 whitespace-nowrap">
              <span>{t('overview.portfolio.panel.tier', { n: s.tier })}</span>
              {s.sim && <SimBadge />}
            </div>
          </div>
        ))}
        <div className="absolute inset-x-0 bottom-[7%] flex flex-wrap justify-center gap-1.5 px-3">
          {(['s1', 's2', 's4'] as const).map((k) => (
            <span key={k} className={`${chip} sf-ov-xs bg-surface text-ink-2 ring-line`}>
              {t(`overview.portfolio.panel.${k}`)}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
};

const ExecutionPanel: React.FC = () => {
  const { t } = useI18n();
  const runs = [
    { env: t('overview.execution.panel.envDemo'), envCls: 'bg-amber-950 text-amber-400 ring-amber-800', what: t('overview.execution.panel.rebalance'), when: t('overview.execution.panel.weekly') },
    { env: t('overview.execution.panel.envMainnet'), envCls: 'bg-rose-950 text-rose-400 ring-rose-800', what: t('overview.execution.panel.rebalance'), when: t('overview.execution.panel.weekly') },
    { env: null, envCls: '', what: t('overview.execution.panel.monitor'), when: t('overview.execution.panel.every5') },
  ];
  return (
    <div className="sf-ov-panel" role="img" aria-label={t('overview.execution.panel.label')}>
      <div className="sf-ov-flow" aria-hidden="true">
        <div className="relative">
          <span className="sf-ov-grow absolute left-[14px] top-3 bottom-3 w-px bg-slate-700" />
          <ul className="relative sf-ov-stack">
            {runs.map((r, i) => (
              <li key={i} className="sf-ov-row flex items-center gap-2.5 rounded-lg bg-surface ring-1 ring-line shadow-xs pl-2.5 pr-3 min-w-0">
                <span className="w-2 h-2 shrink-0 rounded-full bg-slate-600 ring-2 ring-surface" />
                {r.env ? (
                  <span className={`${chip} sf-ov-xs ${r.envCls}`}>{r.env}</span>
                ) : (
                  <Activity className="w-3.5 h-3.5 shrink-0 text-ink-3" strokeWidth={1.8} />
                )}
                <span className="sf-ov-sm text-ink-2 flex-1 min-w-0 truncate">{r.what}</span>
                <span className="sf-ov-xs text-ink-4 shrink-0">{r.when}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className={`${chip} sf-ov-xs bg-surface text-ink-3 ring-line`}>
            <ShieldCheck className="w-3 h-3" strokeWidth={1.8} />
            {t('overview.execution.panel.scope')}
          </span>
          <span className="sf-ov-wide sf-ov-xs font-code text-ink-4 [overflow-wrap:anywhere]">
            plans/&lt;id&gt;.json → ledger.jsonl → {t('overview.execution.panel.receipt')}
          </span>
        </div>
      </div>
    </div>
  );
};

const CARDS: CardSpec[] = [
  { id: 'data', stage: 1, icon: Database, span: 'row', Panel: DataPanel },
  { id: 'research', stage: 2, icon: ScanSearch, span: 'half', Panel: ResearchPanel },
  { id: 'portfolio', stage: 3, icon: Layers, span: 'half', Panel: PortfolioPanel },
  { id: 'execution', stage: 4, icon: ShieldCheck, span: 'row', mirror: true, Panel: ExecutionPanel },
];

/**
 * One entrance for the page: the title lines rise first, then each card as it nears the viewport
 * (90 ms apart), and its strokes draw once. Cards already on screen start before the first paint;
 * everything is visible by default, and nothing moves under reduced motion.
 */
function useEntrance(root: React.RefObject<HTMLElement | null>) {
  useLayoutEffect(() => {
    const el = root.current;
    if (!el || typeof el.animate !== 'function') return;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;

    el.querySelectorAll<HTMLElement>('[data-ov-rise]').forEach((node, i) => {
      node.animate(RISE, { duration: 320, delay: i * 90, easing: EASE, fill: 'backwards' });
    });
    const reveal = (card: HTMLElement, order: number) => {
      card.dataset.reveal = 'run';
      card.animate(RISE, { duration: 320, delay: 180 + order * 90, easing: EASE, fill: 'backwards' });
    };
    const cards = Array.from(el.querySelectorAll<HTMLElement>('.sf-ov-card'));
    const later: HTMLElement[] = [];
    let order = 0;
    for (const card of cards) {
      if (card.getBoundingClientRect().top < window.innerHeight) reveal(card, order++);
      else {
        card.dataset.reveal = 'pending';
        later.push(card);
      }
    }
    if (!later.length) return;
    if (typeof IntersectionObserver === 'undefined') {
      later.forEach((card) => reveal(card, 0));
      return;
    }
    // Start a little before a card scrolls in, so it never jumps from visible to hidden.
    const io = new IntersectionObserver(
      (entries) => {
        entries
          .filter((e) => e.isIntersecting)
          .forEach((e, i) => {
            reveal(e.target as HTMLElement, i);
            io.unobserve(e.target);
          });
      },
      { rootMargin: '0px 0px 12% 0px' },
    );
    later.forEach((card) => io.observe(card));
    return () => io.disconnect();
  }, [root]);
}

export const WorkflowOverview: React.FC = () => {
  const { t } = useI18n();
  const root = useRef<HTMLElement>(null);
  useEntrance(root);

  return (
    <section ref={root} aria-labelledby="sf-ov-title" className="pt-4 pb-2 space-y-8">
      <header className="text-center px-2">
        <h1 id="sf-ov-title" className="text-[28px] leading-[1.25] font-black tracking-[-0.025em] [text-wrap:balance]">
          {/* Phrases rise one after another (Chinese is not split into words). */}
          <span className="block">
            <span data-ov-rise className="inline-block text-ink">{t('overview.title.brand')}</span>{' '}
            <span data-ov-rise className="inline-block text-ink-3">{t('overview.title.lead')}</span>
          </span>
          <span data-ov-rise className="inline-block text-ink-3">{t('overview.title.tail')}</span>
        </h1>
        <p data-ov-rise className="mt-3 text-xs text-ink-3">{t('overview.note')}</p>
        <div data-ov-rise className="mt-5 flex flex-wrap justify-center gap-2">
          <a
            href={OVERVIEW_LINKS.primary}
            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-ink text-slate-950 text-xs font-semibold shadow-md hover:bg-ink-2 transition-colors"
          >
            {t('overview.primary')}
            <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.8} />
          </a>
          <a
            href={OVERVIEW_LINKS.secondary}
            className="inline-flex items-center px-4 py-1.5 rounded-full bg-surface text-ink text-xs font-semibold ring-1 ring-line hover:ring-line-strong hover:bg-inset transition-colors"
          >
            {t('overview.secondary')}
          </a>
        </div>
      </header>

      <div className="sf-ov-bento">
        <div className="sf-ov-grid">
          {CARDS.map((c) => {
            const Icon = c.icon;
            return (
              <article
                key={c.id}
                aria-labelledby={`sf-ov-${c.id}`}
                data-span={c.span}
                data-mirror={c.mirror ? '' : undefined}
                className="sf-ov-card bg-surface border border-line rounded-xl shadow-xl p-5 hover:border-line-strong transition-colors"
              >
                <div className="sf-ov-card-in">
                  <c.Panel />
                  <div className="min-w-0">
                    <h2 id={`sf-ov-${c.id}`} className="flex items-center gap-2 text-[18px] leading-[1.556] font-extrabold text-ink">
                      <Icon className="w-4 h-4 text-ink-3 shrink-0" strokeWidth={1.8} aria-hidden="true" />
                      {t(`overview.${c.id}.title` as MessageKey)}
                    </h2>
                    <p className="mt-1.5 max-w-[72ch] text-xs leading-5 text-ink-3">{t(`overview.${c.id}.desc` as MessageKey)}</p>
                    <ol className="mt-4 space-y-2">
                      {(['p1', 'p2', 'p3'] as const).map((p, i) => (
                        <li key={p} className="flex gap-3 text-xs leading-5 text-ink-2">
                          <span className="w-7 shrink-0 text-[11px] font-semibold text-ink-4">{`${c.stage}.${i + 1}`}</span>
                          <span className="min-w-0">{t(`overview.${c.id}.${p}` as MessageKey)}</span>
                        </li>
                      ))}
                    </ol>
                    <a
                      href={OVERVIEW_LINKS[c.id]}
                      className="mt-5 inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-line text-ink text-xs font-semibold hover:bg-line-strong transition-colors"
                    >
                      {t(`overview.${c.id}.link` as MessageKey)}
                      <ArrowRight className="w-3.5 h-3.5" strokeWidth={1.8} />
                    </a>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
};
