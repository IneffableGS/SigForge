# Phase 5 — Research Trust Plane 设计 Spec

| 字段 | 值 |
|---|---|
| **日期** | 2026-07-27 |
| **Phase** | 5 — Research Trust Plane |
| **P0 Issue** | P0-5 Backtest Reliability |
| **解锁条件** | 本 Phase COMPLETE 解锁 Phase 6 小资金验证 |
| **实现深度** | 深优先（walk-forward 全做 + Live 对比 + 研究门禁） |

---

## 目标

研究结论必须诚实、可声明、可与 Live 对比；P0-5 关闭；解锁 Phase 6。

---

## 硬约束

- 所有新行为 flag-gated OFF，默认零回归
- Safety 仍是唯一 HALT 权威；研究门禁只拦 alpha_gate，不影响 CLOSE
- 纯数值层用 stdlib，当前环境可验证；pydantic 路径 ast.parse 结构校验
- git commit 命令交用户执行

---

## 子系统 A — 回测可信度标签

### 新建 contracts/backtest_disclosure.py

```python
@dataclass
class BacktestDisclosure:
    assumptions: list[str]       # 必填
    live_gap: str                # 必填
    slippage_model: str          # "zero"|"fixed_bps:<n>"|"pct:<n>"
    funding_included: bool       # 必填
    partial_fill_model: str      # "full"|"none"|"pct:<n>"
    data_period: str             # "2024-01-01/2026-01-01"
    walk_forward_passed: bool | None = None
    live_comparison_available: bool = False

    def trust_label(self) -> str:
        filled = all([self.assumptions, self.live_gap,
                      self.slippage_model, self.data_period,
                      self.partial_fill_model])
        if filled and self.walk_forward_passed:
            return "TRUSTED"
        if filled:
            return "INDICATIVE"
        return "UNVERIFIED"
```

### 修改 application/backtest_service.py
BacktestResult 加 `disclosure: BacktestDisclosure | None = None`；CLI 打印 trust_label()。

### 修改 application/backtest_spine.py
BacktestSpineResult 加 `disclosure: BacktestDisclosure | None = None`。

### 扩资门槛
UNVERIFIED 的回测禁止作为加仓唯一证据；Checklist 要求至少 INDICATIVE。

---

## 子系统 B — Walk-forward + Live 对比（两层）

### 新建 application/walk_forward.py（纯数值，stdlib）

```python
@dataclass
class WalkForwardWindow:
    window_id: int
    train_bars: int; test_bars: int
    test_signals: int
    test_win_rate: float; test_avg_return_pct: float

@dataclass
class WalkForwardReport:
    symbol: str
    windows: list[WalkForwardWindow]
    mean_win_rate: float; std_win_rate: float; mean_avg_return: float
    passed: bool
    disclosure: BacktestDisclosure | None = None

class WalkForwardService:
    def run(self, bars, *, symbol, train_size, test_size, step,
            min_win_rate=0.5, max_std=0.2, disclosure=None) -> WalkForwardReport
```

滚动：固定 train_size bars（MA20+RSI，不重新拟合），test_size bars 测试，步进 step。
通过条件：mean_win_rate > min_win_rate 且 std_win_rate < max_std。

### 新建 application/walk_forward_spine.py（脊柱层，flag-gated）

```python
class WalkForwardSpineRunner:
    """walk_forward_spine_v0=ON 才激活；每窗口跑 BacktestSpineRunner。"""
    def run(self, bars, *, strategy, pipeline, ..., disclosure=None) -> WalkForwardReport
```

默认 OFF，WalkForwardReport 结构与纯数值层共享。

### Live 对比（两层）
- 硬门槛：BacktestDisclosure.live_gap 强制填写，trust_label() 体现
- 可选增强（live_comparison_v0，默认 OFF）：LiveComparisonService 读 AuditLogger 日志，
  输出 LiveComparisonReport，disclosure.live_comparison_available=True

### CLI
cli/forecast.py 加 admin walk-forward 子命令（--symbol/--train/--test/--step/--json）

---

## 子系统 C — 研究证据锁

### 修改 contracts/research.py
ResearchEvidence 加三字段（Field(default=...) 向后兼容）：
```python
assumptions: list[str] = Field(default_factory=list)
live_gap: str = Field(default="")
data_period: str = Field(default="")
```

### 修改 workflow/nodes/alpha_gate.py
加前置检查（research_trust_v0，默认 OFF）：
- ctx.research_evidence 为 None -> 放行（非研究路径不断路）
- assumptions 空列表 -> 拒绝
- live_gap 空字符串 -> 拒绝
- data_period 空字符串 -> 拒绝
- 三项填写 -> 放行
- 拒绝时写 audit，返回 ["[RESEARCH_TRUST] <field> missing"]
- CLOSE 豁免（alpha_gate 不影响 CLOSE 意图）

---

## 设置项

### 新增 ResearchTrustSettings（挂到 SigForgeSettings）
```python
class ResearchTrustSettings(BaseModel):
    research_trust_v0: bool = False
    walk_forward_spine_v0: bool = False
    live_comparison_v0: bool = False
    walk_forward_min_win_rate: float = 0.50
    walk_forward_max_std: float = 0.20
```

---

## 文件写入面（完整，互斥）

| 任务 | 新建 | 修改 |
|---|---|---|
| 5-1 合同层 | contracts/backtest_disclosure.py | contracts/research.py、core/config/settings.py |
| 5-2 Walk-forward 纯数值 | application/walk_forward.py、tests/test_walk_forward.py | — |
| 5-3 Walk-forward 脊柱层 | application/walk_forward_spine.py、tests/test_walk_forward_spine.py | — |
| 5-4 Live 对比 | application/live_comparison.py、tests/test_live_comparison.py | contracts/backtest_disclosure.py |
| 5-5 回测标签接入 | tests/test_backtest_disclosure.py | application/backtest_service.py、application/backtest_spine.py |
| 5-6 研究门禁 | tests/test_research_trust_gate.py | workflow/nodes/alpha_gate.py |
| 5-7 CLI 扩展 | — | cli/forecast.py |
| 5-8 文档收尾 | docs/hardening/Phase5_Research_Trust_Report.md、docs/hardening/Research_Trust_Runbook.md | P0_Issue_Tracker.md、Change_Log.md、Production_Hardening_Roadmap_v2.md |

依赖顺序：5-1 -> 5-2 -> 5-3 / 5-4；5-1 -> 5-5；5-1 -> 5-6；全部 -> 5-7 -> 5-8

---

## 验收标准

| 标准 | 实现 | 门槛 |
|---|---|---|
| 可信回测入口存在 | WalkForwardService + CLI walk-forward | 可跑通，输出 passed/TRUSTED/INDICATIVE |
| 强制披露假设与 Live 差距 | BacktestDisclosure.live_gap + trust_label() | UNVERIFIED 时 CLI 警告 |
| 扩资 Checklist 引用门槛 | Research_Trust_Runbook.md | 至少 INDICATIVE 才可加仓 |
| 禁止未披露回测作为唯一证据 | research_trust_v0=ON 时 alpha_gate 拦截 | 门禁可开关，audit 记录原因 |

---

## 决策记录

| 决策 | 选择 |
|---|---|
| Walk-forward 深度 | 深优先（全做，用户选 2） |
| Walk-forward 层次 | C（纯数值 + 脊柱 flag-gated，用户选 C） |
| Live 对比 | C（强制假设声明 + 可选数值对比，用户选 C） |
| 研究门禁位置 | C（合同层字段 + alpha_gate 门禁，用户选 C） |