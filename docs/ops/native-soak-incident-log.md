# Native Soak — Incident Log

**Soak:** 2026-07-22 23:29:14 → 2026-08-05 23:29:14  
**规则：** Soak 期间所有异常必须登记；关闭前写清根因与动作。  
**禁止：** 为消除 Incident 而绕过 Recovery / RiskGuard / PositionSync。

---

## 模板

```text
### INC-YYYYMMDD-NN
- Time:
- Severity: SEV1 (交易/安全) | SEV2 (可运行但降级) | SEV3 (观察)
- Symptom:
- Impact: Recovery / Trade / Fill / live_alpha / Emergency
- Evidence: report path / order id / logs
- Action: (ops only; no architecture change unless Critical Fix)
- Resolution: OPEN | MITIGATED | CLOSED
- Follow-up:
```

---

## Log





### INC-20260723-04

- **Time:** 2026-07-23T16:16:17
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance {"code":-1021,"msg":"Timestamp for this request is outside of the recvWindow."}
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_testnet\ops\recovery-report-20260723T081616Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260723-03

- **Time:** 2026-07-23T13:45:44
- **Severity:** SEV3（运维噪声）
- **Symptom:** Capital limit warning: exposure=613.4196
- **Impact:** Capital Limit（仅 Auto Ops 告警）
- **Evidence:** max=200.0（yaml `capital_thin_limits`）
- **Root cause:** Ops health probe 误将 **LIVE-only** thin limit 当作 Soak/testnet 硬门槛；RiskGuard 在 testnet **不**强制该限制。敞口来自 Day0 Mini Soak 加仓，属测试阶段预期。
- **Action:** 仅调整 ops 告警规则（INFO，不 WARNING / 不建 Incident）；**不修改 RiskGuard**；不减仓。
- **Resolution:** CLOSED（false alarm）
- **Follow-up:** 见 Day1 Operational Review；后续日报不应再因该阈值 WARNING

### INC-20260723-02

- **Time:** 2026-07-23T13:27:03
- **Severity:** SEV3（运维噪声）
- **Symptom:** Capital limit warning: exposure=613.4196
- **Impact:** Capital Limit（仅 Auto Ops 告警）
- **Evidence:** max=200.0
- **Root cause:** 同 INC-20260723-03（ops 误报）
- **Action:** 同 INC-20260723-03
- **Resolution:** CLOSED（false alarm）
- **Follow-up:** —

### INC-20260723-01

- **Time:** 2026-07-23T11:14:44
- **Severity:** SEV3（运维噪声）
- **Symptom:** Capital limit warning: exposure=613.4196
- **Impact:** Capital Limit（仅 Auto Ops 告警）
- **Evidence:** max=200.0
- **Root cause:** 同 INC-20260723-03（ops 误报）
- **Action:** 同 INC-20260723-03
- **Resolution:** CLOSED（false alarm）
- **Follow-up:** —

### INC-20260722-01

- **Time:** 2026-07-22 ~08:18Z（Soak 前 / Day0 准备）
- **Severity:** SEV2
- **Symptom:** `native-recovery` BLOCKED；BTC/USDT `oms=0` vs `venue_size=0.01`
- **Impact:** Recovery
- **Evidence:** `data/soak_testnet/ops/recovery-report-20260722T081818Z.json`
- **Root cause:** `fetch_position_size` 在 symbol 未匹配 `BTC/USDT:USDT` 时回退到 **wallet BTC balance**（非 futures position）
- **Action:** Exchange Position Source Hardening（futures-only；禁止 wallet fallback）；API 失败 fail-closed
- **Resolution:** CLOSED
- **Follow-up:** 无；属 Critical Fix，已在 Soak 前完成

### INC-20260722-02

- **Time:** 2026-07-22 ~09:02Z
- **Severity:** SEV2
- **Symptom:** Hardening 后 ETH/USDT mismatch：`oms=0` vs futures `1.027`
- **Impact:** Recovery
- **Evidence:** `recovery-report-20260722T090208Z.json`；venue `positionAmt=1.027` isolated long
- **Action:** 人工 `reduceOnly` market SELL 1.027（order `14167670754`）；未改 OMS
- **Resolution:** CLOSED（随后 recovery PASS：`20260722T090310Z`）
- **Follow-up:** 无

### INC-20260722-03

- **Time:** 2026-07-22（Day0 trade 路径）
- **Severity:** SEV3
- **Symptom:** `python scripts/native_soak_trade.py` 未 `bootstrap_env()` 时 live-preflight 报 LLM key 未设置；`.env` 中 `LLM_API_KEY` 实际已填
- **Impact:** Trade 启动
- **Evidence:** live-preflight `llm_api_key` FAIL；`.env` 有 `LLM_API_KEY`
- **Action:** 运维加载 `.env` / `bootstrap_env()` 后再交易；不改交易逻辑
- **Resolution:** MITIGATED（运维纪律）
- **Follow-up:** Day14 前保持运维注意；非架构缺陷

### INC-20260722-04

- **Time:** 2026-07-22（analyze 期间）
- **Severity:** SEV3
- **Symptom:** `config/soak_testnet/agents/*.json` 缺失 → JSON council seat 告警
- **Impact:** 决策告警；未阻断下单
- **Evidence:** FileNotFoundError `trend_follower` / `funding_carry` / `onchain_flow`
- **Action:** 观察；不在 Freeze 内补架构
- **Resolution:** OPEN（观察）
- **Follow-up:** Day14 Review 决定是否仅用文档/配置对齐（非新服务）

### INC-20260722-05

- **Time:** 2026-07-22（analyze 期间）
- **Severity:** SEV3
- **Symptom:** 偶发 L1 timeout 22s（ohlcv / funding / open_interest）
- **Impact:** Runtime Health 告警；分析仍可完成
- **Evidence:** `fallback miss ... timeout after 22s`
- **Action:** 观察代理与网络；不改门禁
- **Resolution:** OPEN（观察）
- **Follow-up:** 若持续导致无法交易 → 升 SEV2 并记日检

---

<!-- 新 Incident 追加在上方模板之后、本行之前 -->
