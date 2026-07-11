# CLI-first UX + L3 Plugins (A+B) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or executing-plans. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落地 `2026-07-11-cli-ux-agent-plugin-design.md`：CLI `ask`、analyze/trade 阶段进度、条件式终端 HITL、接通 `research.plugins`、示范 `news_digest`。

**Architecture:** 扩展既有 `AnalyzeService.progress`、`ApprovalManager`、`CognitionPlugin`；不引入 A2A/SSE/新审批系统。默认 `research.plugins: [hybrid]` 行为不变。

**Tech Stack:** Python 3.11+, argparse CLI, pydantic Settings, pytest

**Spec:** `docs/superpowers/specs/2026-07-11-cli-ux-agent-plugin-design.md`

---

## File map

| File | Role |
|------|------|
| `src/sigforge/core/config/settings.py` | `ResearchSettings`, `AskSettings` |
| `config/sigforge.yaml` | `research.plugins`, optional `ask` |
| `src/sigforge/layer3_research/plugin_registry.py` | id → factory |
| `src/sigforge/layer3_research/plugins/news_digest.py` | 示范插件 |
| `src/sigforge/application/factory.py` | 按 plugins 注册 |
| `src/sigforge/application/ask_service.py` | 轻量只读 ask |
| `src/sigforge/application/trade_service.py` | progress 透传；可选 interactive_confirm 钩子 |
| `src/sigforge/cli/analysis.py` | ask + analyze progress |
| `src/sigforge/cli/trade.py` | progress + TTY HITL |
| `src/sigforge/cli/admin.py` | `news-digest` |
| `tests/test_research_plugin_registry.py` | 注册表 |
| `tests/test_ask_service.py` | ask 边界 |
| `tests/test_cli_progress_hitl.py` | 进度/HITL 条件 |

---

### Task 1: ResearchSettings + plugin registry

**Files:**
- Modify: `src/sigforge/core/config/settings.py`
- Create: `src/sigforge/layer3_research/plugin_registry.py`
- Modify: `src/sigforge/application/factory.py`
- Modify: `config/sigforge.yaml`
- Test: `tests/test_research_plugin_registry.py`

- [ ] Add `ResearchSettings(plugins=["hybrid"])` and `AskSettings` to `SigForgeSettings`
- [ ] Implement `create_cognition_plugin(plugin_id) -> CognitionPlugin`
- [ ] Factory: register from `settings.research.plugins`; forbid hybrid+child combo; unknown id raises
- [ ] Tests: default hybrid; unknown id; conflict hybrid+crypto_sentiment

### Task 2: Wire CLI progress

**Files:**
- Modify: `src/sigforge/cli/analysis.py`
- Modify: `src/sigforge/cli/trade.py`
- Modify: `src/sigforge/application/trade_service.py` (pass `progress=`)

- [ ] `analyze`: if not json/brief → `make_progress`; if json → stderr progress optional or silent (spec: stderr)
- [ ] `trade`: same for analyze phase

### Task 3: AskService + CLI

**Files:**
- Create: `src/sigforge/application/ask_service.py`
- Modify: `src/sigforge/cli/analysis.py`
- Test: `tests/test_ask_service.py`

- [ ] Ask reads cache/snapshot headlines only; never creates approval
- [ ] CLI `sig-forge ask "..."` with optional `--symbol`

### Task 4: Terminal HITL

**Files:**
- Modify: `src/sigforge/cli/trade.py`
- Modify: `src/sigforge/application/trade_service.py` if needed

- [ ] After pending approval, if TTY and not confirm/json/auto_confirm: `input y/N` → confirm/reject
- [ ] Non-TTY: print `trade-confirm <id>` hint

### Task 5: news_digest + admin

**Files:**
- Create: `src/sigforge/layer3_research/plugins/news_digest.py`
- Modify: `plugin_registry.py`, `cli/admin.py`
- Test: unit with fake news items

### Task 6: Docs + verify

- [ ] Update README CLI section briefly
- [ ] Mark spec status 已批准/已实现中
- [ ] Run targeted pytest

**Commits:** 用户未要求频繁 commit；实现完成后可一次提交（仅当用户要求时）。
