import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import proposal from '../../../../../config/research/cs_mapt_experiments.json';
import { getLocale, setLocale } from '../../../i18n';
import { emptyIntradayDraft } from '../../../utils/intradaySpecs';
import { parseRoute } from '../../../utils/routes';
import {
  filterIntradayChoices,
  profile,
  resolveResearchScope,
} from '../../../utils/researchScope';
import { ResearchScopeLink, ResearchScopeWorkbench } from '../ResearchScopeWorkbench';

describe('Research scope projection', () => {
  it('keeps only the retained strategy and the one family in the active list', () => {
    expect(profile.active_strategy_ids).toEqual([
      'divergence_reversal', 'CS-MAPT-EVT', 'CS-MAPT-CS', 'CS-MAPT-INTRA',
    ]);
    expect(profile.retained).toEqual({ strategy_id: 'divergence_reversal', version: '2.0' });
    expect(profile.retained.strategy_id).toBe(emptyIntradayDraft().strategy_id);
    expect(profile.controls).toEqual(['CS-MFMT', 'Gianluca', 'TSMOM', 'CSMOM', 'equal_weight', 'cash']);
    expect(profile.other_research_scope).toBe('PAUSED');
    expect(profile.unchanged).toEqual([
      'research_schedule', 'qualification', 'production_authorization', 'runtime_state',
    ]);
    expect(profile.candidate_evidence).toEqual({
      backtest: 'NOT_RUN', research: 'BLOCKED', qualification: 'RESEARCH_ONLY',
    });
  });

  it('agrees with the checked-in offline proposal and leaves all experiments unclaimed', () => {
    expect(profile.evidence_ref).toEqual({
      path: 'config/research/cs_mapt_experiments.json', revision: proposal.revision,
      research_id: proposal.research_id, stage: proposal.stage,
    });
    expect(proposal.stage).toBe('PROPOSAL_ONLY');
    expect(proposal.authorizes_orders).toBe(false);
    expect(proposal.execution_authorized).toBe(false);
    expect(proposal.run_id).toBeNull();
    expect(proposal.budget.trials_consumed).toBe(0);
    expect(proposal.alpha).toHaveLength(14);
    expect(proposal.risk_experiments).toHaveLength(7);
    for (const trial of [...proposal.alpha, ...proposal.risk_experiments]) {
      expect(trial.status).toBe(profile.candidate_evidence.research);
      expect(trial.runs).toEqual([]);
    }
  });

  it('keeps active research candidates out of the intraday proposal selector', () => {
    const before = ['ma_crossover_intraday', 'divergence_reversal', 'generic_strategy', 'CS-MAPT-INTRA']
      .map(strategy_id => Object.freeze({ strategy_id }));
    const choices = Object.freeze(before);
    expect(filterIntradayChoices(choices, 'core')).toEqual([before[1]]);
    expect(filterIntradayChoices(choices, 'core', 'generic_strategy')).toEqual([before[1], before[2]]);
    expect(filterIntradayChoices(choices, 'core', 'CS-MAPT-INTRA')).toEqual([before[1]]);
    expect(filterIntradayChoices(choices, 'history')).toBe(choices);
    expect(filterIntradayChoices([], 'core')).toEqual([]);
    expect(filterIntradayChoices([before[0]], 'core')).toEqual([]);
    expect(choices).toHaveLength(4);
  });

  it('preserves deep links, explicit history and handoffs without making them the default', () => {
    expect(resolveResearchScope(undefined, null)).toBe('overview');
    expect(resolveResearchScope(undefined, null, 'history')).toBe('history');
    expect(resolveResearchScope(undefined, null, 'core')).toBe('overview');
    expect(resolveResearchScope('divergence_reversal', null)).toBe('retained');
    for (const id of ['S1-COUNCIL-LOWVOL-1W', 'S2-TSMOM-VT-1W', 'S4-NEWPERP-FADE', 'IS-old', 'CS-MFMT']) {
      expect(resolveResearchScope(id, null)).toBe('history');
    }
    const weekly = { target: 'strategy_spec' as const, prefill: {} };
    expect(resolveResearchScope(undefined, weekly)).toBe('history');
    expect(resolveResearchScope('CS-MAPT-EVT', weekly)).toBe('workbench');
    expect(resolveResearchScope('CS-MAPT-CS', null)).toBe('workbench');
    expect(resolveResearchScope('CS-MAPT-INTRA', null)).toBe('workbench');
    expect(resolveResearchScope(undefined, { target: 'intraday_spec', prefill: {} })).toBe('retained');
    expect(resolveResearchScope(undefined, {
      target: 'intraday_spec', prefill: { strategy_id: 'configurable_ta_rule' },
    })).toBe('history');
  });
});

function renderScope(item?: string) {
  return renderToStaticMarkup(
    <ResearchScopeWorkbench item={item} onSelect={() => {}}>
      <div>EXISTING_WORKBENCH</div>
    </ResearchScopeWorkbench>,
  );
}

describe('Research scope on strategy and factor pages', () => {
  it('keeps navigation usable while a historical or retained form is still loading', () => {
    let requests = 0;
    const Form = React.lazy(() => {
      requests += 1;
      return new Promise<{ default: React.ComponentType }>(() => {});
    });
    const render = (item?: string) => renderToStaticMarkup(
      <ResearchScopeWorkbench item={item} onSelect={() => {}}><Form /></ResearchScopeWorkbench>,
    );
    expect(render()).toContain('NOT_RUN');
    expect(render('CS-MAPT-EVT')).toContain('CS-MAPT-EVT');
    expect(requests).toBe(0);
    for (const item of ['IS-old', 'divergence_reversal']) {
      const markup = render(item);
      expect(markup).toMatch(/返回核心研发|Back to core research/);
      expect(markup).toContain('role="status"');
      expect(markup).not.toContain('10123200');
    }
    expect(requests).toBe(1);
  });

  it('identifies the two pre-recovery panels and reports only the verified scope of the offline repair', () => {
    const previous = getLocale();
    try {
      for (const [locale, before, repaired, counts, pending] of [
        ['zh-CN', '恢复前核验', '新增 10123200 条主动买量', '25527 个已观测结算时点', '90 天中有 0 天覆盖全部成分'],
        ['en', 'Pre-recovery audit', 'restored 10123200 taker buy volumes', '25527 observed settlements', '0 of 90 days'],
      ] as const) {
        setLocale(locale);
        const markup = renderScope();
        expect(markup.split(before)).toHaveLength(3);
        for (const token of [repaired, counts, pending, 'NOT_RUN', 'BLOCKED', '2026-12-19', '2026-12-20']) {
          expect(markup).toContain(token);
        }
        expect(markup).not.toContain('D:\\');
        expect(markup).not.toContain('<form');
        expect(renderScope('divergence_reversal')).not.toContain(repaired);
        expect(renderScope('IS-old')).not.toContain(repaired);
      }
    } finally {
      setLocale(previous);
    }
  });

  it('distinguishes observed minutes, accepted fields, and absent trade aggressor data', () => {
    const markup = renderScope();
    for (const value of ['10656000', '10655998', '10123200', '1000PEPEUSDT',
      '710398', '177598', '44398', '7398', 'LTCUSDT', '2026-03-25 21:55',
      'PUMPUSDT', '2026-04-13 11:59', 'cad940c0610f', '2026-12-19-cs-mapt-minutes.json']) {
      expect(markup).toContain(value);
    }
    expect(renderScope('divergence_reversal')).not.toContain('cad940c0610f');
    expect(renderScope('IS-old')).not.toContain('cad940c0610f');
  });

  it('presents the historical funding audit without implying a live feed or a complete calendar', () => {
    const markup = renderScope();
    for (const value of ['25512', '25244', '268', 'UNVERIFIED', 'fa3358a6eb6e',
      '2025-10-27', '2026-11-01', 'ENAUSDT', 'ZECUSDT']) {
      expect(markup).toContain(value);
    }
    expect(markup).not.toContain('BTCUSDT');
    expect(renderScope('IS-old')).not.toContain('fa3358a6eb6e');
  });

  it('offers the retained entry and a reversible history view, with no active submission for candidates', () => {
    const core = renderScope();
    expect(core).toContain('divergence_reversal/2.0');
    expect(core).toContain('CS-MAPT-CS');
    expect(core).toContain('CS-MAPT-INTRA');
    expect(core).toContain('CS-MAPT-EVT');
    expect(core).toContain('config/research/cs_mapt_scope.json');
    expect(core).toContain(profile.as_of_date_utc);
    expect(core).toContain('NOT_RUN');
    expect(core).toContain('BLOCKED');
    expect(core).toContain('RESEARCH_ONLY');
    expect(core).not.toContain('data-tone="up"');
    expect(core).not.toContain('EXISTING_WORKBENCH');
    expect(core).not.toContain('<form');
    expect(renderScope('CS-MAPT-INTRA')).not.toContain('EXISTING_WORKBENCH');
    expect(renderScope('divergence_reversal')).toContain('EXISTING_WORKBENCH');
    const history = renderScope('IS-old');
    expect(history).toContain('EXISTING_WORKBENCH');
    expect(history).toContain('CS-MFMT');
    expect(history).toContain('Gianluca');
  });

  it('links to the existing strategy route and renders translated labels', () => {
    const link = renderToStaticMarkup(<ResearchScopeLink />);
    const href = link.match(/href="([^"]+)"/)?.[1];
    expect(parseRoute(href ?? '')).toEqual({ tab: 'models', sub: 'backtests', item: 'CS-MAPT-EVT' });
    const previous = getLocale();
    try {
      setLocale('zh-CN');
      expect(renderScope()).toContain('资金费结算覆盖');
      expect(renderScope()).toContain('大背离反转');
      setLocale('en');
      expect(renderScope()).toContain('Funding settlement coverage');
      expect(renderScope()).toContain('Divergence reversal');
    } finally {
      setLocale(previous);
    }
  });
});
