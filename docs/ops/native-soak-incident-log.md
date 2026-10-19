
# Native Soak — Incident Log

## 模板（Template）

```markdown
### INC-YYYYMMDD-NN

- **Time:** YYYY-MM-DDTHH:MM:SS
- **Severity:** Critical | High | Medium | Low | SEV3（观察）
- **Symptom:
- **Impact:** Recovery / Trade / Fill / live_alpha / Emergency
- **Evidence:** report path / order id / logs
- **Root cause:** 
- **Action:** (ops only; no architecture change unless Critical Fix)
- **Resolution:** OPEN | MITIGATED | CLOSED
- **Follow-up:**
```

---

## Log

























### INC-20261016-01

- **Time:** 2026-10-16T10:49:06
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20261016T024903Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261013-01

- **Time:** 2026-10-13T09:31:17
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20261013T013116Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261012-01

- **Time:** 2026-10-12T09:30:27
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20261012T013026Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261008-01

- **Time:** 2026-10-08T09:30:20
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20261008T013020Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261007-04

- **Time:** 2026-10-07T10:27:47
- **Severity:** Low
- **Symptom:** Notification failure
- **Impact:** Notification
- **Evidence:** {"ok": false, "channels": [{"channel": "feishu_app", "ok": false, "error": "<urlopen error timed out>"}]}
- **Root cause:** TBD
- **Action:** Check SOAK_FEISHU_WEBHOOK / SOAK_SMTP_*
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261007-03

- **Time:** 2026-10-07T10:27:43
- **Severity:** Low
- **Symptom:** Notification failure
- **Impact:** Notification
- **Evidence:** {"ok": false, "channels": [{"channel": "feishu_app", "ok": false, "error": "<urlopen error timed out>"}]}
- **Root cause:** TBD
- **Action:** Check SOAK_FEISHU_WEBHOOK / SOAK_SMTP_*
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261007-02

- **Time:** 2026-10-07T10:27:27
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20261007T022727Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261007-01

- **Time:** 2026-10-07T10:27:23
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20261007T022721Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261003-02

- **Time:** 2026-10-03T10:04:03
- **Severity:** Low
- **Symptom:** Notification failure
- **Impact:** Notification
- **Evidence:** {"ok": false, "channels": [{"channel": "feishu_app", "ok": false, "error": "<urlopen error timed out>"}]}
- **Root cause:** TBD
- **Action:** Check SOAK_FEISHU_WEBHOOK / SOAK_SMTP_*
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261003-01

- **Time:** 2026-10-03T10:03:43
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20261003T020342Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20261001-01

- **Time:** 2026-10-01T11:58:02
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20261001T035801Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260904-01

- **Time:** 2026-09-04T09:30:27
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo 451  {
  "code": 0,
  "msg": "Service unavailable from a restricted location according to 'b. Eligibility' in https://www.binance.com/en/terms. Please contact customer service if you believe you received this message in error."
}
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20260904T013027Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260903-01

- **Time:** 2026-09-03T09:30:16
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo 451  {
  "code": 0,
  "msg": "Service unavailable from a restricted location according to 'b. Eligibility' in https://www.binance.com/en/terms. Please contact customer service if you believe you received this message in error."
}
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20260903T013015Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260902-01

- **Time:** 2026-09-02T09:30:22
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo 451  {
  "code": 0,
  "msg": "Service unavailable from a restricted location according to 'b. Eligibility' in https://www.binance.com/en/terms. Please contact customer service if you believe you received this message in error."
}
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20260902T013021Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260901-01

- **Time:** 2026-09-01T10:15:21
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo 451  {
  "code": 0,
  "msg": "Service unavailable from a restricted location according to 'b. Eligibility' in https://www.binance.com/en/terms. Please contact customer service if you believe you received this message in error."
}
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20260901T021520Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260826-01

- **Time:** 2026-08-26T09:31:28
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance GET https://demo-fapi.binance.com/fapi/v1/exchangeInfo
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_demo\ops\recovery-report-20260826T013126Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260819-01

- **Time:** 2026-08-19T09:30:05
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** n/a
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260818-01

- **Time:** 2026-08-18T09:30:07
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** n/a
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260817-01

- **Time:** 2026-08-17T09:30:07
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** n/a
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260816-01

- **Time:** 2026-08-16T12:34:30
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** n/a
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260814-01

- **Time:** 2026-08-14T09:30:04
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** n/a
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260808-01

- **Time:** 2026-08-08T10:15:20
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance {"code":-2015,"msg":"Invalid API-key, IP, or permissions for action"}
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_testnet\ops\recovery-report-20260808T021517Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260807-01

- **Time:** 2026-08-07T09:30:17
- **Severity:** Critical
- **Symptom:** Recovery ERROR: futures position fetch failed for BTC/USDT: binance {"code":-2015,"msg":"Invalid API-key, IP, or permissions for action"}
- **Impact:** Recovery / Runtime
- **Evidence:** D:\SigForge\data\soak_testnet\ops\recovery-report-20260807T013016Z.json
- **Root cause:** recovery CLI error
- **Action:** Keep opens_blocked; fix network/API; re-run recovery
- **Resolution:** OPEN
- **Follow-up:** ops only; no architecture change

### INC-20260803-01

- **Time:** 2026-08-03T09:49:13
- **Severity:** High
- **Symptom:** Restart Drill FAIL (Day12)
- **Impact:** Restart / Recovery / Trade
- **Evidence:** D:\SigForge\data\soak_testnet\ops\drills\restart-drill-day12-20260803T014913Z.json
- **Root cause:** trade 阶段 `data_gate=block reasons=['FUNDING_AND_OI_FAILED','CORE_BELOW_FLOOR']`。funding/OI fallback 链仅含 Binance 主域名（api/fapi.binance.com 返回 HTTP 451 地区限制）+ Bybit（403），无可用兜底 → 两者同时 FETCH_FAILED → testnet 模式数据门禁 block → L5 未提交。OHLCV 靠 CoinGecko 兜底成功但 core_score 仍 < 70（testnet floor）
- **Action:** 新增 Gate.io 公开 API 兜底源 `GateFundingSource`（futures/usdt/funding_rate）与 `GateOpenInterestSource`（futures/usdt/contract_stats），追加进 `_perp_funding_fallback_sources` / `_perp_open_interest_fallback_sources`（futures + spot 两种 mainnet 注册路径均生效）。数据门禁从 block 恢复 allow（core_score 88）；重跑 drill 验证 **PASS**（trade 成功、dual_id=true、fills 5→6、live_alpha 4→5）
- **Resolution:** CLOSED
- **Follow-up:** 每日 health check 应恢复 GREEN；长期考虑将 Gate 也纳入 funding_history 的历史数据源

### INC-20260802-01

- **Time:** 2026-08-02T09:30:11
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** daily-report-2026-08-02.json；根因复现于 worktree ac4b5b5（`STDOUT_LEN=0 RC=1`）
- **Root cause:** 循环导入 `ImportError: cannot import name 'SigForgeApp'`（factory.py → alpha.gate → scorecard → layer2_factor.engine/daily/universe_helpers 顶层导入 SigForgeApp → 回环）。已由 commit `1a17103`（2026-08-02T16:22）修复：三处 SigForgeApp 运行时导入移入 `TYPE_CHECKING`
- **Action:** 代码已修复（1a17103）；重跑 recovery 验证 PASS
- **Resolution:** CLOSED（根因已由 1a17103 修复）
- **Follow-up:** 下一次 daily check 应恢复 PASS

### INC-20260801-01

- **Time:** 2026-08-01T20:09:00
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** daily-report-2026-08-01.json；与 INC-20260802-01 同源
- **Root cause:** 循环导入 `ImportError: cannot import name 'SigForgeApp'`（同 INC-20260802-01）
- **Action:** 已由 commit `1a17103`（2026-08-02）修复
- **Resolution:** CLOSED（根因同 1a17103）
- **Follow-up:** 无

### INC-20260731-01

- **Time:** 2026-07-31T09:30:05
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** daily-report-2026-07-31.json；与 INC-20260802-01 同源
- **Root cause:** 循环导入 `ImportError: cannot import name 'SigForgeApp'`（同 INC-20260802-01）
- **Action:** 已由 commit `1a17103`（2026-08-02）修复
- **Resolution:** CLOSED（根因同 1a17103）
- **Follow-up:** 无

### INC-20260730-01

- **Time:** 2026-07-30T09:30:06
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** daily-report-2026-07-30.json；与 INC-20260802-01 同源
- **Root cause:** 循环导入 `ImportError: cannot import name 'SigForgeApp'`（同 INC-20260802-01）
- **Action:** 已由 commit `1a17103`（2026-08-02）修复
- **Resolution:** CLOSED（根因同 1a17103）
- **Follow-up:** 无

### INC-20260729-02

- **Time:** 2026-07-29T09:45:05
- **Severity:** High
- **Symptom:** Restart Drill FAIL (Day7)
- **Impact:** Restart / Recovery / Trade
- **Evidence:** D:\SigForge\data\soak_testnet\ops\drills\restart-drill-day7-20260729T014505Z.json
- **Root cause:** recovery 子进程 `forecast.py` f-string SyntaxError（同 INC-20260729-01）→ CLI 无法 import → drill recovery 阶段失败
- **Action:** `bf5f758`（7/29 22:54）已修复语法错误；恢复后重跑 drill
- **Resolution:** CLOSED（根因同 bf5f758）
- **Follow-up:** Day12 drill 重跑验证

### INC-20260729-01

- **Time:** 2026-07-29T09:30:11
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** daily-report-2026-07-29.json；drill day7 报告保留完整 stderr（SyntaxError traceback）
- **Root cause:** `src/sigforge/cli/forecast.py` f-string SyntaxError（`{r[chr(39)+"symbol"+chr(39)]}` 破坏 Python 3.11 解析）→ CLI 无法 import → stdout 空。已由 commit `bf5f758`（2026-07-29T22:54）修复
- **Action:** 代码已修复；重跑 recovery 验证
- **Resolution:** CLOSED（根因已由 bf5f758 修复）
- **Follow-up:** 无

### INC-20260728-01

- **Time:** 2026-07-28T09:30:08
- **Severity:** Critical
- **Symptom:** Recovery ERROR: empty_stdout
- **Impact:** Recovery / Runtime
- **Evidence:** daily-report-2026-07-28.json；同 INC-20260729-01
- **Root cause:** `forecast.py` f-string SyntaxError（同 INC-20260729-01）；已由 commit `bf5f758` 修复
- **Action:** 代码已修复
- **Resolution:** CLOSED（根因同 bf5f758）
- **Follow-up:** 无

### INC-20260725-01

- **Time:** 2026-07-25T12:11:02
- **Severity:** High
- **Symptom:** Restart Drill FAIL (Day3)
- **Impact:** Restart / Recovery / Trade
- **Evidence:** D:\SigForge\data\soak_testnet\ops\drills\restart-drill-day3-20260725T041102Z.json
- **Root cause:** `restart_drill.py` 内联代码属性名 typo：`pipe.fills_recovery`（应为 `pipe.fill_recovery`）→ `AttributeError: 'ExecutionPipeline' object has no attribute 'fills_recovery'`。recovery 阶段 PASS，trade 阶段失败。已修正为 `pipe.fill_recovery`
- **Action:** 属性名已修正；恢复后重跑 drill
- **Resolution:** CLOSED（typo 已修正）
- **Follow-up:** Day12 drill 重跑验证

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

### INC-20260802-02（排查小结）

- **Time:** 2026-08-02T23:0x（排查完成）
- **Severity:** 信息（排查处置记录）
- **Symptom:** 7/28-8/2 连续 6 起 `Recovery ERROR: empty_stdout` 根因归档
- **Impact:** 无新增
- **Evidence:** 
  - `bf5f758`（7/29 22:54）修复 `forecast.py` f-string SyntaxError
  - `1a17103`（8/2 16:22）修复 `SigForgeApp` 循环导入（engine/daily/universe_helpers → TYPE_CHECKING）
  - drill day7 报告（restart-drill-day7-20260729T014505Z.json）保留完整 stderr traceback
- **Root cause:** 
  1. 7/28-7/29：`forecast.py` f-string 语法错误（chr(39) 混淆破坏 3.11 解析）→ CLI import 崩溃 → stdout 空
  2. 7/30-8/2：循环导入 `ImportError: cannot import name 'SigForgeApp'` → 同上
- **Action:** 两处根因均已在代码层修复；当前 HEAD 手动运行 `native-recovery --all-symbols --json` 返回 PASS（RC=0，stdout 含 JSON）
- **Resolution:** CLOSED
- **Follow-up:** 
  - 观察 8/3 09:30 daily check 是否恢复 PASS
  - **改进项**：`daily_check.run_native_recovery` 在 `empty_stdout` 时捕获的 stderr 未持久化到 daily-report（`build_report` 的 recovery 子集不含 stderr 字段），导致本次排查证据缺失。建议把 `stderr` 纳入 report dict 输出（非 Code Freeze 内的架构变更，属于 ops 观测改进）

---

<!-- 新 Incident 追加在上方模板之后、本行之前 -->
