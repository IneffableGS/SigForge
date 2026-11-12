# 量化研究工作台重构（第一阶段）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把"研究与假设实验室"和"模型与策略引擎"重组成"假设 → 因子 → 评价 → 模型 → 策略 → 回测"的主线，并让因子成为一等对象；全部只读。

**Architecture:** 后端新增 4 个只读读模型和 1 个诊断模块，经一个新的 bridge 路由模块暴露 7 条 GET；所有读模型只读已有文件（因子库、探索台账、筛选报告、孵化规格与证据、登记表），不在请求路径上计算。前端重排两个工作台的子页，新增因子库与策略两个视图，其余视图在原组件上改造；对象之间用路由的第三段（`#/research/factors/<条目>`）互相链接。

**Tech Stack:** Python 3 / FastAPI / pydantic（后端）；React 19 / Vite 6 / Tailwind 4 / vitest（前端）；不新增依赖。

**Spec:** `docs/superpowers/specs/2026-11-11-quant-research-workbench-design.md`（调研依据 `2026-11-11-quant-research-reference-study.md`；原型 `prototypes/2026-11-11-quant-research-workbench.html`）

## Global Constraints

- 只读：不新增任何写接口；现有的候选批准 / 拒绝与草稿登记保持原样。
- 不改动的文件：Frozen Zone；被哈希锁定的 `layer7_evolution/research/factor_screen.py`、`weekly_discovery.py`、`alpha/measure.py`、`layer2_factor/{research_panels,index_panels,pit_price_panel}.py`、`layer0_universe/*`；实验交易器导入的模块（`application/{experimental_live,sleeves,ladder,leg_exits,event_risk,event_sleeve,low_vol_book,trend_book}.py`、`layer2_factor/portfolio_risk.py`）；任何历史证据、预注册与锁。
- 新代码只放在新模块里；对已有文件的修改限于 `api/frontend_bridge.py`（挂载一行）、`scripts/research/factor_screen_run.py`（写报告后追加一步，失败不影响筛选）、前端文件、文档。
- 读不到的数据返回 `null` 或空列表并带 `source` / `detail`；不返回占位数字。UNKNOWN / INSUFFICIENT / NOT_RUN 原样传递。
- 对象之间只按声明字段精确连接（设计方案 4.2）；连不上为 `null`。
- 探索类数字带 `stat_kind: "EXPLORATORY"`。诊断只在台账记录的窗口内计算，并与记录的 `net_turnover_scaled_bps` 核对（容差 1e-6 bps）；不一致不输出序列。
- 命名：不使用过程标签；"候选"写全称（待预注册候选 / 认证候选）。新概念登记到 `docs/architecture/naming-conventions.md` 3.4。
- 前端：`apiFetch()` 的路径必须是字面量或模板字面量（`tests/characterization/test_frontend_api_contract.py`）；界面文字全部进 i18n（中英并排，源码里不出现中文字符）；沿用 `Panel` / `ScreenHead` / `Readout` / `Tag` 与 `sf-*` 样式，不新增设计 token。
- 测试不读真实 `data/`、当前日期：注入 `tmp_path` 与固定时钟。`config/` 与 `docs/registries/` 是受版本控制的文件，可以读。
- 不提交、不推送；完成后由所有者决定。`docs/**` 是按字节比较的文件：新文件用 LF；修改 CRLF 文件（`naming-conventions.md`、`CHANGE-LEDGER.md`）用 Python 按字节改。

## Review Focus

1. **面板在筛选之后被重建。** 诊断按当前面板重算会多出新的一周 → `diagnose` 必须按记录的 `first_ts`–`last_ts` 截窗并核对；核对失败返回 `NOT_RECONCILED`，不带序列（Task 2 的测试）。
2. **数据目录是空的或缺文件**（CI、新机器、`serve-trading` 的工作区未建）→ 7 条接口都返回 200 和空结构，不抛 500（Task 6 的测试）。
3. **证据文件形状不一**（顶层 `weeks`、`trials` 里的 `weeks`、`variants`、只有 `events`、没有 `decision`）→ 策略读模型逐类处理，缺字段为 `null`（Task 4 的测试用四种形状各一份）。
4. **规格文件在运行之后被改过** → 策略行给出 `spec_matches: false`，页面标出，不静默显示（Task 4 的测试）。
5. **旧地址与带第三段的地址** → `#/research/pipeline`、`#/research/screening`、`#/research/scorecard`、`#/research/lifecycle`、`#/models/evaluation` 落到新子页；`#/research/factors/NOPE` 落到因子库且不选中任何条目（Task 7 的测试）。

---

## 文件结构

后端（新建）：

| 文件 | 职责 |
|---|---|
| `src/sigforge/layer2_factor/research_factor_catalog.py` | 研究面板 11 个因子的结构化定义 |
| `src/sigforge/layer7_evolution/research/factor_diagnostics.py` | 一次筛选的分解与核对；批次诊断与相关性的落盘 |
| `scripts/research/factor_diagnostics.py` | 上者的命令行入口（补算用） |
| `src/sigforge/application/factor_catalog.py` | 因子库读模型、探索台账读模型 |
| `src/sigforge/application/strategy_research.py` | 策略读模型、模型实验读模型 |
| `src/sigforge/application/research_workflow.py` | 研究主线读模型 |
| `src/sigforge/api/bridge_research_catalog.py` | 7 条 GET 路由 |

前端（新建）：`utils/researchObjects.ts`（类型与纯函数）、`hooks/useResearchObjects.ts`、`components/ui/StageLine.tsx`、`components/ui/Go.tsx`、`components/charts/SignedColumns.tsx`、`components/ResearchOverviewView.tsx`、`components/FactorLibraryView.tsx`、`components/FactorDiscoveryView.tsx`、`components/HypothesisValidationView.tsx`、`components/ModelExperimentsView.tsx`、`components/StrategyResearchView.tsx`，以及 i18n 命名空间 `flow`（重写）、`factors`、`discovery`、`validation`、`experiments`、`backtests`。

前端（删除）：`components/ResearchPipelineView.tsx`、`components/ResearchScreeningView.tsx`、`hooks/useResearchFlow.ts`、`utils/researchFlow.ts` 及其测试、i18n `pipeline` / `screening` 中不再使用的键。

---

### Task 1: 研究面板因子的定义

**Files:** Create `src/sigforge/layer2_factor/research_factor_catalog.py`；Test `tests/test_research_factor_catalog.py`

**Interfaces — Produces:**

```python
@dataclass(frozen=True)
class ResearchFactorDefinition:
    factor_id: str
    family: str            # "price" | "funding" | "derivative_metrics"
    formula: str           # 一行，取自面板模块的 docstring
    inputs: tuple[str, ...]  # 字段代号：close / quote_volume / funding_rate / open_interest_value / taker_buy_sell_ratio / long_short_account_ratio / top_trader_position_ratio
    lookback_days: int
    min_data: str          # 最少数据规则，一行
    module: str            # 计算它的模块路径

RESEARCH_FACTOR_DEFINITIONS: Mapping[str, ResearchFactorDefinition]
FORWARD_RETURN: Mapping[str, str]   # {"1d": "...", "1w": "..."}：两个面板的前瞻收益定义
def definition_row(factor_id: str) -> dict[str, Any] | None
```

- [ ] 测试：`set(RESEARCH_FACTOR_DEFINITIONS) == set(research_panels.FACTOR_IDS)`；每个 `family` 等于 `weekly_discovery.FACTOR_FAMILY[factor_id]`（`ret_1d` 等价格因子为 `price`）；`definition_row("nope") is None`；`lookback_days` 取值：`ret_1d` 2、`ret_7d` 8、`ret_28d` 29、`vol_28d` 29、`size_qv90` 90、`amihud_28d` 29、`funding_7d` 7、`oi_chg_7d` 8、三个比值因子 7。
- [ ] 实现并通过。公式文本逐字来自 `pit_price_panel.py`、`index_panels.py`、`research_panels.py` 的 docstring。

### Task 2: 因子诊断

**Files:** Create `src/sigforge/layer7_evolution/research/factor_diagnostics.py`、`scripts/research/factor_diagnostics.py`；Modify `scripts/research/factor_screen_run.py`（`out.write_text(...)` 之后追加）；Test `tests/test_factor_diagnostics.py`

**Interfaces — Consumes:** `factor_screen.{load_panel_factor,long_short_periods,scored_timestamps}`、`layer2_factor.ic.spearman`。

**Produces:**

```python
RECONCILE_TOLERANCE_BPS = 1e-6
BUCKETS = 5
DIAGNOSTICS_RELDIR = Path("research") / "factor_diagnostics"
STATUS_RECONCILED, STATUS_NOT_RECONCILED, STATUS_NOT_AVAILABLE = "RECONCILED", "NOT_RECONCILED", "NOT_AVAILABLE"

def decompose(factors, forwards, *, direction: str, cost_bps: float, baselines=None,
              rebalance_every: int = 1, weighting: str = "equal", risk=None) -> dict[str, Any]
# {"series": [{"ts","rank_ic","gross_bps","turnover","net_bps","symbols"}], "buckets_bps": [5 x float|None], "by_year": {"2024": {"periods": int, "mean_net_bps": float}}}
# buckets：按方向排序后五等分，第 1 组最不看好、第 5 组最看好；值为该组平均前瞻收益（bps）

def diagnose(card, factors, forwards, *, cost_bps: float, baselines=None, risk=None) -> dict[str, Any]
# card 状态不是 OK → {"status": NOT_AVAILABLE, "reason": ...}
# 把 forwards 截到 card["first_ts"] <= ts <= card["last_ts"] 后 decompose；
# 期数等于 card["n_periods"] 且 |mean(net_bps) - card["net_turnover_scaled_bps"]| <= 容差 → RECONCILED（带分解），否则 NOT_RECONCILED（只带 recorded / recomputed 两个数与 reason）

def rank_correlation(panels: Mapping[str, Panel], *, min_symbols: int = 10) -> dict[str, Any]
# {"ids": [...], "matrix": [[float|None]]}：两两截面秩相关的时间均值，对角线 1.0；只用因子值

def write_batch(report: Mapping[str, Any], data_dir: Path, *, cost_bps: float) -> dict[str, str]
# 只处理 source == "research_panel" 且带 library_entry 的结果；按 factor_screen_run 的同一方式读面板；
# 写 <data>/research/factor_diagnostics/<batch_id 小写>/<条目>.json 与 correlation.json；返回 {条目: 状态}
```

落盘文件字段：`batch_id, library_entry, factor, panel, direction, spec_sha256, generated_at, stat_kind="EXPLORATORY", status, reason, recorded_net_bps, recomputed_net_bps, window, cost_bps_round_trip`，RECONCILED 时另有 `series, buckets_bps, by_year`。

- [ ] 测试（合成面板：60 个时点 × 12 个合约，因子与前瞻收益正相关）：
  - `decompose` 的 `mean(net_bps)` 等于同参数 `screen_factor` 的 `net_turnover_scaled_bps`，期数等于 `n_periods`；
  - `diagnose` 用 `screen_factor` 的卡片 → `RECONCILED`；在面板末尾再加一个时点后仍 `RECONCILED`（截窗）；改动窗口内一个前瞻收益 → `NOT_RECONCILED` 且没有 `series`；卡片 `INSUFFICIENT` → `NOT_AVAILABLE`；
  - `direction="short"` 时 `buckets_bps` 与 `long` 的顺序相反；完全预测的因子 `buckets_bps` 单调上升；
  - `rank_correlation`：同一面板对自己为 1.0，对取负的面板为 −1.0，公共合约少于 `min_symbols` 的时点不计；
  - `write_batch`：用 `tmp_path` 下手建的 SQLite 面板（表 `factor_values(ts, symbol, factor_id, value)`、`forward_returns(ts, symbol, horizon, return_pct)`）和一份报告，写出文件且状态为 `RECONCILED`；非 `research_panel` 的结果被跳过。
- [ ] 实现并通过。
- [ ] `factor_screen_run.py`：写报告后 `try: write_batch(report, data, cost_bps=cost) except Exception as exc: print(f"diagnostics skipped: {exc}")`；测试：`write_batch` 抛错时 `main` 仍返回 0、报告仍写出。
- [ ] 脚本 `scripts/research/factor_diagnostics.py --report <factor_screen_*.json> [--data-dir data]`：读报告与其规格的 `cost_bps_round_trip`，调用 `write_batch`，打印各条目状态；任何条目 `NOT_RECONCILED` 时退出码 1。

### Task 3: 因子库与探索台账读模型

**Files:** Create `src/sigforge/application/factor_catalog.py`；Test `tests/test_factor_catalog.py`

**Interfaces — Consumes:** Task 1、Task 2 的落盘文件、`weekly_discovery.{load_factor_library,window_start,quarter_of,SELECTION_RULE,passes}`、`deflated_sharpe.expected_maximum_sharpe`、`literature_registry`、`low_vol_unit.{UNIT_ID,FACTOR_ID}`。

**Produces:**

```python
REPO_ROOT: Path
def factor_catalog(data_dir: Path, *, root: Path = REPO_ROOT) -> dict[str, Any]
def factor_detail(data_dir: Path, entry_id: str, *, root: Path = REPO_ROOT) -> dict[str, Any] | None
def exploration_ledger_view(data_dir: Path, *, now: datetime | None = None) -> dict[str, Any]
def library_screens(data_dir: Path) -> dict[str, list[dict[str, Any]]]   # 条目 → 历次筛选（新的在前）
```

`factor_catalog` 的返回：

```
{"library": {"library_id", "declared_at", "library_sha256", "detail"},
 "entries": [{"id","factor","family","panel","direction","rationale","reference","reference_title",
              "definition": definition_row|None, "latest_screen": {...}|None, "screens": int,
              "status": "IN_LIBRARY"|"SCREENED"|"PENDING_PREREGISTRATION"|"PREREGISTERED"|"LAPSED"|"DECLINED",
              "passed": bool|None, "unit_id": str|None}],
 "unlisted_factors": [definition_row],          # 在面板里但没有库条目
 "correlation": {"ids","matrix","batch_id"}|None,
 "panels": panels_status 的 {"finished_utc","library_sha256","price_start","derivative_start","panels"}|None,
 "trials_total": int, "selection_rule": str, "stat_kind": "EXPLORATORY", "source": str}
```

`latest_screen` / `library_screens` 的每项：`batch_id, generated_at, spec_sha256, quarter, period, number_of_trials` 加探索卡字段（`status, reason, n_periods, first_ts, last_ts, rank_ic_mean, rank_ic_t, direction_rank_ic_mean, incremental_rank_ic_mean, incremental_rank_ic_t, gross_bps, mean_turnover, net_turnover_scaled_bps, scaled_net_boot_lo_bps, scaled_net_boot_hi_bps, deflated_sharpe_probability, leg_liquidity_usdt, cost_bps_round_trip, quantile, weighting, baselines`）。

`factor_detail` = 条目行 + `screens`（全部）+ `diagnostics`（最新批次的落盘文件；没有则 `{"status": "NOT_AVAILABLE", "reason": ...}`）+ `data_window: {"start", "reason": "PRICE_FULLY_USED"|"EARLIER_HISTORY_RESERVED"}` + `forward_return`（Task 1 的定义）+ `links: {"units": [{"unit_id","via": "discovered_unit"|"declared_factor"}], "models": [strategy_id], "strategies": [strategy_id]}`。`links.models` / `links.strategies` 由调用方传入的策略行算出（见 Task 5 的 `factor_uses`），本模块不依赖 Task 4。

`exploration_ledger_view` 的返回：

```
{"total": int, "batches": [{"unit_id","first_day","trials","cumulative","kind": "discovery"|"unit"|"strategy","spec_sha256","noise_benchmark_sharpe"}],
 "noise_benchmark": {"sample_periods": int|None, "periods_per_year": 52, "assumption": "independent trials, normal returns, true Sharpe 0"},
 "weekly": weekly_status|None, "selection_rule": str, "quarter": str, "next_full_screen": str, "stat_kind": "EXPLORATORY", "source": str}
```

`kind`：`DISCOVERY` 开头为 `discovery`，`H-` 开头为 `unit`，其余 `strategy`。`noise_benchmark_sharpe = expected_maximum_sharpe(number_of_trials=累计, sharpe_variance=1/(n-1)) * sqrt(52)`，`n` 取最新每周批次里最大的 `n_periods`；没有批次时为 `None`。`next_full_screen` 是 `now` 所在季度的下一个季度（如 `2027Q1`）。

- [ ] 测试（`tmp_path` 数据目录；因子库用仓库里的真实文件）：
  - 空数据目录：`entries` 10 条、状态全为 `IN_LIBRARY`、`latest_screen is None`、`correlation is None`、`trials_total == 0`；`unlisted_factors` 的 id 为 `["ret_1d"]`；
  - 写入一份带 `library_entry` 的报告和 `candidates.json` 后：对应条目 `SCREENED` / `PENDING_PREREGISTRATION`，`screens` 计数正确，没有 `library_entry` 的早期结果不归到任何条目；
  - `factor_detail("LOWVOL-28D-1W")`：`data_window.reason == "PRICE_FULLY_USED"`，`links.units` 含 `{"unit_id": "H-LOWVOL-1W", "via": "declared_factor"}`；`factor_detail("FUNDING-7D-1W")` 的 `reason == "EARLIER_HISTORY_RESERVED"`；未知条目返回 `None`；没有诊断文件时 `diagnostics.status == "NOT_AVAILABLE"`；
  - 台账三行（`DISCOVERY-A` 两条、`S9-X` 一条）：`cumulative` 为 2、3，`kind` 正确；`now=2026-11-11` 时 `quarter == "2026Q4"`、`next_full_screen == "2027Q1"`；没有每周批次时 `noise_benchmark_sharpe is None`；
  - 因子库文件损坏（`root` 指向放了坏 JSON 的临时目录）：`entries == []` 且 `library.detail` 非空，不抛异常。
- [ ] 实现并通过。

### Task 4: 策略与模型实验读模型

**Files:** Create `src/sigforge/application/strategy_research.py`；Test `tests/test_strategy_research.py`

**Produces:**

```python
SPEC_RELDIR = Path("config/research/incubation")
EVIDENCE_RELDIR = Path("research") / "incubation"
def strategy_table(data_dir: Path, *, root: Path = REPO_ROOT) -> dict[str, Any]
def strategy_detail(data_dir: Path, strategy_id: str, *, root: Path = REPO_ROOT) -> dict[str, Any] | None
def model_experiments(data_dir: Path, *, root: Path = REPO_ROOT) -> dict[str, Any]
def factor_uses(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, list[str]]]   # 因子 → {"models": [...], "strategies": [...]}
```

策略行：

```
{"strategy_id","name","kind": "weekly_book"|"event"|"model"|"exit_rule","declared_at","spec","spec_sha256","literature": [...],
 "signal": str|None, "factor_ids": [...],                      # 规格 rule.factor_id，或 features.panel + features.funding
 "evidence": {"file","evaluated_at","nature": "holdout"|"exploratory"|None,"spec_matches": bool|None,
              "sample": {"unit": "week"|"event", "n": int}|None,
              "headline": {"trial","mean","mean_2x_cost","sharpe_annualized","p_positive_2x_cost","mean_turnover"}|None,
              "decision": str|None, "decision_rule": str|None}|None,
 "scope": {"sleeve_id","environments"}|None}
```

- `kind`：规格有 `events` → `event`；有 `exit` 或 `variants` → `exit_rule`；有 `features` → `model`；否则 `weekly_book`。
- `nature`：规格 `stage` 含 "holdout" → `holdout`；`evidence_kind` / `evidence_status` 以 "exploratory" 开头 → `exploratory`。
- `spec_matches`：证据里的 `spec_sha256` 与规格文件当前的 sha256（LF 归一）是否相等；证据没有该字段为 `None`。
- `headline`：证据的 `summary`（周度取 `mean_weekly*`，事件取 `mean_net*`）；否则 `chosen_trial` 的 `summary`；否则规格 `trials` 的第一个（S2 的可交易形态）；`variants` 类为 `None`。
- `scope`：签字范围文件 `sleeves[].rule == strategy_id` 的那一项，只取 `id` 与 `environments`（级别与资金只在需要 key 的 `/api/experimental/{env}/strategies` 里）。范围里 `rule` 没有对应规格的（如 `H-LOWVOL-1W`）另出一行：`kind: "weekly_book"`、`name: None`、`evidence: None`、`unit_id: rule`。

`strategy_detail` = 行 + `spec_fields`（规格里的 `rule, book, universe, features, target, walk_forward, holdout, statistics, costs, window, events, trade, exit, comparators, stage, evidence_kind, evidence_status, decision_rule, expectation_rule, one_shot, status, origin`，原样）+ `series: {"unit","trial","points": [{"day","net","net_2x_cost"}]}|None` + `trials: [{"trial","model","role","summary","rank_ic_mean","rank_ic_weeks","per_year_net"}]` + `variants: [{"variant","summary","mean_turnover_usdt"}]` + `events: {"by_kind","by_year"}|None` + `confirmatory: {"verdict","evaluated"}|None`（`confirmatory_tests.json` 里 `unit_id == strategy_id`）。

`model_experiments`：`{"experiments": [{"strategy_id","name","spec","decision","decision_rule","chosen_trial","dataset": {"universe","features","target","walk_forward","rows"}, "feature_factor_ids": [...], "samples": {"weeks_with_rows","mean_symbols"}, "trials": [{"trial","model","summary","rank_ic_mean","rank_ic_weeks","per_year_net","correlation","importance_gain","retrainings","series": [...]}]}], "volatility": {"file","generated_at","kind","summary"}|None, "stat_kind": "EXPLORATORY", "source": str}`。实验 = 规格的 `trials` 里有 `model` 字段的策略。`volatility` 取最新的 `research/vol_model_eval_*.json`。

- [ ] 测试（`root` 与数据目录都用 `tmp_path`，各写四种形状的规格与证据：顶层 `weeks` 的保留样本、`trials` 带 `weeks` 与 `model` 的模型、`variants` 的退出规则、只有 `events` 的事件；另加一份范围文件）：
  - 四行的 `kind`、`nature`、`sample`、`headline` 各自正确；`variants` 类 `headline is None`；
  - 改动规格文件一个字节后 `spec_matches is False`；
  - 范围里 `rule` 等于某策略 → `scope.sleeve_id` 正确且响应里没有 `tier`；`rule` 没有规格 → 多一行 `unit_id`；
  - 没有证据文件的规格：`evidence is None`；证据目录不存在：返回规格行、不抛异常；
  - `strategy_detail` 的 `series.points` 长度等于周数；未知策略返回 `None`；
  - `model_experiments` 只含带 `model` 的；`factor_uses` 把 `features.panel` 归到 `models`、`rule.factor_id` 归到 `strategies`。
- [ ] 实现并通过。

### Task 5: 研究主线读模型

**Files:** Create `src/sigforge/application/research_workflow.py`；Test `tests/test_research_workflow.py`

**Produces:** `def research_workflow(data_dir: Path, *, root: Path = REPO_ROOT, now: datetime | None = None) -> dict[str, Any]`

```
{"stages": [{"id": "hypothesis"|"factor"|"evaluation"|"model"|"strategy"|"validation", "counts": {...}}],
 "exits": {"incubation": {"in_scope": [{"sleeve_id","rule","environments"}]},
           "certification": {"certified_candidates": int, "decisions": [{"path","decision"}]}},
 "hypotheses": [{"id","kind": "factor"|"strategy"|"unit","statement": str|None,"literature": [...],"record": str|None,
                 "quantified_as": {"type": "factor_entry"|"strategy"|"unit","id"},"stage": str,"verdict": str|None}],
 "queue": {"pending_candidates": [...], "units_due": [{"unit_id","projected_completion"}]},
 "not_implemented": [{"id","current_practice"}], "source": str}
```

各阶段 `counts`：`hypothesis {factor_entries, strategy_specs}`；`factor {panel_factors, weekly_timestamps, daily_timestamps, panels_built_at}`；`evaluation {trials_total, quarter, screened_this_quarter, library_entries, passed, pending_candidates}`；`model {experiments, trials, volatility_models}`；`strategy {specs}`；`validation {evidence_files, entered_tier0, not_entered, units_waiting, units_withdrawn, confirmatory_tests}`。读不到的为 `None`。

`hypotheses`：因子库条目（`stage` = 条目状态，`verdict` = `PASSED` / `NOT_PASSED` / `None`）+ 策略行（`stage` = `IN_SCOPE` / `EVALUATED` / `DECLARED`，`verdict` = 证据的 `decision`）+ `single_evaluations/status.json` 里不属于前两者的单元（`stage` = 单元状态）。`queue.units_due`：`projected_completion` 在 `now` 之后 30 天内的 WAITING 单元。

`not_implemented` 的 id：`factor_proposal`、`model_training_ui`、`strategy_backtest_ui`、`unified_backtest_engine`，以及仅当最新波动率评估的 `kind` 含 "not wired into sizing" 时的 `volatility_sizing`。

- [ ] 测试：空数据目录下六个阶段齐全、`hypothesis.factor_entries == 10`、其余读不到的为 `None` 或 0，不抛异常；写入单元状态后 `units_due` 只含 30 天内的；写入 `kind` 含 "not wired into sizing" 的评估后 `not_implemented` 多一项、去掉该字样后少一项；`hypotheses` 里因子条目与策略各自的 `quantified_as` 正确。
- [ ] 实现并通过。

### Task 6: 路由、契约与补算

**Files:** Create `src/sigforge/api/bridge_research_catalog.py`；Modify `src/sigforge/api/frontend_bridge.py`（`mount_frontend` 挂载）；Test `tests/test_bridge_research_catalog.py`；Regenerate `tests/characterization/golden/api_routes.json`、`frontend/openapi.json`、`frontend/src/generated/openapi.d.ts`

路由（全部 GET、公开读、`run_in_threadpool`、数据目录取 `workspace_data_dir(request) or Path("data")`）：`/api/research/workflow`、`/api/research/factors`、`/api/research/factors/{entry_id}`、`/api/research/exploration-ledger`、`/api/research/strategies`、`/api/research/strategies/{strategy_id}`、`/api/models/experiments`。未知 `entry_id` / `strategy_id` 返回 404（`detail` 为 `UNKNOWN_FACTOR_ENTRY` / `UNKNOWN_STRATEGY`）。

- [ ] 测试（沿用 `tests/test_bridge_research_screening.py` 的 `_client`）：7 条路由在空数据目录下都是 200；不带 key 也是 200；两个详情路由对未知编号 404；`/api/research/factors` 的条目数等于因子库条目数；`/api/research/strategies` 的响应里任何层级都没有 `tier` 键。
- [ ] 实现、挂载并通过；`pytest -q tests/characterization` 先失败（路由表变了），运行 `python scripts/dev/regen_characterization_golden.py` 与 `python scripts/dev/export_openapi.py`、`cd frontend && npm run gen:api` 后通过；逐行核对 golden 的 diff 只多这 7 条。
- [ ] 补算：`python scripts/research/factor_diagnostics.py --report data/research/factor_screen_discovery-weekly-20261108.json`，10 个条目应全部 `RECONCILED`。

### Task 7: 前端路由、文案与共用部件

**Files:** Modify `frontend/src/utils/routes.ts`、`utils/__tests__/routes.test.ts`、`utils/workflowOverview.ts`、`hooks/useHashRoute.ts`、`App.tsx`、`i18n/messages/{app,header,index}.ts`；Create `utils/researchObjects.ts`（+ 测试）、`hooks/useResearchObjects.ts`、`components/ui/{StageLine,Go}.tsx`、`components/charts/SignedColumns.tsx`

- `AppRoute` 增加 `item: string | null`（路径第三段，原样保留）；`formatRoute` 输出第三段。
- `DEFAULT_SUB.research = 'overview'`、`DEFAULT_SUB.models = 'experiments'`；`SUBS.research = ['overview','factors','discovery','validation','evidence','literature']`；`SUBS.models = ['experiments','backtests','strategies','runs','attribution','channels']`。
- `MOVED` 增加：`research/pipeline → research/overview`、`research/screening → research/discovery`、`research/scorecard → research/validation`、`research/lifecycle → research/validation`、`models/evaluation → models/experiments`；`LEGACY.scorecard → research/validation`、`LEGACY.radar → research/overview`；已有的 `research/radar`、`governance/scorecard` 改指新子页。
- 显示名：工作台 `因子与假设研究` / `模型与策略`（英文 `Factor & Hypothesis Research` / `Models & Strategies`）；子页 `研究主线 / 因子库 / 因子挖掘 / 假设与验证 / 证据与认证 / 量化核心论文库` 与 `模型实验 / 策略构建与回测 / 孵化运行 / 运行明细 / 交易归因 / 执行通道与风控`。
- `researchObjects.ts`：7 个响应的 TS 类型；纯函数 `entryStatusTone(status)`、`decisionKind(decision) → 'entered'|'notEntered'|'adopted'|'notAdopted'|'kept'|'other'|null`、`cumulative(values)`、`bps(v, digits)`、`pct(v, digits)`、`shortHash(h)`、`isoDay(ts)`。
- `useResearchObjects.ts`：`useResearchWorkflow()`、`useFactorCatalog()`、`useFactorDetail(id)`、`useExplorationLedger()`、`useStrategyTable()`、`useStrategyDetail(id)`、`useModelExperiments()`；各自 `{ data, error, loading, refresh }`，路径为字面量。
- `StageLine`：`<StageLine stage input output />` 渲染页头下那一行；`Go`：站内链接（从 `ResearchPipelineView` 提出）；`SignedColumns`：单序列、零基线、可正可负的细柱图（悬停读数、可选柱顶数值），配色取 `theme/chartPalette.ts`。

- [ ] `routes.test.ts`：新默认子页；5 条新搬家规则与 2 条改指；`parseRoute('#/research/factors/LOWVOL-28D-1W')` 的 `item`；未知子页带第三段时回落默认子页且 `item` 为 `null`；`formatRoute` 往返。
- [ ] `researchObjects.test.ts`：`decisionKind` 对 `ENTER_TIER0`、`NOT_ENTERED`、`ADOPT S1X-SHORT-BR2`、`NONE_ADOPTED: …`、`KEEP …`、`null`；`cumulative([1, null, 2])` 为 `[1, null, 3]`；`bps` / `pct` 对 `null` 返回 `'--'`。
- [ ] 实现；`npm run check` 与 `npm test` 通过（此时各新子页先渲染占位的 `ScreenHead`，下面的任务逐个替换）。

### Task 8: 研究主线页

**Files:** Create `frontend/src/components/ResearchOverviewView.tsx`；Rewrite `i18n/messages/flow.ts`；Delete `ResearchPipelineView.tsx`、`hooks/useResearchFlow.ts`、`utils/researchFlow.ts`、`utils/__tests__/researchFlow.test.ts`

读 `useResearchWorkflow()` 与现有的 `/api/lifecycle/recommendations`（待批草稿数）。区块：读数条（因子库条目、累计试验、在评估单元、在范围内的策略、认证候选）；六阶段表（阶段名、做什么、输入、输出为 i18n 固定文案，"现在"由 `counts` 填充，"去处"为 `Go` 链接）；两个出口；待你处理；没有的能力（`not_implemented` 的 id 映射到 i18n，`current_practice` 原样显示）。

- [ ] 实现；手工核对与原型一致；`npm run check`、`npm test` 通过。

### Task 9: 因子库页

**Files:** Create `frontend/src/components/FactorLibraryView.tsx`、`i18n/messages/factors.ts`

读 `useFactorCatalog()`；选中条目来自 `route.item`（没有或未知时不选，页面提示点一行）；选中后读 `useFactorDetail(id)`。区块按设计方案 6.2：读数条、因子表（点行改 `route.item`）、条目详情（输入 / 过程 / 输出三栏；诊断为 `RECONCILED` 时画累计净收益折线、逐期 RankIC 细柱、五分位柱、分年表，否则显示状态与原因）、相关性矩阵（正相关用主序列色、负相关用第二序列色，透明度随绝对值，格内写数值）、研究池与面板（并入原筛选页的指数成员与研究池成员，默认折叠成员名单）。

- [ ] 实现；`npm run check`、`npm test` 通过。

### Task 10: 因子挖掘页

**Files:** Create `frontend/src/components/FactorDiscoveryView.tsx`、`i18n/messages/discovery.ts`；Delete `ResearchScreeningView.tsx`；Keep `utils/screening.ts` 中仍被使用的函数

读 `useExplorationLedger()` 与现有的 `/api/research/screening`。区块按 6.3：读数条、迭代轨迹（表 + 累计试验折线 + 噪声基准折线，图注写明假设）、批次明细（沿用原表）、待预注册候选（原样搬入批准 / 拒绝的确认流程）、规则原文、新因子怎样进入（现在的做法；"提交因子提案"标未实现）。

- [ ] 实现；候选批准 / 拒绝的请求体与原来逐字段一致；`npm run check`、`npm test` 通过。

### Task 11: 假设与验证页、证据与认证页、论文库链接

**Files:** Create `frontend/src/components/HypothesisValidationView.tsx`、`i18n/messages/validation.ts`；Modify `ResearchEvidenceView.tsx`（移走确认性检验与数据使用登记两块，改页头与阶段行）、`LiteratureLibraryView.tsx`（两处链接）

- 假设与验证：读数条；假设总表（`workflow.hypotheses`，"量化为"链接到因子条目或策略）；在途验证（`screening.units`）；确认性检验登记与数据使用登记（从证据页原样搬来）；旧账本（一个展开按钮，展开后渲染现有的 `AlphaScorecardView`、`StrategyLifecycleView`、`CopilotPanel`，文案写明是旧验证流程）。
- 证据与认证：保留数据集、研究运行、证据表、声明闸门、证据链、认证标准、认证决定。
- 论文库：详情里列出 `reference.literature` 等于该论文的因子条目并链接；`sigforge_refs` 的 `unit:` 链接到 `#/research/validation`，`batch:` 链接到 `#/research/discovery`。页面其余内容不变。

- [ ] 实现；`npm run check`、`npm test` 通过。

### Task 12: 模型实验页与策略页

**Files:** Create `frontend/src/components/ModelExperimentsView.tsx`、`StrategyResearchView.tsx`、`i18n/messages/{experiments,backtests}.ts`；Modify `AIModelRegistryView.tsx`（改为可嵌入的"已冻结"区块，去掉自己的页头）、`StrategyDeskView.tsx`（每行加"研究证据"链接）

- 模型实验（6.7）：读 `useModelExperiments()`；每个实验一个面板（数据集 / 试验 / 判定三栏，试验表点行切换曲线）；波动率模型；已冻结（默认折叠，展开后渲染原注册表与评估内容）；没有的能力。
- 策略构建与回测（6.8）：读 `useStrategyTable()`、`useStrategyDetail(route.item)`，并尝试读 `/api/experimental/{env}/strategies` 取在册级别（没有 key 或失败时该列显示 "--" 并说明）。策略表、详情三栏（`spec_matches === false` 时标出）、累计周收益折线（成本一倍为主序列色、成本加倍为第二序列色）、谱系、没有的能力。

- [ ] 实现；`npm run check`、`npm test`、`npm run build` 通过。

### Task 13: 文档与登记

**Files:** Modify `docs/architecture/naming-conventions.md`（3.4 增改行：工作台改名、新子页、新读模型与接口、因子诊断、研究面板因子定义）、`docs/governance/CHANGE-LEDGER.md`（一条变更记录）、`DESIGN.md`（涉及这两个工作台子页名称与构图的段落）、`CLAUDE.md`（bridge 模块清单加 `bridge_research_catalog`）、设计方案（实施中与方案不一致之处回写）

- [ ] 完成；`pytest -q tests/characterization tests/governance`、`python -m sigforge.governance check --format json` 通过或与改动前一致。

### Task 14: 全量验证

- [ ] `ruff check src tests scripts`；后端 `pytest -q -n 8 --dist load --timeout=900 -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py`；前端 `npm run check && npm test && npm run build`。
- [ ] 临时后端（:8011，独立数据目录放 `data/research` 等的只读副本）+ 临时前端（:3011）：逐页核对 12 个子页、旧地址改写、对象间链接、1440 与 390 宽度无横向溢出、控制台无报错；不重启 :8000。
- [ ] 对照设计方案第 11 节的 8 条验收标准逐条写结论。
