import { describe, it, expect } from 'vitest';
import { confirmDisabled, finalAnswerText, toolStatusStyle } from '../copilotView';

describe('finalAnswerText', () => {
  it('returns the answer of a final action', () => {
    expect(finalAnswerText('{"action":"final","answer":"两条假设待审"}')).toBe('两条假设待审');
  });

  it('finds the first JSON object like the backend parser (fenced / prefixed)', () => {
    const raw = 'Sure:\n```json\n{"action": "final", "answer": "a {braced} \\"quoted\\" text"}\n```';
    expect(finalAnswerText(raw)).toBe('a {braced} "quoted" text');
  });

  it('keeps HTML as plain text (no parsing into markup)', () => {
    expect(finalAnswerText('{"action":"final","answer":"<img src=x onerror=alert(1)>"}')).toBe(
      '<img src=x onerror=alert(1)>',
    );
  });

  it('returns null when the text is not a final answer', () => {
    expect(finalAnswerText('not json')).toBeNull();
    expect(finalAnswerText('{"action":"tool","tool":"list_drafts","args":{}}')).toBeNull();
    expect(finalAnswerText('{"action":"final","answer":42}')).toBeNull();
    expect(finalAnswerText('{"action":"final"')).toBeNull();
    expect(finalAnswerText('')).toBeNull();
  });
});

describe('toolStatusStyle', () => {
  it('maps every backend tool-turn status to its own colour', () => {
    const ok = toolStatusStyle('ok');
    const blocked = toolStatusStyle('blocked');
    const domain = toolStatusStyle('domain_error');
    const infra = toolStatusStyle('infra_error');
    const unknown = toolStatusStyle(null);
    expect(ok).toContain('emerald');
    expect(blocked).toContain('amber');
    expect(domain).toContain('amber');
    expect(infra).toContain('rose');
    for (const s of [ok, blocked, domain, infra]) expect(s).not.toBe(unknown);
    expect(toolStatusStyle('something_else')).toBe(unknown);
  });
});

describe('confirmDisabled', () => {
  it('disables both buttons once the confirmation has expired', () => {
    expect(confirmDisabled({ busy: false, operator: 'alice', remaining: 0 })).toBe(true);
  });

  it('requires an operator and an idle panel', () => {
    expect(confirmDisabled({ busy: false, operator: '  ', remaining: 30 })).toBe(true);
    expect(confirmDisabled({ busy: true, operator: 'alice', remaining: 30 })).toBe(true);
    expect(confirmDisabled({ busy: false, operator: 'alice', remaining: 30 })).toBe(false);
  });
});
