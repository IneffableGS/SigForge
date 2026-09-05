# H-BBO-CD-BTCUSDT-H6 — Research Unit Initialization + Prereg Preparation + Track F Readiness Closure

* date_utc：2026-09-05（执行 2026-09-06 Asia/Shanghai）
* Human Gate：本轮 Scope 已批准（Unit init / Prereg prep / Track F closure）
* 终端状态：READY FOR HUMAN GATE（不自动进入 Discovery）

---

## 1. State Transitions

```text
Research Unit: APPROVED / NOT STARTED
            → INITIALIZED / NOT STARTED
Prereg:      NOT STARTED
            → PREPARED / NOT LOCKED
Track F:     CONDITIONAL
            → READY（3 个已知 gap 全部收口）
```

```text
CONTRACT = BINDING / APPROVED（unchanged）
CONTRACT SHA-256 = 8C219E035022F8CF02C86564E4C22810A95B503E5EAC900143D1FF7A512B00C8
LOCK = NONE · DATA = NONE · DISCOVERY = NONE · VALIDATION = NONE · SIGNAL = NONE
COLLECTOR = NOT STARTED（本轮只做配置解析验证）
```

---

## 2. Research Unit Initialization

```text
canonical unit id = H-BBO-CD-BTCUSDT-H6
（沿用 repository H-<FAMILY>-<...> 命名惯例；
 readiness 推荐经 Human Gate 批准后正式冻结）
state = INITIALIZED / NOT STARTED
```

Artifact：

```text
docs/research/2026-09-06-h-bbo-cd-btcusdt-h6-initialization.md
绑定 contract identity + sha256；scope = BTCUSDT · Binance Official
USD-M Futures bookTicker · per-symbol temporal · h6；
multiplicity Option A · budget H20/C9/P50/U3 · Mode B；
claim boundary = current-validation-only。
```

Existing Governance 无独立 Unit registry/lifecycle 代码 primitive →
沿用 Contract + 本 artifact 作为 canonical registration（未发明第二套
lifecycle）。

---

## 3. Prereg Preparation

Artifact：

```text
docs/research/2026-09-06-h-bbo-cd-btcusdt-h6-preregistration.md
STATUS = PREPARED / NOT LOCKED
```

```text
LOCK fields 与 Binding Contract §9 严格对齐（21 字段）；
feature/threshold/ranking/signal/primary/cost/execution =
[FROZEN_AT_LOCK] / [DISCOVERY_OUTPUT]（不产生真实 hypothesis）；
时序隔离写死：Discovery → multiplicity ledger → Hypothesis Formation →
LOCK（frozen primary）→ Validation（post-LOCK；LOCK 前不可见）；
C9-R 原样引用；synthetic ≠ market；LOCK 前 empirical calibration gate
保留；n semantics §11 原样；22bps gate unchanged。
```

---

## 4. Track F Readiness Closure（仅收口 3 个已知 gap）

### 4.1 BTCUSDT-only launcher / root

```text
config/research/bbo_cd_collector.json（operator config，single source）
scripts/start_bbo_cd_collector.ps1（研究专用 launcher；默认不启动；
仅显式 -Start 才启动）
root = D:/sigforge_research/h-bbo-cd-btcusdt-h6（与 19-symbol spike
root S:/sigforge/l1_spike 隔离）
```

验证：`powershell -File scripts/start_bbo_cd_collector.ps1`（无 -Start）
→ 输出 resolved config + `CONFIG OK (not started)`，exit 0；未启动
collector，未创建数据目录。

未触碰：`scripts/start_bookticker_collector.ps1`（19-symbol 生产/user
launcher）与既有 historical workflows。

### 4.2 Runtime disk watermark

```text
src/sigforge/layer1_data/sources/bookticker/disk_watermark.py
SAFE(<70%) / WARNING(≥70%) / THROTTLE(≥85%) / PAUSED(≥95%)
write_allowed: SAFE/WARNING → True；THROTTLE/PAUSED → False
fail-closed: assert_writable() 在 THROTTLE/PAUSED 抛
StorageWatermarkError；消息明示 NO AUTO-DELETE
collector 集成：可选 --capacity-gb（默认 None = legacy 行为不变）；
启动 gate + 每分钟 cadence 检查；THROTTLE/PAUSED 不写入、不重连重试
（StorageWatermarkError 直接 propagate）
无任何 delete/remove/purge 路径（模块级测试断言）
```

### 4.3 Explicit UTC drift check

```text
src/sigforge/layer1_data/sources/bookticker/utc_drift.py
clock_check record: clock_check / checked_at_utc / observed_drift_s /
threshold_s / status（PASS/FAIL）
source = binance_fapi_server_time（keyless fapi/v1/time；可注入 fetch）
collector 集成：可选 --utc-clock-check（默认 off）；启动时 FAIL 或
fetch 错误 → fail-closed RuntimeError，拒绝启动
纯 evaluate 全测试无网络；fetch 仅在实际授权启动时调用
```

### Track F 结果

```text
TRACK F READINESS = READY
  BTCUSDT launcher/root = PASS（isolated root；config resolve OK）
  runtime disk watermark = PASS（4 态 + fail-closed + 无删除）
  UTC drift check = PASS（explicit record + fail-closed）
```

---

## 5. Unchanged（本轮未触碰）

```text
C9-R（b=0.2 · M=floor(0.2T) · crit=2.553 · SEED/N_BOOT=N/A）
EMPIRICAL CALIBRATION GATE = REQUIRED BEFORE LOCK
22 BPS GATE = UNCHANGED（CI-low ≥ 22；acceptance gate）
n semantics = §11 原样
Multiplicity = Option A / PRIMARY_ONLY
Budget = H20/C9/P50/U3 · Retention = Mode B
GATE-DISCOVERY-RAW-DELETE = REQUIRED（independent Human Gate）
M2 / M2′ / P5 / Frozen Zone / Production / Live = unchanged
```

---

## 6. Tests

```text
new tests            = 24 passed
  tests/test_bookticker_disk_watermark.py
  tests/test_bookticker_utc_drift.py
  tests/test_bbo_cd_collector_config.py
affected + governance = 145 passed
  tests/test_bookticker_*.py + tests/governance +
  tests/test_alpha_authority_readiness.py
bookticker 全文件集   = PASS（14 个 test_bookticker_* 文件全部通过，
                        含 spike_pipeline）
full repo suite      = NOT COMPLETED IN SESSION（5115 collected；
                        全量/有界回归均超出本 session 时间预算——
                        limitation 如实记录；变更范围隔离于
                        bookticker collector 层，相关测试全绿）
no test was modified to force a pass
```

---

## 7. Git / Safety

```text
HEAD（pre-commit）= 5f0c43ecec75f6bf4d93eef08f2518b0dfb1cf9c
USER WIP = untouched
Frozen Zone = CLEAN（frozen_zone_integrity PASS）
Governance checks = 7 PASS + 1 PENDING（既有 governance_state）
COMMIT = single research/governance commit（commit 后记录 SHA）
PUSH = NO · PR = NO · MERGE = NO
```

> STOP — WAIT FOR HUMAN GATE（下一 Gate：DATA ACQUISITION /
> BTCUSDT collector start / Discovery START）。
