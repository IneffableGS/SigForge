import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { setLocale } from '../../i18n';
import { ChangelogView } from '../ChangelogView';

describe('ChangelogView', () => {
  it('renders synced 2026-12-18 session themes, historical milestones, and honest delivery boundaries in zh-CN', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(<ChangelogView />);

    expect(html).toContain('data-testid="changelog-view"');
    expect(html).toContain('2026-12-18 · M4-R');
    expect(html).toContain('cs_mf_crypto_m4r_frozen_candidate.v1.json');
    expect(html).toContain('CS-MF-CRYPTO');
    expect(html).toContain('ADR-0519');
    expect(html).toContain('STANDALONE_NODE_EXPLORATORY');
    expect(html).toContain('OFFLINE_RESEARCH_ONLY');
    expect(html).toContain('docs/development-log.md');
    expect(html).toContain('Market Intelligence Workbench');
    expect(html).toContain('AI Strategy Builder');
    expect(html).toContain('V1 RC.2');
    expect(html).toContain('FREEZE-2026-11-05');
  });

  it('renders complete English translations cleanly', () => {
    setLocale('en');
    const html = renderToStaticMarkup(<ChangelogView />);

    expect(html).toContain('Changelog &amp; Development Log');
    expect(html).toContain('Delivery Status &amp; Local Migration Guide');
    expect(html).toContain('Historical Milestone');
    setLocale('zh-CN');
  });
});
