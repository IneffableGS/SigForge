/** Pure view helpers for CopilotPanel (no I/O, no clock reads). */

/** Index just past the balanced `{...}` starting at `start` (strings respected); mirrors harness._balanced_end. */
function balancedEnd(raw: string, start: number): number | null {
  let depth = 0;
  let inStr = false;
  let escaped = false;
  for (let i = start; i < raw.length; i++) {
    const ch = raw[i];
    if (inStr) {
      if (escaped) escaped = false;
      else if (ch === '\\') escaped = true;
      else if (ch === '"') inStr = false;
      continue;
    }
    if (ch === '"') inStr = true;
    else if (ch === '{') depth += 1;
    else if (ch === '}') {
      depth -= 1;
      if (depth === 0) return i + 1;
    }
  }
  return null;
}

/** First parseable JSON object in `raw`; mirrors harness._first_object. */
function firstObject(raw: string): Record<string, unknown> | null {
  let pos = raw.indexOf('{');
  while (pos !== -1) {
    const end = balancedEnd(raw, pos);
    if (end !== null) {
      try {
        const value: unknown = JSON.parse(raw.slice(pos, end));
        if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
          return value as Record<string, unknown>;
        }
      } catch {
        // not JSON: try the next brace
      }
    }
    pos = raw.indexOf('{', pos + 1);
  }
  return null;
}

/**
 * The `answer` of a final assistant turn, parsed the same way the backend
 * parsed it; null when the raw text is not a final answer (never a guess).
 * Callers must render the result as plain text.
 */
export function finalAnswerText(raw: string): string | null {
  const obj = firstObject(typeof raw === 'string' ? raw : '');
  if (!obj || obj.action !== 'final') return null;
  return typeof obj.answer === 'string' ? obj.answer : null;
}

const NEUTRAL_STYLE = 'bg-slate-900 text-slate-300 border-slate-700';

/** Tool-turn statuses emitted by the backend (tools.ToolResult + engine "blocked"). */
const TOOL_STATUS_STYLE: Record<string, string> = {
  ok: 'bg-emerald-950 text-emerald-400 border-emerald-800',
  blocked: 'bg-amber-950 text-amber-300 border-amber-800',
  domain_error: 'bg-amber-950 text-orange-300 border-orange-800',
  infra_error: 'bg-rose-950 text-rose-400 border-rose-800',
};

export function toolStatusStyle(status: string | null | undefined): string {
  return (status && TOOL_STATUS_STYLE[status]) || NEUTRAL_STYLE;
}

/** Approve/Reject are disabled while busy, without an operator, or once the confirmation expired. */
export function confirmDisabled(state: { busy: boolean; operator: string; remaining: number }): boolean {
  return state.busy || !state.operator.trim() || state.remaining <= 0;
}
