import { describe, expect, it } from 'vitest';
import { parseRulesApplied, shouldShowUnappliedRulesNotice } from '../notificationSettings';

describe('notificationSettings', () => {
  it('parses boolean rules_applied_by_dispatcher and treats non-booleans as null', () => {
    expect(parseRulesApplied({ rules_applied_by_dispatcher: false })).toBe(false);
    expect(parseRulesApplied({ rules_applied_by_dispatcher: true })).toBe(true);
    expect(parseRulesApplied({})).toBeNull();
    expect(parseRulesApplied({ rules_applied_by_dispatcher: 'false' })).toBeNull();
    expect(parseRulesApplied(null)).toBeNull();
  });

  it('shows the unapplied-rules notice only when explicitly false', () => {
    expect(shouldShowUnappliedRulesNotice(false)).toBe(true);
    expect(shouldShowUnappliedRulesNotice(true)).toBe(false);
    expect(shouldShowUnappliedRulesNotice(null)).toBe(false);
  });
});
