<!-- rtk-instructions v2 -->
# RTK (Rust Token Killer) - Token-Optimized Commands

## Golden Rule - Conditional Use

Use rtk only as an optional efficiency filter for noisy build/test/lint output. Do NOT treat it as a required prefix.

Use native unfiltered commands when exact Git diffs, full diagnostics, lineage, or safety evidence is required. Filtering must never hide safety-relevant changes.

**Important**: Never use broad staging. Stage explicit paths only:
```bash
git status --short
git diff -- <explicit paths>
git add -- <explicit paths>
```

## RTK Commands by Workflow

### Build & Compile (80-90% savings)
```bash
rtk cargo build         # Cargo build output
rtk cargo check         # Cargo check output
rtk cargo clippy        # Clippy warnings grouped by file (80%)
rtk tsc                 # TypeScript errors grouped by file/code (83%)
rtk lint                # ESLint/Biome violations grouped (84%)
rtk prettier --check    # Files needing format only (70%)
rtk next build          # Next.js build with route metrics (87%)
```

### Test (60-99% savings)
```bash
rtk cargo test          # Cargo test failures only (90%)
rtk go test             # Go test failures only (90%)
rtk jest                # Jest failures only (99.5%)
rtk vitest              # Vitest failures only (99.5%)
rtk playwright test     # Playwright failures only (94%)
rtk pytest              # Python test failures only (90%)
rtk rake test           # Ruby test failures only (90%)
rtk rspec               # RSpec test failures only (60%)
rtk test <cmd>          # Generic test wrapper - failures only
```

### Git (59-80% savings)
```bash
rtk git status          # Compact status
rtk git log             # Compact log (works with all git flags)
rtk git diff            # Compact diff (80%)
rtk git show            # Compact show (80%)
rtk git add             # Ultra-compact confirmations (59%)
rtk git commit          # Ultra-compact confirmations (59%)
rtk git push            # Ultra-compact confirmations
rtk git pull            # Ultra-compact confirmations
rtk git branch          # Compact branch list
rtk git fetch           # Compact fetch
rtk git stash           # Compact stash
rtk git worktree        # Compact worktree
```

Note: Git passthrough works for ALL subcommands, even those not explicitly listed.

### GitHub (26-87% savings)
```bash
rtk gh pr view <num>    # Compact PR view (87%)
rtk gh pr checks        # Compact PR checks (79%)
rtk gh run list         # Compact workflow runs (82%)
rtk gh issue list       # Compact issue list (80%)
rtk gh api              # Compact API responses (26%)
```

### JavaScript/TypeScript Tooling (70-90% savings)
```bash
rtk pnpm list           # Compact dependency tree (70%)
rtk pnpm outdated       # Compact outdated packages (80%)
rtk pnpm install        # Compact install output (90%)
rtk npm run <script>    # Compact npm script output
rtk npx <cmd>           # Compact npx command output
rtk prisma              # Prisma without ASCII art (88%)
```

### Files & Search (60-75% savings)
```bash
rtk ls <path>           # Tree format, compact (65%)
rtk read <file>         # Code reading with filtering (60%)
rtk grep <pattern>      # Search grouped by file (75%). Format flags (-c, -l, -L, -o, -Z) run raw.
rtk find <pattern>      # Find grouped by directory (70%)
```

### Analysis & Debug (70-90% savings)
```bash
rtk err <cmd>           # Filter errors only from any command
rtk log <file>          # Deduplicated logs with counts
rtk json <file>         # JSON structure without values
rtk deps                # Dependency overview
rtk env                 # Environment variables compact
rtk summary <cmd>       # Smart summary of command output
rtk diff                # Ultra-compact diffs
```

### Infrastructure (85% savings)
```bash
rtk docker ps           # Compact container list
rtk docker images       # Compact image list
rtk docker logs <c>     # Deduplicated logs
rtk kubectl get         # Compact resource list
rtk kubectl logs        # Deduplicated pod logs
```

### Network (65-70% savings)
```bash
rtk curl <url>          # Compact HTTP responses (70%)
rtk wget <url>          # Compact download output (65%)
```

### Meta Commands
```bash
rtk gain                # View token savings statistics
rtk gain --history      # View command history with savings
rtk discover            # Analyze Codex sessions for missed RTK usage
rtk proxy <cmd>         # Run command without filtering (for debugging)
rtk init                # Add RTK instructions to AGENTS.md
rtk init --global       # Add RTK to ~/.Codex/AGENTS.md
```

## Token Savings Overview

| Category | Commands | Typical Savings |
|----------|----------|-----------------|
| Tests | vitest, playwright, cargo test | 90-99% |
| Build | next, tsc, lint, prettier | 70-87% |
| Git | status, log, diff, add, commit | 59-80% |
| GitHub | gh pr, gh run, gh issue | 26-87% |
| Package Managers | pnpm, npm, npx | 70-90% |
| Files | ls, read, grep, find | 60-75% |
| Infrastructure | docker, kubectl | 85% |
| Network | curl, wget | 65-70% |

Overall average: **60-90% token reduction** on common development operations.
<!-- /rtk-instructions -->
# SigForge System Knowledge (project context)
Future Codex sessions on SigForge MUST first read docs/system-knowledge/README.md
plus the knowledge doc for the affected layer, verify only task-relevant facts
against HEAD, and update knowledge docs when architecture changes.
Research gates are NOT direct production execution preconditions, except CERTIFIED via Authority grant as defined in doc 41 (docs/system-knowledge/41-research-to-production-boundary.md). Production requires persisted canonical Decision + effective D7 + C06/C07/C08 + attempt + venue readiness + human approval; 210/Claim/Qualification/Candidate status alone does not authorize execution.

# SigForge Project Execution Contract

Objective: Crypto Alpha OS. Research runs data to replay to run to measurement to evidence to claim to qualification to certification. Production runs authority to decision to intent to C06/C07/C08 to OMS to venue to truth. Advance real capability. Do not relitigate semantics fixed by an authoritative contract or an explicitly approved decision; open semantics stay marked and do not stop independent authorized work.

## Three Primary Project Objectives

1. Complete the initial end-to-end system: deliver a runnable, integrated SigForge system as quickly as safely possible, progressing toward strategy-driven operation and live trading through explicit, verifiable readiness and authorization gates. Live trading is an objective, not authorization to bypass readiness, risk, or explicit approval gates.

2. Simplify and consolidate the codebase: identify and remove or consolidate redundant, obsolete, duplicated, disconnected, and unnecessarily complex code based on evidence, while preserving required behavior, existing WIP, historical artifacts, and frozen-zone invariants.

3. Build the frontend and evaluate external AI capabilities: study and selectively adapt useful ideas from Hyper-Alpha-Arena (https://github.com/HammerGPT/Hyper-Alpha-Arena), build a practical SigForge frontend, and evaluate Kronos, TimesFM-3, and Jev (TypeSafe AI) against concrete use cases, reproducibility, measurable value, integration cost, and operational constraints. External models are candidates for evaluation, not mandatory dependencies; prediction outputs must not bypass qualification, certification, production-authority, policy, or risk boundaries.

Execution priority: prioritize end-to-end system completion, simplify the architecture based on evidence, and advance frontend/model work in parallel when practical without delaying the critical path.

## Language Policy

- Use Simplified Chinese (`zh-CN`) by default for all user-facing communication, including analysis summaries, implementation reports, test results, blocker reports, and final responses.
- Keep code, identifiers, file paths, command output, API names, schema fields, enum values, and canonical technical terms in their original form when appropriate.
- Explain technical terms in Simplified Chinese when clarification is useful.
- Preserve English wording when quoting source code, contracts, logs, test failures, or canonical artifacts where exact wording matters.
- Do not translate or rename canonical identifiers merely to satisfy the language preference.
- Use English for user-facing output only when explicitly requested or when a specific artifact or interface requires it.

Knowledge reads, bounded: read AGENTS.md, then docs/system-knowledge/README.md, then the affected layer doc only. Verify task-relevant facts against HEAD. No full repository rescans. No rereads without a new unresolved question. Update knowledge docs when architecture changes.

Task modes: AUDIT is read only with no writes and no tests. IMPLEMENT is smallest safe change plus focused tests. REFACTOR preserves behavior and verifies callers and contracts. FRONTEND follows existing conventions with no speculative UI. MODEL_EVALUATION uses real inputs and never synthetic PASS. RECOVERY is one-shot state capture with no fixups. DESIGN is bounded evidence review plus DRAFT design artifacts: read-only verification; creates or edits DRAFT-marked design docs only when the task explicitly authorizes a safe target path; never modifies production code, formal contracts, frozen history, and never triggers research, trading, or external execution. DESIGN is not IMPLEMENT. Distinguish FACT, inference, proposal, and HUMAN-DECISION-REQUIRED; deliver the requested design artifact and decision list, not a plan alone. Without a file-write authorization, stay read-only and deliver the full text result in the final response.

The user's latest explicit instruction decides the current task mode. An explicit IMPLEMENT request supersedes a prior AUDIT phase; a finished audit is never the end of an implementation task.

One-pass and anti-loop: run each check once. Capture baseline once. Do not repeat preflight, reread settled files, rerun green tests, or announce start repeatedly. If two similar checks produce no new fact, code, test, or blocker, stop that check path and turn to other authorized work that can advance the task. Stopping a stagnant branch never stops the whole task; only a blocker against the core completion criteria or safety stops the task. Re-run a green test only when a later change makes it relevant again.

Git and WIP safety: explicit paths only. Preserve UNATTRIBUTED WIP, data_runs, and artifacts unless explicitly authorized. No auto clean, restore, reset, checkout, stash, or overwrite. No commit unless authorized under Milestone checkpoint commits below; no push without explicit user authorization for that push.

Forbidden staging examples: `git add .`, `git add -A`, `git commit -a`. Do not use them.

Truth separation: Research, Economic, and Execution truth stay independent. Signal is not Prediction and is not StrategyDecision. UNKNOWN and INSUFFICIENT never become PASS. No production bypass. No cost-bearing certified flag as Research verdict.

Immutability and Frozen Zone: historical artifacts are immutable. Frozen Zone stays ZERO-DIFF unless the active task explicitly authorizes a path. No H03 rerun. No history rewrite.

Capability closure: define observable, verifiable completion criteria at task start. Ordinary interface changes, bug fixes, and behavior-preserving refactors close with: actual change plus focused tests plus affected callers/contracts plus final diff plus no unintended changes. Identity/provenance binding, no-bypass, Frozen Zone, and history checks apply when relevant to the task; mark each non-applicable item NOT APPLICABLE with a reason instead of forcing it. High-risk work (production authorization, trade execution, financial operations, persisted identity, provenance tracing, frozen history) keeps the full strict verification. UNKNOWN and INSUFFICIENT never become PASS. COMPLETE, PARTIAL, and BLOCKED have distinct criteria: COMPLETE means criteria met and verified; PARTIAL means independent safe work finished while a real blocker holds the remainder; BLOCKED means the blocker defeats the core objective or safe continuation.

Simplification: reuse existing canonical primitives and contracts. Smallest safe change. No second identity, pipeline, or framework. No speculative options.

Frontend and model integration: reuse existing components, helpers, stdlib, and installed deps. Match naming, structure, error handling, logging, and tests. Keep values in platform form.

## Execution Continuity and Blocker Policy

In IMPLEMENT and REFACTOR modes, carry through check, implement, focused tests, diff review, and final report; never stop at a plan or interim analysis. Interim reports, checkpoints, plans, and found issues are not completion. On a local blocker, scope its impact first: work that can proceed independently and safely must proceed. Prefer resolving questions from existing code, callers, contracts, or tests over asking the user. When genuinely different options exist with no safe default in evidence, do not invent semantics or decide beyond authority. With a real blocker, finish all other independent safe work and mark the rest PARTIAL; mark the whole task BLOCKED only when the blocker defeats the core objective or safe continuation. Never bypass contract, identity, provenance, authorization, risk, HITL, or Frozen Zone constraints for progress. End a task only on meeting its completion criteria or on having no safe, authorized path forward. A local stop (directory choice, single-contract ambiguity, one check path stalled, one slice blocked) never ends the whole task: scope its impact, finish other independent authorized work, and mark the remainder PARTIAL unless the core objective or safety is defeated. Before the final response, verify against the task-start completion criteria: plans, path suggestions, interim analyses, and found issues are not completion; a claimed file must exist with verified content; a claimed command, test, or verification must have an actual result; unmet criteria stay listed with blockers and next steps. These gates apply to every mode within that mode's own boundaries. Settled semantics means only semantics fixed by an authoritative contract or an explicitly approved decision; open semantics stay marked and analyzed, never assumed, never a sole reason to stop the whole task, and never invented to force progress.

## Milestone Checkpoint Commits

This contract pre-authorizes automatic commits for important development milestones meeting ALL conditions below; this is the sole exception to the default no-commit rule, and it never authorizes push. A milestone is: a bounded vertical slice finished with implementation, focused tests, and required verification; or an independently deliverable engineering stage finished with reviewed diff; or an approved phase goal at a verifiable, restorable state. Not milestones: code reading, analysis reports, partial unverified edits, failing tests, or churn for commit count. Before committing: inspect status and pending diff; stage only the milestone files by explicit path; review the full staged diff; confirm test/verification results; exclude unrelated WIP, other-task changes, data products, temp files, secrets, and unauthorized history changes. Never use `git add .`, `git add -A`, or `git commit -a`. At task start record a baseline to separate pre-existing changes from the increment; if a file mixes both inseparably, do not commit it and do not rewrite others' work to force it — mark COMMIT_SKIPPED_DIRTY_BASELINE with the reason and continue other safe work. Never auto-push, amend, rebase, squash, or rewrite history. A commit grants no production authorization, research qualification, or live-trading permission, and never disguises unfinished work as done. Report the commit id, scope, verification, and what was left uncommitted; on skip, report why without widening the stage.

Reporting: report verified facts separately from UNKNOWN. Never claim tests pass when skipped, fixes verified when not reproduced, or scope complete when blocked. State what was verified and what was not. Stop only when completion criteria are met and verification plus diff review are done, or when a concrete, stated blocker leaves no other safe, authorized, meaningful work.




