# EP1 Phase 10 P1 BLOCKER — Binance API 不可达（网络/地缘封锁）

> **Status: BLOCKED（外部网络依赖）** — 2026-08-04
> **Basis:** `docs/adr/0513-real-factor-panel-measurement-acceptance.md` v0.2（HR-7 / D9 / D1）· `docs/implementation/EP1_Phase10_Implementation_Plan.md` v0.1（P0 → P1 条件）· `docs/audit/phase10_p0_baseline.md`（P0 readiness）

## a. 已尝试的网络路径
| 路径 | 方法 | 结果 |
|---|---|---|
| 代理环境 | 检查 HTTP_PROXY / HTTPS_PROXY / ALL_PROXY | 无代理配置 |
| DNS 解析 | `Resolve-DnsName api.binance.com` | ✅ 正常：103.252.115.153（A）+ IPv6 |
| TCP 443 | `socket.create_connection(("api.binance.com",443))` | ❌ TimeoutError（10s） |
| TCP 443（直连 IP） | `socket.create_connection(("103.252.115.153",443))` | ❌ TimeoutError |
| TLS 握手 | `ssl.wrap_socket` 到 api.binance.com:443 | ❌ TimeoutError（TCP 层已阻断） |
| HTTPS GET /api/v3/ping | `urllib.request` | ❌ **HTTP 451 Unavailable For Legal Reasons** |
| ccxt load_markets（P0 probe） | `create_binance_exchange(testnet=False, market_type=spot/future)` | ❌ RequestTimeout（spot + future 均超时） |

## b. 失败证据
- **TCP 层阻断**：api.binance.com 与其解析 IP（103.252.115.153）的 443 端口均连接超时（SYN 无响应/被阻断）。
- **HTTP 451**：HTTPS 请求到达中间层后返回 **451 Unavailable For Legal Reasons**——Binance 对当前区域（Asia/Shanghai）的访问返回地缘封锁。
- **ccxt 层面**：`load_markets()` 因底层网络不可达而 RequestTimeout（非 ccxt 配置错误）。

## c. 是否属于代码问题
**否**：
- ccxt 4.5.59 / python 3.11.9 配置正确（`testnet=False` + 显式 `market_type` 均已按 B-2 指定）。
- DNS 正常、无代理配置、无本地防火墙配置异常。
- 根因 = **当前网络环境对 Binance API 的地缘封锁**（TCP 阻断 + 451 区域拒绝），非代码/配置问题。
- 未修改任何生产代码来解决网络问题；未绕过 B-2。

## d. 进入 P1 所需的最小环境条件
1. 网络可达 Binance API 的环境（非封锁区域，或经合法代理/VPN 可访问 `api.binance.com`）。
2. 满足后重跑：P0 数据源探测（spot/future）→ R0-5 whitelist 可获取性预检 → ≥10 可获取 symbol → 才进入 P1（I1/I2）。
3. 当前环境不满足 → **P1 保持 BLOCKED**。

## e. 数据源替换（如需）
- **不自行决策**：不切换 Gate.io、其他交易所或本地数据文件。
- 若必须替换数据源：需 **ADR FOLLOW-UP**（评估替代真实数据源，冻结 D1 替代方案），不修改 ADR-0513 v0.2 冻结决策。

## 冻结边界保持确认
- ADR-0513 未修改；Phase 10 Issue Breakdown 未修改。
- 未创建新数据源方案；未执行 backfill；未执行 R0/R1/R2。
- 未创建 synthetic/injected 数据冒充 real-market measurement。
- 未降低 ≥10 symbols / ≥210 valid 4h timestamps / ≥200 IC points 门槛。
- Real-Market Measurement Acceptance = **NOT READY**（维持）。

## 环境迁移后重测（2026-08-04，同一执行环境复测）
- 结果：网络状态未变——TCP 443（api.binance.com + IP）仍 TimeoutError；HTTPS /api/v3/ping 仍 HTTP 451。
- **P1 BLOCK 保持**：当前执行环境仍无法访问 Binance API；whitelist availability probe 未执行（API 不可达）。
- 解锁条件不变：需可访问 Binance API 的执行环境（合法代理/VPN/非封锁区域）后重跑 P0 probe → R0-5 → P1。
