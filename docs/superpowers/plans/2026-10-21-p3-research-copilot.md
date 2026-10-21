# P3 Research Copilot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An LLM research copilot that can read the hypothesis registry and draft store, and can generate hypothesis *drafts* only after a human confirms, with every turn persisted. It must not be able to reach any authority, execution or promotion surface.

**Architecture:** `application/copilot/` holds a provider-agnostic JSON tool loop on top of the existing `ChatClient.chat(system, user)` (no native tool calling needed). There are two risk tiers: `READONLY` tools run directly, `DRAFT_WRITE` tools pause the session as `awaiting_confirmation` (300 s TTL; expiry or rejection means the tool is not executed). Drafts go through the existing `generate_drafts → process_batch → DraftStore` pipeline, so G1–G5 gates and provenance (`generator_version / directive_hash / seed / input_digest`) apply unchanged. Approving a draft stays a human CLI action (`sf alpha approve`). Sessions are JSON files under `data_dir/copilot/sessions/`. FastAPI routes live in `api/bridge_copilot.py`. The React panel replaces the 501-stubbed "ask AI" box.

**Tech Stack:** Python 3.11, pydantic v2, FastAPI, pytest; React 19 + TS.

**Spec:** Report §3 B2/B8, §5 P3 (`C:\Users\LBW_R\AppData\Local\Temp\claude\d--SigForge\5f73b368-08f6-4163-b1d9-8a7f3cfa6adc\scratchpad\HAA-vs-SigForge-report.md`).

**Scope delta vs. report:** (1) P2 (job service) was not approved, so P3-5 "streamed progress via jobs" becomes request/response with the full transcript persisted and readable via `GET /api/copilot/sessions/{id}` (reload-safe). (2) Tiers are `READONLY` + `DRAFT_WRITE`; the report's `RESEARCH_WRITE` tier has no tool that needs it (draft approval is human-only), so it is not created. `FORBIDDEN` is enforced by guard tests, not by a registered tier. (3) "Everything goes into analysis_trace" becomes "everything goes into the session file". `ChatClient` already emits LLM spans when a recorder is active; the session file is the complete record either way.

## Global Constraints

- Frozen Zone zero diff (same list as P0).
- `src/sigforge/application/copilot/**` import closure must not contain any module with prefix: `sigforge.layer5_execution`, `sigforge.core.secrets`, `sigforge.application.live_preflight`, `sigforge.application.production_`, `sigforge.application.trade_`, `sigforge.application.authorized_trade_intent`, `sigforge.application.first_order_authorization`, `sigforge.application.candidate_authorization_adapter`, `sigforge.layer7_evolution.promotion`, `sigforge.layer7_evolution.alpha.authority`, `sigforge.layer7_evolution.alpha.readiness_authority`, `sigforge.layer7_evolution.alpha.decision_gateway`, `sigforge.layer7_evolution.alpha.production_`, `sigforge.cli`, `sigforge.api`.
- Allowed tool names (exact): `list_hypotheses`, `list_drafts`, `read_skill`, `draft_hypotheses`.
- Constants: `CONFIRMATION_TTL_SECONDS = 300`, `CIRCUIT_BREAKER_THRESHOLD = 5`, `MAX_STEPS = 12`, `MAX_DRAFT_BUDGET = 10`, `MAX_SYMBOLS = 5`, LLM `max_tokens=1200`, `temperature=0.2`.
- No LLM configured → API answers `503 {"detail": "LLM_NOT_CONFIGURED"}`; never a canned answer.
- Copilot output never changes hypothesis status, never writes the Lifecycle Ledger, never touches thresholds.
- Tests: fake chat client, `tmp_path` data dirs, injected clock; never read real `.env` or wall-clock time.
- External-surface change → regenerate golden (`python scripts/dev/regen_characterization_golden.py`) and list the new routes in the commit body.
- Git: same worktree/branch; explicit-path staging; English conventional commits.

## Review Focus

1. Model output wrapped in Markdown fences (```` ```json … ``` ````) or with surrounding prose → parse the first JSON object; only a missing or invalid object is a contract failure. Pinned in Task 3.
2. Confirming a session twice, or with a stale `confirmation_id` → `409`, tool not executed a second time. Pinned in Task 4 + Task 6.
3. Server restart between "awaiting confirmation" and the confirm call → session reloads from disk and confirmation still works within the TTL. Pinned in Task 4 (new engine instance, same store).
4. The model asks for a tool outside the registry (e.g. `issue_d7`) → `domain_error "unknown tool"` fed back, nothing executed, and it does not count toward the circuit breaker. Pinned in Task 4.
5. `GET /api/copilot/sessions/{id}` without an API key → 401 (transcripts can contain research data). Pinned in Task 6.

---

### Task 1: Move reusable pieces out of `api`/`cli`

**Files:**
- Create: `src/sigforge/application/alpha_registry_view.py` — move `LEDGER_DB_NAME`, `RegistryView`, `hypothesis_registry_view` verbatim from `src/sigforge/api/bridge_research.py:41, 221-262`
- Modify: `src/sigforge/api/bridge_research.py` (import those names from the new module, keep them importable from `bridge_research`); `src/sigforge/api/bridge_lifecycle.py:228` unchanged (still works via re-export)
- Create: `src/sigforge/application/alpha_draft_batch.py`
- Modify: `src/sigforge/cli/alpha.py:697-760` (`cmd_alpha_agent_draft` calls `run_draft_batch`; output unchanged)
- Test: `tests/test_alpha_draft_batch.py`

**Interfaces:**
- Produces:
  - `def run_draft_batch(*, db_path: Path, store_path: Path, directive: ResearchDirective, seed: int | None, use_llm: bool, llm_client: object | None = None, now: Callable[[], datetime] | None = None) -> dict` — returns exactly the CLI's current `payload` (`batch`, `survivors`, `eliminated`, `queue`); body is the moved logic from `cmd_alpha_agent_draft` including `_load_registry` / `build_memory_view` / `process_batch` / `DraftStore.save`.
  - `hypothesis_registry_view(sf) -> RegistryView | None` (same behaviour, new home).

- [ ] **Step 1: Failing test** `test_run_draft_batch_rule_path_persists_pending_drafts(tmp_path)`: `directive=ResearchDirective(symbols=["BTC/USDT"], budget=3)`, `use_llm=False`, `seed=7`, fixed `now` → `payload["queue"]` ⊆ ids in `DraftStore(store_path).all()`; every survivor's provenance line parses with `GeneratorProvenance.from_line` and has `seed == 7`; running twice with the same seed yields the same survivor *content* (compare `to_dict()` minus `draft_id`/`batch_id`/timestamps).
- [ ] **Step 2: Run** `pytest -q tests/test_alpha_draft_batch.py` → FAIL (import).
- [ ] **Step 3: Implement** both moves.
- [ ] **Step 4: Run** `pytest -q tests/test_alpha_draft_batch.py tests/test_cli_batch_approval.py tests/test_bridge_research.py tests/characterization` → PASS; golden unchanged.
- [ ] **Step 5: Commit** → `refactor(application): host registry view and draft batch runner below api/cli`

### Task 2: Tool registry, risk tiers and boundary guards

**Files:**
- Create: `src/sigforge/application/copilot/__init__.py`, `src/sigforge/application/copilot/tools.py`
- Test: `tests/copilot/test_copilot_tools.py`, `tests/copilot/test_copilot_boundary.py`

**Interfaces:**
- Consumes: `hypothesis_registry_view`, `run_draft_batch`, `LEDGER_DB_NAME` (Task 1); `DraftStore` (`layer7_evolution/alpha/draft.py:716`)
- Produces:
  - `class RiskTier(StrEnum): READONLY = "readonly"; DRAFT_WRITE = "draft_write"`
  - `@dataclass(frozen=True) class ToolResult: status: Literal["ok", "domain_error", "infra_error"]; data: dict; message: str = ""`
  - `@dataclass(frozen=True) class CopilotContext: data_dir: Path; llm_client: object | None`
  - `@dataclass(frozen=True) class CopilotTool: name: str; risk: RiskTier; description: str; params: dict[str, str]; run: Callable[[CopilotContext, dict], ToolResult]`
  - `ALLOWED_TOOL_NAMES: frozenset[str]` (exact set from Global Constraints)
  - `def build_tool_registry() -> dict[str, CopilotTool]`
  - Tool behaviour:
    - `list_hypotheses({})` → `ok`, `data={"hypotheses":[{hypothesis_id,name,status,source,symbol}], "source": view.source}`; no ledger → `ok` with `[]` and `source: null`. Uses `hypothesis_registry_view` on an object exposing `data_dir` (read-only ledger copy).
    - `list_drafts({"limit"?: int ≤ 50})` → `{draft_id, review_state, review_reason, batch_id}` newest first.
    - `read_skill({"name": str})` → skill markdown (Task 5 provides the loader; until then return `domain_error "unknown skill"` for every name).
    - `draft_hypotheses({"symbols": list[str], "sources"?, "contexts"?, "budget"?: int, "seed"?: int})` → validates (`1 ≤ len(symbols) ≤ MAX_SYMBOLS`, `1 ≤ budget ≤ MAX_DRAFT_BUDGET`, default 5), then `run_draft_batch(..., use_llm=ctx.llm_client is not None, llm_client=ctx.llm_client)`; returns `{batch_id, directive_hash, queued, eliminated:[{draft_id, reason}], next_step: "人工审批：sf alpha approve <draft_id|--batch …>"}`. `OSError`/`sqlite3.Error` → `infra_error`; `ValueError` → `domain_error`.

- [ ] **Step 1: Failing tests** in `test_copilot_tools.py`:
  - `test_registry_names_and_tiers`: keys == `ALLOWED_TOOL_NAMES`; `draft_hypotheses.risk is DRAFT_WRITE`; others `READONLY`
  - `test_list_hypotheses_empty_data_dir(tmp_path)` → `ok`, `[]`
  - `test_draft_hypotheses_validates_budget(tmp_path)`: budget 11 → `domain_error`; symbols `[]` → `domain_error`
  - `test_draft_hypotheses_rule_path_writes_pending_drafts(tmp_path)`: `llm_client=None`, symbols `["BTC/USDT"]`, budget 2, seed 1 → `ok`, each `queued` id loads from `DraftStore(tmp_path/"alpha_drafts.json")`, and the lifecycle ledger file either does not exist or has no new events (compare `LifecycleLedger(...).replay()` before/after)
- [ ] **Step 2: Failing tests** in `test_copilot_boundary.py`:
  - `test_copilot_import_closure_excludes_authority_and_execution`: `subprocess.run([sys.executable, "-c", "import sys, sigforge.application.copilot.tools, sigforge.application.copilot.engine; print('\\n'.join(sys.modules))"])` → no line starts with any forbidden prefix (list from Global Constraints). Until Task 4 exists, import only `tools`; Task 4 adds `engine` to the command.
  - `test_no_forbidden_tool_names`: no registry name contains any of `d7`, `grant`, `authoriz`, `promot`, `trade`, `order`, `kill`, `approve`
- [ ] **Step 3: Run** `pytest -q tests/copilot` → FAIL.
- [ ] **Step 4: Implement** `tools.py`.
- [ ] **Step 5: Run** `pytest -q tests/copilot` → PASS; `python -m sigforge.governance check --format json` → `architecture_boundary` PASS.
- [ ] **Step 6: Commit** → `feat(copilot): tiered research tool registry with authority-boundary guards`

### Task 3: Harness primitives and session store

**Files:**
- Create: `src/sigforge/application/copilot/harness.py`, `src/sigforge/application/copilot/session.py`
- Test: `tests/copilot/test_copilot_harness.py`, `tests/copilot/test_copilot_session.py`

**Interfaces:**
- Produces (`harness.py`):
  - `@dataclass(frozen=True) class ToolCall: tool: str; args: dict`
  - `@dataclass(frozen=True) class FinalAnswer: answer: str`
  - `@dataclass(frozen=True) class ContractFail: reason: str`
  - `def parse_action(raw: str) -> ToolCall | FinalAnswer | ContractFail` — finds the first balanced `{…}` (fences/prose allowed), requires `action` ∈ {`tool`, `final`}; `tool` needs str `tool` + dict `args` (missing args → `{}`); `final` needs str `answer`.
  - `class FailureTracker: def __init__(self, threshold: int = CIRCUIT_BREAKER_THRESHOLD); def record(self, tool: str, status: str) -> None; def tripped(self, tool: str) -> bool` — only consecutive `infra_error` counts; any other status resets that tool.
  - `def mask_args(args: dict) -> dict` — values whose key contains `key`, `secret`, `token`, `password` → `"***"`.
  - `def describe_confirmation(tool: CopilotTool, args: dict) -> str` — Chinese one-paragraph summary: tool, tier, masked args, and for `draft_hypotheses`: `将生成最多 {budget} 条假设草稿（PENDING），不会写入 Lifecycle Ledger，审批仍需 sf alpha approve。`
- Produces (`session.py`):
  - `class Turn(BaseModel): role: Literal["user", "assistant", "tool", "note"]; content: str; tool: str | None = None; args: dict | None = None; status: str | None = None; at: datetime`
  - `class PendingConfirmation(BaseModel): confirmation_id: str; tool: str; args: dict; description: str; expires_at: datetime`
  - `class CopilotSession(BaseModel): session_id: str; created_at: datetime; skill: str | None; status: Literal["running", "awaiting_confirmation", "completed", "failed"]; turns: list[Turn]; pending: PendingConfirmation | None = None; failure: str | None = None`
  - `class SessionStore: def __init__(self, root: Path); def save(self, s: CopilotSession) -> None` (write `<id>.json.tmp` then `os.replace`); `def load(self, session_id: str) -> CopilotSession | None` (reject ids not matching `^[0-9a-f]{32}$` → `None`); `def list_recent(self, limit: int = 20) -> list[CopilotSession]`

- [ ] **Step 1: Failing tests**
  - `parse_action`: plain JSON tool call; fenced ```` ```json ```` block; prose + JSON final; `{"action":"tool"}` without `tool` → `ContractFail`; `"no json"` → `ContractFail`; nested braces inside `answer` string parsed correctly
  - `FailureTracker`: 4× infra → not tripped, 5th → tripped; infra×4 then `ok` then infra×4 → not tripped; `domain_error` never trips
  - `mask_args({"api_key": "x", "symbols": ["BTC"]})` → `{"api_key": "***", "symbols": ["BTC"]}`
  - `SessionStore`: save/load round-trip equality; `load("../etc")` → `None`; `list_recent` newest first by `created_at`
- [ ] **Step 2: Run** `pytest -q tests/copilot/test_copilot_harness.py tests/copilot/test_copilot_session.py` → FAIL.
- [ ] **Step 3: Implement** both modules.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** → `feat(copilot): action contract parser, circuit breaker and persisted sessions`

### Task 4: Engine — tool loop with confirmation checkpoints

**Files:**
- Create: `src/sigforge/application/copilot/engine.py`, `src/sigforge/application/copilot/prompt.py`
- Test: `tests/copilot/test_copilot_engine.py` (+ add `engine` to the boundary subprocess import in `test_copilot_boundary.py`)

**Interfaces:**
- Consumes: Tasks 2–3.
- Produces:
  - `def build_prompt(tools: dict[str, CopilotTool], skill_text: str | None, turns: list[Turn]) -> tuple[str, str]` — system prompt lists each tool (`name`, `risk`, `description`, `params`), the skill text if any, and the rules: reply with exactly one JSON object `{"action":"tool","tool":…,"args":{…}}` or `{"action":"final","answer":…}`; never claim a hypothesis is validated, certified or tradeable; the user message is the transcript as JSON lines.
  - `class CopilotEngine:`
    - `def __init__(self, *, tools: dict[str, CopilotTool], store: SessionStore, ctx: CopilotContext, chat: object, clock: Callable[[], datetime], skills: Callable[[str], str | None] = lambda _: None, max_steps: int = MAX_STEPS)` — `chat` is anything with `async chat(*, system: str, user: str, max_tokens: int, temperature: float | None) -> str`
    - `async def start(self, message: str, skill: str | None = None) -> CopilotSession`
    - `async def confirm(self, session_id: str, confirmation_id: str, *, approve: bool, operator: str) -> CopilotSession` — raises `SessionNotFound` / `ConfirmationMismatch` (stale/duplicate id or session not awaiting)
  - Loop semantics (`_run(session)`): up to `max_steps` model calls; each raw completion → `assistant` turn; `ContractFail` → `note` turn with the reason and one corrective re-ask, second consecutive failure → `status="failed"`, `failure="CONTRACT_FAIL: …"`; unknown tool → `tool` turn `domain_error "unknown tool"` (not counted by breaker); tripped tool → `tool` turn `infra_error "circuit open"` without running; `READONLY` → run, record `tool` turn with JSON result; `DRAFT_WRITE` → set `pending` (`confirmation_id = uuid4().hex`, `expires_at = clock() + 300 s`), `status="awaiting_confirmation"`, save, return; `FinalAnswer` → `status="completed"`; step budget exhausted → `failed`, `failure="MAX_STEPS"`. Save after every turn.
  - Confirm semantics: `clock() > expires_at` → `tool` turn `status="blocked"`, content `确认已过期，工具未执行`; `approve=False` → `blocked`, `用户拒绝（operator=…），工具未执行`; `approve=True` → run tool, `tool` turn includes `operator`; then clear `pending`, set `running`, continue `_run`.

- [ ] **Step 1: Failing tests** using `FakeChat(responses: list[str])` that records each `(system, user)` and a mutable fake clock:
  - `test_final_answer_completes`
  - `test_readonly_tool_then_final`: tool turn present with `status == "ok"`, final answer stored
  - `test_draft_tool_pauses_for_confirmation`: status `awaiting_confirmation`, `pending.tool == "draft_hypotheses"`, `DraftStore` still empty
  - `test_confirm_approve_runs_tool_once`: drafts exist after confirm; second confirm with the same id → `ConfirmationMismatch`
  - `test_confirm_reject_does_not_run`; `test_confirm_after_ttl_does_not_run` (clock +301 s)
  - `test_confirm_survives_engine_restart`: new `CopilotEngine` over the same `SessionStore` confirms successfully
  - `test_contract_fail_retry_then_fail`: two garbage responses → `failed`, `failure.startswith("CONTRACT_FAIL")`; garbage then valid final → `completed`
  - `test_unknown_tool_is_domain_error_and_not_executed`: model asks `issue_d7` → tool turn `domain_error`, session continues
  - `test_circuit_breaker_after_five_infra_errors`: a test-only registry tool that always returns `infra_error`; 6th request gets `circuit open` without invoking `run` (call counter == 5)
  - `test_max_steps_exhausted`
  - `test_prompt_lists_only_registry_tools`: system prompt from `build_prompt(build_tool_registry(), None, [])` mentions all four tool names and none of `issue_d7`, `/trade`, `approve`
- [ ] **Step 2: Run** `pytest -q tests/copilot/test_copilot_engine.py` → FAIL.
- [ ] **Step 3: Implement** `prompt.py`, `engine.py`.
- [ ] **Step 4: Run** `pytest -q tests/copilot` → PASS (including the extended import-closure test).
- [ ] **Step 5: Commit** → `feat(copilot): confirmation-gated tool loop over the existing chat client`

### Task 5: Skills

**Files:**
- Create: `src/sigforge/application/copilot/skills/factor-research.md`, `evidence-review.md`, `system-health.md`
- Create: `src/sigforge/application/copilot/skills.py`
- Modify: `src/sigforge/application/copilot/tools.py` (`read_skill` uses the loader)
- Test: `tests/copilot/test_copilot_skills.py`

**Interfaces:**
- Produces:
  - Skill file format: YAML-ish front matter `name`, `description`, then numbered steps; each step line ends with exactly one marker `` `tool: <name>` `` or `` `cli: <command>` ``; checkpoint steps contain `[CHECKPOINT]`.
  - `@dataclass(frozen=True) class Skill: name: str; description: str; body: str; steps: tuple[str, ...]`
  - `def load_skills() -> dict[str, Skill]` (reads package files via `importlib.resources`)
- Content rules: thresholds are cited by name and source file (e.g. "OOS 每窗 ≥ min_samples（`oos_split.py`）", "DSR（`research/deflated_sharpe.py`）"); no numeric "strong factor" thresholds; `factor-research` ends with `draft_hypotheses` behind a `[CHECKPOINT]`; `system-health` uses only `cli:` steps (`python -m sigforge.governance check --format json`, `sf alpha-health`, `sf alpha-lifecycle`).

- [ ] **Step 1: Failing tests**
  - `test_three_skills_load` (names exactly `factor-research`, `evidence-review`, `system-health`)
  - `test_every_step_has_one_valid_marker`: `tool:` names ∈ `ALLOWED_TOOL_NAMES`; `cli:` first token is `python` or the second token (after `sf`) ∈ golden `cli_commands.json["sf"]`
  - `test_factor_research_drafting_is_checkpointed`
  - `test_read_skill_tool_returns_body` and unknown name → `domain_error`
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Write** the three skills and the loader.
- [ ] **Step 4: Run** `pytest -q tests/copilot` → PASS.
- [ ] **Step 5: Commit** → `feat(copilot): checkpointed research skills mapped to tools and sf commands`

### Task 6: HTTP API

**Files:**
- Create: `src/sigforge/api/bridge_copilot.py`
- Modify: `src/sigforge/api/frontend_bridge.py` (`mount_frontend` includes `copilot_router`)
- Modify: `src/sigforge/api/auth.py:26-32` (add `"/api/copilot"` to `_SENSITIVE_READ_PREFIXES`)
- Modify: `tests/characterization/_surface.py` (add `"/api/copilot/skills"` to `OFFLINE_GET_PATHS`) + regenerate golden
- Test: `tests/test_bridge_copilot.py`

**Interfaces:**
- Consumes: `CopilotEngine`, `SessionStore`, `build_tool_registry`, `load_skills`, `create_chat_client`, `llm_configured`.
- Produces routes (all need the API key):
  - `GET /api/copilot/skills` → `{"skills":[{name, description}]}`
  - `POST /api/copilot/sessions` body `{"message": str (1..4000), "skill": str | null}` → session JSON; `503 LLM_NOT_CONFIGURED` when no client; `422` for unknown skill
  - `GET /api/copilot/sessions/{session_id}` → session JSON or `404`
  - `POST /api/copilot/sessions/{session_id}/confirm` body `{"confirmation_id": str, "approve": bool, "operator": str (1..64)}` → session JSON; `404` / `409 CONFIRMATION_MISMATCH`
  - Engine factory `_engine(request) -> CopilotEngine` uses `request.app.state.sf.data_dir` (`501` if missing), `SessionStore(data_dir/"copilot"/"sessions")`, real UTC clock; tests override via `app.dependency_overrides` on a `get_engine` dependency.

- [ ] **Step 1: Failing tests** (pattern of `tests/test_frontend_bridge_contract.py`, plus `install_api_auth` with a test key):
  - no key: `GET /api/copilot/skills` → 401; `GET /api/copilot/sessions/x` → 401
  - with key and fake engine: start → 200 `completed`; draft flow → `awaiting_confirmation` → confirm approve → `completed`; replay same confirm → 409
  - no LLM (`get_engine` raising the not-configured error) → 503 `LLM_NOT_CONFIGURED`
  - `/api/models/ai-assist` still 501 (unchanged surface)
- [ ] **Step 2: Run** `pytest -q tests/test_bridge_copilot.py` → FAIL.
- [ ] **Step 3: Implement**; then `python scripts/dev/regen_characterization_golden.py` and review the diff (expect 4 new routes in `api_routes.json` and one probe entry with `status_without_key: 401`).
- [ ] **Step 4: Run** `pytest -q tests/test_bridge_copilot.py tests/test_api_auth.py tests/test_api_write_auth.py tests/characterization` → PASS; governance check `security_boundary` PASS.
- [ ] **Step 5: Commit** (include golden files) → `feat(api): copilot session routes behind the API key`; commit body lists the four routes.

### Task 7: Frontend copilot panel

**Files:**
- Create: `frontend/src/utils/copilotApi.ts`, `frontend/src/components/CopilotPanel.tsx`
- Modify: `frontend/src/components/AIModelRegistryView.tsx:140-160` and its AI section (render `<CopilotPanel />` instead of the `askAIAssistant` form)
- Modify: `frontend/src/context/SigForgeContext.tsx` (or `useBackendSnapshot.ts` after P1) — remove `askAIAssistant` and its type entry
- Test: `frontend/src/utils/__tests__/copilotApi.test.ts`

**Interfaces:**
- Produces: TS types mirroring Task 3 models (`CopilotSession`, `Turn`, `PendingConfirmation`); `startSession(message, skill)`, `getSession(id)`, `confirm(id, confirmationId, approve, operator)`, `listSkills()`; each returns `{ ok: true; data } | { ok: false; status: number; detail: string }`; `export function lastSessionId(): string | null` / `rememberSessionId(id)` (wrapped `localStorage`, try/catch).
- Panel behaviour: skill selector; transcript (assistant raw text collapsed by default, tool turns with status badge); a pending-confirmation card showing `description`, `expires_at` countdown, an operator name input (required) and Approve/Reject; on load, if `lastSessionId()` exists, `getSession` restores it; a `503` renders `未配置 LLM（LLM_NOT_CONFIGURED）`; a permanent footer reads `Copilot 只读研究数据并起草待审假设；不能审批、晋级或下单。`

- [ ] **Step 1: Failing test** `copilotApi.test.ts` with mocked `fetch` (via `vi.stubGlobal`): 200 → `{ok:true}`; 409 with `{"detail":"CONFIRMATION_MISMATCH"}` → `{ok:false, status:409, detail:"CONFIRMATION_MISMATCH"}`; network throw → `{ok:false, status:0}`; `rememberSessionId` survives a throwing `localStorage`.
- [ ] **Step 2: Run** `npx vitest run src/utils/__tests__/copilotApi.test.ts` → FAIL.
- [ ] **Step 3: Implement** api + panel; remove `askAIAssistant`.
- [ ] **Step 4: Run** `npm test && npm run build` → PASS; `pytest -q tests/characterization/test_frontend_api_contract.py` (from P1) → PASS.
- [ ] **Step 5: Manual check** with a configured LLM: run skill `factor-research` → copilot lists hypotheses, requests `draft_hypotheses` → card appears → Approve → transcript shows queued draft ids → `sf alpha list` shows them PENDING; reload page → same session restored.
- [ ] **Step 6: Commit** → `feat(frontend): research copilot panel with confirmation checkpoints`

### Exit check

- [ ] `pytest -q tests/copilot tests/test_bridge_copilot.py tests/test_alpha_draft_batch.py tests/characterization tests/governance` → pass.
- [ ] `python -m sigforge.governance check --format json` → every check except `governance_state` PASS.
- [ ] Frozen Zone diff vs `refactor/cleanup` empty; `git diff refactor/cleanup -- docs/research docs/audits` empty.
- [ ] Full suite once before merge: `pytest -q -n 8 --dist load --timeout=900 -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py` (install `pytest-xdist` in the env first; it is missing locally).
