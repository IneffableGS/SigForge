# P0-C Implementation Plan — Universe → Ranking → Candidate Selection

> **Status:** DRAFT — 等待确认后实施（本文件不授权代码修改）
> **Date:** 2026-08-11
> **Base:** [P0 roadmap](../plans/2026-08-11-production-alpha-p0-roadmap.md) P0-C + [Takeover](../audits/2026-08-11-production-alpha-architecture-takeover.md) §8 P0-C
> **HEAD:** `9a78ef7`（H07 OOS campaign 已提交；H07 validation 时间门控，不阻塞 P0-C）

---

## 1. Objective & E2E

**Objective**：把“全市场 Universe → 质量/流动性过滤 → factor panel → cross-sectional ranking → regime/quality 过滤 → candidate selection”做成可复现、可审计、可被 P0-E/P0-D 消费的 `CandidateOpportunity[]`，产出 `candidate_rank / selection_reason / universe_provenance / freshness`。

```text
Binance Futures Universe（v1 = 研究 spot universe，venue 参数化）
  → Universe Filter v2（volume / listing_days / excludes；funding/OI/spread/vol 见 P1）
  → Factor Panel（现有 phase13 panel：ret_4h/ret_24h/vol_24h × 19 symbols）
  → Cross-Sectional Ranking（复用 rank_panel：z-score 加权 composite）
  → Quality / Liquidity Filter（factor 覆盖 / 流动性下限 / regime seam）
  → Candidate Selection → CandidateOpportunity[]（rank / reason / provenance / freshness）
```

## 2. 代码复用盘点（已存在，不重复实现）

| 能力 | 模块 | 复用方式 |
| --- | --- | --- |
| Universe 拉取/过滤/缓存 | `layer0_universe/service.py`（refresh / load_filtered_symbols / stats） | 复用；只补 `min_listing_days` |
| Universe 过滤原语 | `layer0_universe/filters.py` `apply_universe_filters` | 复用；增加 `listing_dates` 参数（向后兼容） |
| 市场缓存 / watchlist | `application/symbols/registry.py` + `universe_helpers.py` | 复用 |
| Factor panel 存取 | `layer2_factor/store.py` `FactorPanelStore`（load_latest_panel / load_panel / load_forward_returns） | 复用（离线研究路径） |
| Factor 计算（在线） | `layer2_factor/engine.py` `FactorEngine.compute` | 复用（可选 fresh 路径） |
| Cross-sectional ranking | `layer2_factor/rank.py` `rank_panel` → `FactorRankResult/FactorRow` | 复用（composite z-score） |
| Profiles | `layer2_factor/profiles.py`（universe_momentum 等） | 复用（weights / top_k） |
| Universe 契约 | `data/universe/binance_spot_v1.json`（fingerprint/symbols） | 复用为 provenance 来源 |
| 成交量缓存 | `data/universe/ticker_cache.json` | 复用为 liquidity 来源 |

## 3. 缺口分析

| ID | 缺口 | 现状 | P0-C v1 处理 |
| --- | --- | --- | --- |
| G1 | 无 CandidateOpportunity / 候选选择模块 | 全仓无 opportunity/candidate_rank 类型 | 新增 `layer2_factor/opportunity.py`（纯函数 + pydantic 契约） |
| G2 | `min_listing_days` 未实现 | `apply_universe_filters` 忽略该字段；refresh 未提取 onboardDate | 增加 `listing_dates` 参数 + refresh 提取 `info.onboardDate`（缺失日期 → 保留并记录，不误杀） |
| G3 | 无 universe provenance 结构 | 缓存有 cached_at/symbols，无 fingerprint 关联 | 新增 `UniverseProvenance`（version/fingerprint/exchange/market_type/quote/cached_at/symbols_scanned/filters_applied/fresh） |
| G4 | 无 quality filter（数据覆盖） | 无 | `apply_quality_filter`：按 profile expected factors 计算覆盖；低于 floor → excluded_coverage |
| G5 | regime 过滤无 PIT 标签 | 无 label store；ADR-0302 未收敛 | **接口 seam**：`regime_label_provider: Callable[[str], str\|None] \| None` + `regime`；v1 传 None → 不过滤（记录为 P1，不伪造 regime） |
| G6 | 无稳定输出供 P0-E/P0-D | ScanResult 无 provenance/rank 语义 | `CandidateSelection` pydantic 契约（见 §5） |

## 4. Capability Contract（v1）

### 模块

- 新增 `src/sigforge/layer2_factor/opportunity.py`（纯函数 + 契约）
- 修改 `src/sigforge/layer0_universe/filters.py`（`listing_dates` 参数）
- 修改 `src/sigforge/layer0_universe/service.py`（refresh 提取/持久化 listing_dates）
- 新增 CLI `sig-forge candidate`（`src/sigforge/cli/candidate.py`；只读研究路径）

### 数据契约（pydantic）

```python
class UniverseProvenance(BaseModel):
    universe_version: str
    fingerprint: str
    exchange: str
    market_type: str          # "spot" | "swap"
    quote: str
    cached_at: str | None
    symbols_scanned: int
    filters_applied: list[str]
    fresh: bool               # cached_at 与 refresh_hours 判定

class CandidateOpportunity(BaseModel):
    symbol: str
    candidate_rank: int
    composite_score: float | None
    factors: dict[str, float]
    factor_coverage: float    # 已覆盖 / expected factors
    volume_24h_usdt: float | None
    selection_reason: str     # 受控 code + 说明，见下

class CandidateSelection(BaseModel):
    profile: str
    ts: str                   # panel 最新 ts
    timeframe: str
    universe_provenance: UniverseProvenance
    candidates: list[CandidateOpportunity]
    rejected: list[dict]      # symbol + reason（审计）
    message: str
```

### 纯函数

```python
select_candidates(
    panel: dict[str, dict[str, float]],
    ranked: FactorRankResult,
    *,
    universe_provenance: UniverseProvenance,
    expected_factor_ids: list[str],
    top_k: int,
    min_factor_coverage: float = 0.5,
    liquidity_volumes: dict[str, float] | None = None,
    min_volume_usdt: float | None = None,
    regime_label_provider: Callable[[str], str | None] | None = None,
    regime: str | None = None,
) -> CandidateSelection
```

### Selection reason codes（受控词汇，v1）

- `rank_top_k`：进入 top-k。
- `excluded_rank`：排名不足。
- `excluded_coverage`：factor 覆盖 < floor。
- `excluded_liquidity`：24h 成交量 < min_volume（有 volumes 时）。
- `excluded_regime`：regime label 与目标 regime 不匹配（仅 provider 存在时）。

### Freshness

- `fresh = (now - cached_at) <= refresh_hours`（缓存缺失 → False + detail）；CLI 报告 freshness，v1 不硬拦（首笔 live Gate 时才硬性要求，见 roadmap）。

## 5. Venue 边界（Frozen Zone 零接触）

- **研究 universe（v1）**：`binance` spot，contract `binance_spot_v1`（fingerprint 973815b94920），panel `factor_panel_phase13.db`（exchange=binance）。selector 对 venue 参数化（provenance.exchange/market_type 来自输入），本身不绑定 spot。
- **Production futures universe（两阶段）**：`binance_futures` panel + contract 存在后，用同一 selector 以 futures provenance 运行并复验；**不在 v1 建 futures 数据**。
- **Frozen Zone**：不触碰 `layer5_execution/`、`binance_env.py`、`secrets/`、`live_preflight.py`、`config/small_live`、`config/soak_demo`、凭据。
- 不改默认 config；CLI 研究路径只读（缓存 + panel + contract），可选 `--refresh-universe`（现有 UniverseService.refresh）。

## 6. 与 P0-E / P0-D 的稳定接口

- P0-E 消费：`CandidateOpportunity.symbol / candidate_rank / selection_reason` + `UniverseProvenance`（version/fingerprint/fresh）→ 映射进 TradeIntent `strategy_source.candidate_rank / selection_reason / data_provenance.universe`。
- P0-D 消费：`composite_score / factors / candidate_rank` 进入 fusion 决策上下文；`factors` 保持 `dict[str, float]` 稳定序列化。
- 契约稳定承诺：pydantic `model_dump(mode="json")` 为序列化标准；字段只增不改（向后兼容）。

## 7. TDD 测试矩阵（targeted）

| 文件 | 覆盖 |
| --- | --- |
| `tests/test_universe_filters_min_listing_days.py` | `min_listing_days`：日期不足 → 排除；缺失日期 → 保留；默认 None 行为不变 |
| `tests/test_opportunity_selection.py` | rank→top-k 顺序；excluded_rank/coverage/liquidity/regime 各 reason code；确定性排序（composite desc, symbol asc）；provenance 字段；freshness 判定 |
| `tests/test_opportunity_e2e.py` | tmp 环境：universe contract + markets/ticker cache + panel → `sig-forge candidate`（或 selector 装配）→ CandidateSelection；BTC/USDT 在候选且 rank/reason/provenance 完整；无网络依赖 |
| 回归 | `test_universe_service.py`（filters/service 改动）、`test_cli_scan.py` 等受影响项 |

## 8. Implementation Steps（Major Module 粒度，非碎片 patch）

1. **Step A — Universe Filter v2**：`apply_universe_filters(..., listing_dates=None)` + `UniverseService.refresh/load_filtered_symbols` 提取/持久化 listing_dates（cache 加字段，向后兼容）。TDD：min_listing_days 测试。
2. **Step B — Candidate 契约与选择器**：`opportunity.py`（UniverseProvenance / CandidateOpportunity / CandidateSelection + `select_candidates` + quality/liquidity/regime seam + freshness）。TDD：selection 测试矩阵。
3. **Step C — CLI + E2E 装配**：`candidate.py`（离线研究路径 + `--refresh-universe` 可选）；TDD：e2e 测试。
4. **Step D — 收口**：P0-C targeted regression → `git diff --check` → Frozen Zone diff=0 → scope/diff audit → 独立 commit `feat(alpha): universe-to-candidate selection`。

## 9. 明确不实现（边界）

- 不实现 P0-D/E/F/G/H 的业务逻辑；只提供 §6 稳定接口。
- 不实现 regime PIT 标签（P1，需 ADR-0302 收敛 + label store）；v1 仅 seam。
- 不建 futures panel / 不启动新数据采集；不触发 H07 validation/IC/Claim。
- 不改 Frozen Zone / 凭据 / small_live / soak_demo / live_preflight。
- 不做全量 pytest + coverage。

## 10. Gate / Commit / 回滚

- **Gate**：`candidate_rank` 必填、universe 扫描新鲜度可判定（首笔 live 时硬性）；CandidateSelection 可复现（同输入同输出）。
- **Commit**：`feat(alpha): universe-to-candidate selection`（独立 Major Module commit）。
- **回滚**：`git revert` 粒度到 commit；新模块默认不接入 analyze/trade（不影响既有路径）。
