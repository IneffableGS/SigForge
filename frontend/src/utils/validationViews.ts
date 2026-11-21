import type { ConfirmatoryTest } from '../hooks/useResearchRegistries';
import type { WorkflowHypothesis } from './researchObjects';

/**
 * The day the confirmatory test register of the current research programme began (approved 2026-11-04).
 * Earlier entries were back-filled so that they keep counting as trials; the page no longer lists them.
 */
export const PROGRAMME_START = '2026-11-04';

const ISO_DAY = /^\d{4}-\d{2}-\d{2}/;

/**
 * The register entries of the current programme, and how many earlier ones still count as trials.
 * `evaluated` is free text in the register ("before 2026-09-24", "not recorded (…)", "2026-10 (…)"), so only a
 * value that starts with a full ISO day is compared; anything else counts as earlier and is never listed as current.
 */
export function splitTests(
  items: readonly ConfirmatoryTest[],
  since: string = PROGRAMME_START,
): { current: ConfirmatoryTest[]; earlier: number } {
  const current = items.filter(t => {
    const day = typeof t.evaluated === 'string' ? ISO_DAY.exec(t.evaluated)?.[0] : undefined;
    return day !== undefined && day >= since;
  });
  return { current, earlier: items.length - current.length };
}

/** Hypotheses still in play: a withdrawn validation unit is history and is not listed. `null` stays `null`. */
export function liveHypotheses(list: readonly WorkflowHypothesis[] | null): WorkflowHypothesis[] | null {
  if (!list) return null;
  return list.filter(h => !(h.kind === 'unit' && (h.stage ?? '').replace(' ', '_') === 'WITHDRAWN'));
}

/** Recorded hypothesis records only (HY-*), excluding items synthesized from the factor library, specs or units. */
export function recordedHypotheses(list: readonly WorkflowHypothesis[] | null): WorkflowHypothesis[] | null {
  if (!list) return null;
  return list.filter(h => h.recorded === true);
}

/** Confirmatory tests initiated in the UI (excluding legacy historical register entries under docs/ or config/). */
export function uiConfirmatoryTests(items: readonly ConfirmatoryTest[]): ConfirmatoryTest[] {
  return items.filter(t => {
    const ref = typeof t.evidence_ref === 'string' ? t.evidence_ref : '';
    return ref.startsWith('data/') || t.unit_id.startsWith('HT-');
  });
}
