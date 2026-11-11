# 表达式因子与因子提案（第二阶段）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 新因子作为一条受限的表达式进入因子库：提案 → 校验 → 所有者批准入库 → 现有的每周发现。

**Architecture:** 表达式核心（解析、规范形式、静态分析、求值）与按版本命名的算子集分开；表达式因子由每日面板构建算进研究池面板，成为一个普通的因子编号，筛选、记账、诊断全部走现有路径。提案存在工作区数据目录，校验在子进程里运行，批准只在因子库文件末尾追加。

**Tech Stack:** Python（`ast`、numpy）、FastAPI、React；不新增依赖。

**Spec:** `docs/superpowers/specs/2026-11-11-factor-proposal-design.md`；所有者决定 `docs/governance/2026-11-11-factor-proposal-decision.md`（HG-FACTOR-PROPOSAL-1111）。

## Global Constraints

- 不改任何已被预注册锁哈希的文件（`factor_screen.py`、`alpha/measure.py`、`index_panels.py`、`pit_price_panel.py` 等），不改 `scripts/research/factor_screen_run.py` 的筛选逻辑，不改任何阈值。
- 对 `weekly_discovery.py`、`discovered_unit.py`、`scripts/research/build_research_panels.py` 的修改必须让**没有表达式条目的因子库行为与原来相同**：现有 10 个条目的面板值、批次规格、筛选结果不变。
- 表达式不使用 `eval`；只接受白名单语法；延迟与窗口只接受正整数；窗口统计量逐窗计算，价格不变的窗口标准差是精确的 0。
- 缺失永不变成零；除以零、非正数取对数、无穷大都是缺失。
- 非价格数据族的字段在该族 `FAMILY_START` 之前一律是缺失。
- 校验不读前瞻收益。筛选只由每周发现执行。
- 批准与停筛：需要 API key、重新输入条目编号、填写姓名；因子库文件只追加，原有字节不变（写之前核对"原文重新序列化后逐字节相同"，不同则拒绝）。
- 实验交易器导入的模块、冻结区、历史证据一律不碰。测试不读真实 `data/`（复现测试除外：用 `requires_local_data` 标注）。
- 不提交；完成后由所有者决定。

## Review Focus

1. **没有表达式条目时的回归**：面板构建、库校验、批次规格与改动前逐字节相同（Task 2 的测试）。
2. **前视写不出来**：`delay(x, 0)`、`delay(x, -1)`、`ts_mean(x, 0)`、属性访问、下标、关键字参数、未登记的名字、布尔与字符串常量全部被拒绝（Task 1）。
3. **数据族窗口**：衍生品字段在 `FAMILY_START` 之前是缺失，混合数据族的条目取最严的窗口并逐族检查登记（Task 2）。
4. **库文件写入**：追加后原有字节不变；并发两次批准不丢条目；格式异常的库文件拒绝写入（Task 3）。
5. **状态机**：已批准、已拒绝、已撤回的提案不能再批准；确认串不符、没有 key、未知编号各有稳定的状态码（Task 3）。

---

### Task 1: 表达式核心与 v1 算子集

**Files:** Create `src/sigforge/layer2_factor/expression.py`、`src/sigforge/layer2_factor/expression_sets/__init__.py`、`src/sigforge/layer2_factor/expression_sets/v1.py`；Test `tests/test_factor_expression.py`

**Produces:**

```python
class ExpressionError(ValueError): code: str   # SYNTAX / NOT_ALLOWED / UNKNOWN_NAME / BAD_ARGUMENT / TOO_LONG / TOO_COMPLEX / NO_FIELD / UNKNOWN_SET
MAX_CHARS, MAX_NODES, MAX_DEPTH, MAX_WINDOW = 200, 30, 6, 365
@dataclass(frozen=True) class Field: family: str; description: str
@dataclass(frozen=True) class Function: kind: str; impl: Callable; description: str   # kind: elementwise / lag / window / cross_section
@dataclass(frozen=True) class OperatorSet: version: str; fields: Mapping[str, Field]; functions: Mapping[str, Function]; module: str
@dataclass(frozen=True) class ParsedExpression: canonical; set_version; sha256; fields; families; lookback_days; nodes
def load_operator_set(version: str) -> OperatorSet
def parse(expression: str, *, set_version: str = "v1") -> ParsedExpression
def evaluate(parsed, data: Mapping[str, np.ndarray], *, universe: np.ndarray | None = None) -> np.ndarray
def derive_family(families: Sequence[str]) -> str     # derivative_metrics > funding > price
```

矩阵形状是"日 × 合约"，行 D 的结果只用到 D 及更早的行；因子在时点 t 的值是行 t−1。`lookback_days`：字段 1；`delay(x, n)` / `delta(x, n)` 为 x 的回看 + n；窗口算子为 x 的回看 + n − 1。

- [x] 测试：白名单与各错误码；规范形式（`close/delay( close,28 )-1` 与 `(close / delay(close, 28)) - 1` 同一哈希，换算子集版本哈希不同）；回看天数（11 个现有因子的表达式分别为 2、8、29、29、90、29、7、8、7、7、7）；数据族推导；求值：延迟、窗口缺一天为缺失、`min_obs` 放宽、除零与非正对数为缺失、常数窗口标准差精确为 0、`cs_rank` 并列取平均且只在 `universe` 内计算；随机表达式的截断不变性。
- [x] 实现并通过。

### Task 2: 面板、因子库与发现单元

**Files:** Create `src/sigforge/layer2_factor/expression_panels.py`；Modify `layer7_evolution/research/weekly_discovery.py`、`layer7_evolution/research/discovered_unit.py`、`scripts/research/build_research_panels.py`、`scripts/research/weekly_discovery.py`；Test `tests/test_expression_panels.py`、`tests/test_weekly_discovery.py`（追加）、`tests/test_discovered_unit.py`（追加）

- `expression_sets/v1.py` 增加 `load_fields(research_dir, symbols, days) -> dict[str, np.ndarray]`（读 `perp_daily.db` 与 `derivatives.db`，只读）。
- `expression_panels.py`：`load_inputs(data_dir, members, *, set_version, end)`、`mask_windows(inputs, family_start)`、`factor_panel(parsed, inputs, timestamps) -> {ts: {symbol: value}}`、`reproduce`（复现测试用）。
- 库条目新增可选字段 `expression` / `expression_set` / `expression_sha256` / `families` / `lookback_days` / `proposal`；库顶层新增可选的 `retired: [{id, at, by, reason}]`。`load_factor_library` 对表达式条目核对：因子编号 `^x_[a-z0-9_]+$` 且不与面板因子重名、`family` / `families` / `expression_sha256` / `lookback_days` 与解析结果一致、`panel == "1w"`、同一因子编号的条目表达式相同。`due_entries` 跳过停筛条目。
- 面板构建：对表达式条目计算因子值（周度与日度），按条目数据族的 `window_start` 截取后与现有因子一起写入。
- 发现单元：规格带上表达式三个字段；锁的文件清单加上 `expression.py`、`expression_panels.py` 与所用的算子集模块。
- 每周发现脚本：对条目 `families` 里的每一个数据族检查窗口登记。

- [x] 测试：合成数据上表达式面板与手算一致、成员与窗口遮蔽正确；`load_factor_library` 接受合法的表达式条目并逐项拒绝不一致的；没有表达式条目时 `batch_spec` 与原来相同；停筛条目不在 `due_entries` 里；表达式条目的预注册规格与锁包含表达式文件。
- [x] 复现测试（`requires_local_data`）：11 条表达式与 `factor_panel_u100_1w.db` 逐点一致。
- [x] 回归核对：在数据副本上用新代码重建面板，与当前面板内容逐行相同。

### Task 3: 提案、校验与接口

**Files:** Create `src/sigforge/application/factor_proposals.py`、`scripts/research/factor_proposal.py`、`src/sigforge/api/bridge_factor_proposals.py`；Modify `api/frontend_bridge.py`（挂载）、`application/factor_catalog.py`、`application/research_workflow.py`；Test `tests/test_factor_proposals.py`、`tests/test_bridge_factor_proposals.py`；Regenerate golden、OpenAPI、生成类型

- 提案文件 `<data>/research/discovery/factor_proposals.json`；状态 `PROPOSED` / `APPROVED` / `DECLINED` / `WITHDRAWN`；编号 `FP-<YYYYMMDD>-<nn>`。
- 校验报告：`static`（规范形式、哈希、字段、数据族、回看）、`coverage`（可评分的周数、每周合约数中位数、是否不足 30 周）、`degenerate`、`similarity`（与库内每个条目的秩相关，按绝对值排序；`REJECT_ABOVE = 0.98`、`WARN_ABOVE = 0.7`）、`truncation`、`problems`（阻止提交的原因）、`warnings`。
- 路由：`GET /api/research/factor-proposals`、`POST /api/research/factor-proposals`（`dry_run`）、`POST …/{proposal_id}/approve`、`/decline`、`/withdraw`、`POST /api/research/factors/{entry_id}/retire`。
- 读模型：表达式条目的 `definition` 取自表达式；条目带 `retired`；研究主线的 `queue.pending_proposals`，`not_implemented` 去掉 `factor_proposal`。

- [x] 测试：Review Focus 的 4、5；校验各分支；批准后库文件原有字节不变且新条目通过 `load_factor_library`；停筛写入顶层 `retired`。
- [x] 实现并通过；golden 只多这 6 条路由。

### Task 4: 前端

**Files:** Modify `frontend/src/components/FactorDiscoveryView.tsx`、`FactorLibraryView.tsx`、`ResearchOverviewView.tsx`、`utils/researchObjects.ts`、`hooks/useResearchObjects.ts`、i18n `discovery` / `factors` / `flow`；Create `frontend/src/utils/factorProposals.ts`（+ 测试）

按方案第 7 节：提案表单与校验报告、提案列表与批准 / 拒绝 / 撤回、批准确认框里的代价、因子库页的表达式定义与停筛、研究主线的待处理计数。

- [x] 实现；`npm run check`、`npm test` 通过。

### Task 5: 端到端与登记

- [x] 临时数据目录上走完：提案 → 批准 → 面板构建 → 每周发现 → 台账 → 诊断 → 因子库页。
- [x] 命名规范登记、变更台账 CHG-2026-11-069、方案回写；全量测试、治理检查、浏览器核对。
