# Live Entry Procedure Audit & Runbook

- 日期：2026-08-25（Asia/Shanghai）
- 基线：`origin/master` @ `71eff76`（== local HEAD，已发布）
- 性质：只读审计 + LIVE RUNBOOK。不修改代码/config，不真实下单，不绕过 Gate。

## 0. 结论

```text
PILOT_HUMAN_LEGAL          = YES（已 Mainnet 验证）
ALPHA_DRIVEN_BLOCKED_AT    = candidate_mainline_blocks_execution（authorization != READY）
ALPHA_BLOCK_ROOT_CAUSE     = CERTIFIED_CANDIDATE = NONE（外部研究条件，非工程）
FUTURE_ALPHA_PATH          = candidate -> StrategyEngine -> TradeIntent(market) -> HITL -> OMS -> Binance
NEW_CORRECTNESS_BLOCKER    = NONE
```

## 1. 真实交易启动路径（REAL_TRADING_ELIGIBLE → flat）

```text
REAL_TRADING_ELIGIBLE（small_live_readiness.py，33 字段全 True，当前 NONE/False）
  -> live_preflight（18 安全 flag + risk limits + capital band + credentials + data isolation）
  -> config/profile（profile_role=trading, backend=native, auto_confirm_modes=[], force_open=False）
  -> CLI/API entrypoint（serve-trading / trade / pilot）
  -> candidate/strategy gate（Pilot: HUMAN intent；Alpha: candidate_mainline_blocks_execution）
  -> HITL（ApprovalManager，单胜者防重放）
  -> OMS -> Binance -> protection（STOP+TP reduceOnly）-> exit（reduce-only）-> reconciliation -> flat
```

## 2. Pilot/HUMAN 当前可否合法启动

**可以。** Pilot 是 `IntentSource.HUMAN` 的受控执行测试路径，与 Alpha/certification 隔离：

```text
sig-forge pilot readiness --phase mainnet200 --runtime-truth <file>   # 13/13 offline gate
sig-forge pilot request --phase mainnet200 --consent-real --notional 5.6
  -> approval_id
sig-forge pilot confirm --approval-id <id> --consent-real              # HITL -> OMS -> Binance
sig-forge pilot exit --phase mainnet200 --consent-real                 # reduce-only exit
sig-forge pilot status --phase mainnet200                             # state
```

前置：`config/pilot`（或 `--config-dir`）、`pilot_data`（`--data-dir`）、
`BINANCE_MAINNET_API_KEY`/`BINANCE_MAINNET_API_SECRET`（或 legacy `BINANCE_API_KEY`）。
该路径已由 2026-08-24 Mainnet round-trip 真实验证；`is_strategy_alpha=False`，不进 Alpha 归因。

## 3. Alpha-driven 为何/在哪被阻塞

阻塞点：`application/candidate_lifecycle.py::candidate_mainline_blocks_execution`
（`authorization_verdict != "READY"` 即阻断，任何 mode 无豁免）。

根因链：
```text
CERTIFIED_CANDIDATE = NONE（R3/R4 无假设通过 22bps+50+正净边缘）
  -> evidence_provider(symbol) 返回 None（P0-B fail-closed）
  -> FirstOrderCandidate.certified = False
  -> candidate_authorization_checks.measured_edge_valid = False
  -> authorization verdict != READY
  -> candidate_mainline_blocks_execution = True（BLOCKED）
```

这是**正确的外部研究条件阻塞**，非工程 blocker。

## 4. 未来 CERTIFIED_CANDIDATE 的精确 Alpha 启动路径

```text
certified candidate（未来 R 研究产出，满足 22bps CI low + >=50 OOS + 正净边缘 + venue cost）
  -> P0-B evidence_provider（symbol->hypothesis binding + validate_alpha_evidence）-> AlphaEvidence
  -> candidate_from_opportunity_and_evidence -> FirstOrderCandidate(certified=True)
  -> candidate_authorization_checks -> READY
  -> StrategyIntentResolver -> StrategyEngine.decide -> StrategyDecision(OPEN)
  -> strategy_decision_to_intent -> TradeIntent(entry.type=market, price=None)
  -> HITL（ApprovalManager）-> OMS.execute_intent（market @ confirm_price）-> Binance
  -> protection -> exit -> reconciliation -> outcome -> attribution
```

## 5. 真实交易命令 / 环境变量 / profile

### 5.1 serve-trading（执行 runtime，无自动交易）
```text
sig-forge serve-trading --env mainnet --confirm-live \
  --config-dir config/small_live --data-dir data/small_live
```
环境：`BINANCE_MAINNET_API_KEY` / `BINANCE_MAINNET_API_SECRET`。
启动顺序：env 解析（fail-closed）-> live_preflight -> single-instance lock ->
build_app(mode=live) -> startup recovery（truth/reconciliation）-> uvicorn。
启动后只暴露 `POST /trade` / CLI 显式入口，无自动 TradeIntent / 无策略循环。

### 5.2 单发 CLI trade
```text
sig-forge trade SOL/USDT --live --confirm \
  --config-dir config/small_live --data-dir data/small_live
```
live 模式强制 MAINNET Truth/Reconciliation + Risk refresh（`ensure_live_startup_truth_and_risk`）。

### 5.3 profile 前置条件（config/small_live）
- profile_role=trading、backend=native、auto_confirm_modes=[]、force_open=false。
- 18 个 safety flag 全 true（live_preflight REQUIRED_SAFETY_FLAGS）。
- 单 symbol SOL/USDT、capital band 100–200 USDT、data_dir 隔离。

## 6. 每步 fail-closed 条件

| 步骤 | fail-closed 条件 |
| --- | --- |
| env 解析 | 无默认环境；demo/testnet 不读 mainnet key；testnet 退役 rc=3 |
| live_preflight | 任一 safety flag/risk limit/capital/credential/isolation 不满足即 SAFETY_BLOCK |
| single-instance | 已有实例持有锁则 SAFETY_BLOCK |
| startup recovery | phase=blocked 则 /trade 与 confirm 拒绝 |
| HITL | approval 过期/重复/已处理 -> None（单胜者防重放） |
| risk/safety | RiskGuard/SafetyGate 不过则 OrderResult(success=False) |
| submission | single-flight（submission_ledger.claim）重复即拒 |
| venue | client_order_id 幂等；fill 无法确认则 pending fill recovery，不当成功 |

## 7. kill switch / emergency flatten / flat verification

```text
# kill switch
sig-forge admin kill --config-dir config/small_live --data-dir data/small_live --reason <r>
sig-forge admin kill-status --config-dir config/small_live --data-dir data/small_live

# emergency flatten（reduce-only，close positions）
sig-forge admin flatten --config-dir config/small_live --data-dir data/small_live \
  --reason <r> --operator <op> [--symbols SOL/USDT] [--confirm]

# reconciliation / flat
sig-forge admin ledger-reconcile --config-dir config/small_live --data-dir data/small_live
sig-forge admin audit-reconcile --data-dir data/small_live
scripts/ops/daily_check.py  # flat_verified
```

kill switch 语义（`safety/kill.py`）：arm -> trigger -> halted；`apply_to_context` 使
opens_allowed=False；手动触发需 `--confirm`。flatten 走 `EmergencyFlatten`（reduce-only）。

## 8. 假性入口（文档说可以但代码不能）

- `serve-trading --env testnet` / `--mode testnet`：classic testnet 退役，fail-closed
  （rc=3）；必须 `--env demo` 做测试环境。
- `sig-forge serve`：API/observation runtime，无 trading loop、无自动下单、不跑
  startup recovery；不能误当作执行入口。
- `alpha_runtime_enabled`：shadow/audit_only，永不 live（不产生真实订单）。
- `--mode live`：legacy 别名，须与 `--env` 一致，不能单独开启 mainnet。

## 9. GitHub Actions CI triage（3.11 / 3.12）

实测（run 32792621096，HEAD f87a0e8）：

| job | 结论 | 分类 |
| --- | --- | --- |
| test (3.11) | success | —（不失败） |
| test (3.12) | success | —（不失败） |
| live-mvp-hard-gate | success | — |
| test-windows (3.11) | success | — |
| gitleaks | success | — |
| dependency-audit | **failure** | **dependency**（非 production correctness） |

dependency-audit 失败原因（pip-audit 输出）：
```text
Found 3 known vulnerabilities, ignored 1 in 1 package
chromadb 1.5.9  CVE-2026-45830
chromadb 1.5.9  CVE-2026-45833
chromadb 1.5.9  CVE-2026-45831
```
即 3 个新增 CVE 落在 `chromadb 1.5.9`（dev/memory 依赖，非交易执行路径），CI 仅豁免
`PYSEC-2026-311`，故失败。**分类 = dependency**；不是 test/正确性/infra/flaky 问题。
本轮只 triage，不修复（需升级 chromadb 或扩展 ignore 白名单，属后续治理）。

## 10. LIVE RUNBOOK（本次仅生成，不执行）

见 §2（Pilot/HUMAN）、§5（serve-trading/trade）、§7（kill/flatten/reconcile）。
核心约束：真实交易必须逐笔 HITL（`--consent-real` / `--confirm`），`auto_confirm_modes`
恒空，`force_open=false`；任何 Gate 未通过即 fail-closed，绝不绕过。

完成审计后停止，不执行任何交易，不创建 Wave/Sprint/backlog。
