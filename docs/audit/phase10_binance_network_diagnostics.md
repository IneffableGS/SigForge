# Phase 10 Binance 网络可达性诊断（只读）

> **Status:** 诊断完成 — Binance API 当前**可达**（经环境透明代理 fake-ip 路由）— 2026-08-04
> **Basis:** `docs/adr/0513-real-factor-panel-measurement-acceptance.md` v0.2（冻结不变）· 本轮为网络诊断，非 Phase 10 实施
> **机器可读:** `docs/audit/phase10_binance_network_diagnostics.json`（含 part2/part3 子数据）

## 1. DNS Matrix
| Host | IPv4 | IPv6 | 耗时 | 异常 |
|---|---|---|---|---|
| api.binance.com | 198.18.0.104 | 无 | ~0-17ms | **fake-ip（RFC2544 保留段，本地透明代理注入）** |
| www.binance.com | 198.18.0.105 | 无 | ~1-2ms | fake-ip |
| binance.com | 198.18.0.106 | 无 | ~2ms | fake-ip |

- Windows Resolve-DnsName 与 Python getaddrinfo 均返回 198.18.0.x（**解析一致，但为 fake-ip**，非真实 Binance 公网 IP）。
- 早期 P0 probe 曾解析到 103.252.115.153（真实 IP，被阻断）——**DNS 解析路径随时间变化**，当前被本地透明代理接管。
- 判断：存在本地 fake-ip 透明代理（如 clash 类），DNS 被劫持并路由流量。

## 2. TCP Matrix
| 目标 | 结果 | 耗时 |
|---|---|---|
| api.binance.com:443（fake-ip 198.18.0.104） | ✅ 成功 | ~1-3ms |
| www.binance.com:443（198.18.0.105） | ✅ 成功 | ~1ms |
| binance.com:443（198.18.0.106） | ✅ 成功 | ~1ms |
| api.binance.com 域名直连 | ✅ 成功 | ~1ms |

- **TCP 成功 = 连接本地透明代理**（fake-ip 虚拟 IP），非直连真实 Binance。早期真实 IP（103.252.115.153）直连超时。

## 3. TLS Matrix（SNI 保留）
| Host | 结果 | TLS 版本 | 证书 subject | issuer | 有效期 |
|---|---|---|---|---|---|
| api.binance.com | ✅ | TLSv1.3 (TLS_AES_128_GCM_SHA256) | *.binance.com | DigiCert Inc | 2027-01-09 |
| www.binance.com | ✅ | TLSv1.3 | *.binance.com | DigiCert Inc | 2027-01-09 |
| binance.com | ✅ | TLSv1.3 | *.binance.com | DigiCert Inc | 2027-01-09 |

- TLS handshake 成功，SNI 有效，证书为真实 Binance（DigiCert）。

## 4. HTTPS Matrix（只读 endpoint）
| Endpoint | 结果 | Status | 延迟 | Body 前缀 |
|---|---|---|---|---|
| /api/v3/ping | ✅ | 200 | ~1505ms | `{}` |
| /api/v3/time | ✅ | 200 | ~2624ms | `{"serverTime":1785855142502}` |
| /api/v3/exchangeInfo | ✅ | 200 | ~21926ms | `{"timezone":"UTC",...symbols:[ETHBTC,...]}` |

- 响应头：`via: CloudFront`、`x-amz-cf-pop: TPE54-P1`（台北边缘）、`server: nginx`、`x-mbx-*` 均真实 Binance。
- **未经过任何"区域拒绝"中间层**；未调用认证 endpoint。

## 5. Compare Matrix
| Host | /api/v3/time | 结果 |
|---|---|---|
| api.binance.com | 200 serverTime | ✅ |
| www.binance.com | 200 serverTime | ✅ |
| binance.com | 404 Not Found | ⚠️ 该 host 无此 endpoint（nginx 404，正常） |

## 6. Proxy Matrix
| 项 | 值 |
|---|---|
| HTTP_PROXY / HTTPS_PROXY / ALL_PROXY / NO_PROXY（env） | 空 |
| WinHTTP | ProxyEnable=0；ProxyServer=127.0.0.1:7890（**已配置但禁用**） |
| 实际模式 | env 无代理；**DNS fake-ip 表明本地透明代理在接管路由**（非系统代理设置，未修改） |
| 判定 | `direct (env) / fake-ip transparent proxy observed`；未自行启用 VPN/代理/修改系统 |

## 7. Python / ccxt Matrix
| 项 | 值 |
|---|---|
| Python | 3.11.9 |
| ccxt | 4.5.59 |
| create_binance_exchange | testnet=False + market_type=spot/future（显式，B-2） |
| load_markets (spot) | ✅ 4552 symbols / 722 USDT pairs / ~13934ms |
| load_markets (future) | ✅ 4552 symbols / 722 USDT pairs / ~14700ms |
| options.defaultType | spot / future 均正确显式 |

## 8. 原生 HTTPS vs ccxt
- **两者现在都成功**（原生 HTTPS 200；ccxt load_markets 成功）。
- 早期两者都失败（原生 451 / ccxt RequestTimeout）——为网络路径变化所致，**非 ccxt/配置问题**。

## 9. 多 IP / 多 Host 结论
- 当前解析 IP 全部为 fake-ip（198.18.0.x），逐 IP TCP 全部成功（经代理）。
- 真实公网 IP（103.252.115.153）早期直连超时——当前不再作为解析结果。
- IPv6 无解析记录；域名 HTTPS 与 IP+SNI 均成功。

## 10. 诊断结论分类
**NET-REACHABLE-VIA-ENV-PROXY**（非 NET-DNS / NET-TCP / NET-TLS / NET-HTTPS-451 / NET-PROXY / CCXT-CONFIG / UNKNOWN）

- 早期 BLOCK 根因：DNS 解析到被阻断公网 IP → TCP 超时 + HTTP 451（区域拒绝）。
- 当前状态：环境网络路径变化（本地透明代理 fake-ip 接管）→ Binance API 经 CloudFront 真实可达。
- **非代码问题**：ccxt 配置正确（testnet=False + market_type 显式）、未修改生产代码、未启用/修改系统代理。

## 11. 是否具备 P0 重跑条件
**具备**：
- A. spot/future API 可达 ✅
- B. testnet=False 生效（返回真实市场 4552 symbols）✅
- C. market_type 显式指定 ✅
- D. ≥10 真实 symbol 可获取（722 USDT pairs）✅
- E. **R0-5 whitelist availability gate PASS**（spot 与 future 均通过）✅

## 12. 是否解除 P1 BLOCKED
- **具备解除条件**（Binance API 可达 + R0-5 PASS）。
- 正式解除与进入 I1 由后续裁决确认（本轮为诊断，不自行进入下一阶段）。

## 测试/诊断动作清单
- `Resolve-DnsName api/www/binance.com`（Windows resolver，DnsOnly）
- `socket.getaddrinfo`（Python resolver）
- `socket.create_connection` 逐 IP + 域名 443（IPv4）
- `ssl.wrap_socket(server_hostname=...)` TLS handshake + getpeercert
- `urllib` GET /api/v3/ping、/time、/exchangeInfo（只读）
- 对比 host：api / www / binance.com 的 /api/v3/time
- 环境代理变量 + WinHTTP 注册表（只读）
- `create_binance_exchange(testnet=False, market_type=spot/future).load_markets()`（ccxt 复现）

## 时间戳与执行环境
- 诊断时间：2026-08-04（UTC）；主机：当前执行环境（Windows，python 3.11.9）。
- 未修改系统 DNS、未修改代理、未修改生产代码、未执行 backfill、未执行 R0/R1/R2、未切换数据源。