# SigForge L1：Farside ETF + Santiment 接入设计

**日期:** 2026-07-13  
**状态:** 已实现  
**前置:** [L1 crypto data deepen](2026-07-12-l1-crypto-data-deepen-design.md)；`EtfFlowSource`（HTTP JSON）；FreeOnChainStack；Fear&Greed / 可选 CryptoPanic  
**用户确认:** 方案 1（双 CLI sync + 只读 Source）；Farside 资产 BTC/ETH/SOL/Hyperliquid；Santiment Free 有 lag 指标当慢变量并降权；analyze 热路径不爬网

---

## 1. 背景与目标

| 缺口 | 现状 |
|------|------|
| ETF 流 | `etf_flow.url` 常为空 → `etf_flow_24h_usd=None`；无稳定免 Key 公开 JSON API |
| 社交热度 | CryptoPanic 需 Key；Fear&Greed 已有但非按币 |
| 链上加深 | CryptoQuant 有 Key 时可用；缺第二源与 whale/social 结构化字段 |

**目标（按顺序）：**

1. **Farside：** CLI 日更 scrape → 本地 JSON → `EtfFlowSource` 只读 → `derivatives.etf_flow_24h_usd`  
2. **Santiment：** CLI sync GraphQL → 本地 JSON → ONCHAIN/SOCIAL 只读 merge；有 lag 的指标降权  

**非目标：** analyze 热路径实时爬 Farside / 打 SanAPI；把 30d-lag 指标当地内主开仓信号；统一 ExternalSnapshotStore 大抽象；Santiment funding/OI（已有交易所源）。

### 成功标准

1. `admin etf-sync-farside` 写出 `btc/eth/sol/hype` JSON；`analyze BTC/USDT` 出现非空 `etf_flow_24h_usd`（有缓存时）  
2. `admin santiment-sync`（有 `SANTIMENT_API_KEY`）写出缓存；snapshot 可见 Santiment 字段  
3. 人为过期 `as_of` → analyze 仍通；`status=degraded` 且置信度折扣生效  
4. `admin doctor --secrets` 列出 `SANTIMENT_API_KEY`  
5. 无网/无缓存时不崩，仅 degraded  

---

## 2. 架构与数据流

```
[定时 / 手动]
  sig-forge admin etf-sync-farside
       │  scrape HTML
       ▼
  data/etf_flow/{btc,eth,sol,hype}.json
       │
  EtfFlowSource (本地文件，按 symbol)
       ▼
  DerivativesStack → snapshot.derivatives.etf_flow_24h_usd

  sig-forge admin santiment-sync
       │  GraphQL
       ▼
  data/santiment/{slug}/{metric}.json
       │
  SantimentOnChainSource / SantimentSocialSource
       ▼
  FreeOnChainStack / Social stack merge
       ▼
  L4：lag_days>0 或 degraded → 置信度降权
```

**硬约定：** analyze / trade **不**爬 Farside、**不**直连 SanAPI；只读磁盘。缓存缺失/过期 → 字段缺省或 degraded，**不造假数**。

Hyperliquid ETF 映射交易对：`HYPE/USDT`（可配置）。

---

## 3. Farside sync + JSON 契约

### CLI

```powershell
sig-forge admin etf-sync-farside
sig-forge admin etf-sync-farside --asset btc
sig-forge admin etf-sync-farside --json
```

- 实现：`layer1_data/sources/etf_flow/` 下解析 + 写盘模块；`cli/admin.py` 注册  
- URL：`https://farside.co.uk/{btc,eth,sol,...}/`（Hyperliquid 路径实现时探测确认）  
- 取最近一个 **Total 非 `-` 且当日行完整** 的交易日；半成品行跳过  
- 失败：exit ≠ 0，**不覆盖** last-good 文件  

### 输出

路径：`data/etf_flow/{asset}.json`，`asset ∈ {btc,eth,sol,hype}`

```json
{
  "etf_flow_24h_usd": 90400000.0,
  "as_of": "2026-07-10",
  "unit_source": "usd_millions",
  "source": "farside",
  "asset": "btc",
  "synced_at": "2026-07-13T12:00:00+00:00",
  "lead_ticker": "IBIT",
  "total_usd_millions": 90.4
}
```

Farside 表内为 **US$ millions** → 写入前 × `1_000_000`。

### 读取（扩展 `EtfFlowSource`）

- `provider: auto`：本地文件优先，否则现有 HTTP `url`  
- `dir`：相对 `data_dir`（默认 `etf_flow`）  
- symbol → 文件：`BTC/*`→`btc.json`，`ETH/*`→`eth.json`，`SOL/*`→`sol.json`，`HYPE/*`→`hype.json`；其它 → degraded  
- `as_of` 距今 > `max_age_days`（默认 3）→ 仍返回数值但 `status=degraded`，`reason=stale`  

### 配置

```yaml
data_providers:
  etf_flow:
    enabled: true
    provider: auto
    dir: etf_flow
    max_age_days: 3
```

运维：Task Scheduler 每天美东收盘后跑 1–2 次 sync（写入 `docs/ops`）。

---

## 4. Santiment sync + 指标与降权

### Free 计划含义（lag）

受限指标常见限制：约 1 年历史，且 **最近约 30 天不可用**。  
`lag_days = (utcnow.date − as_of.date).days`。有 lag 的数据作 **慢变量**：可进证据，**不得**当地内主净流；L4 **降权**。

### CLI

```powershell
sig-forge admin santiment-sync
sig-forge admin santiment-sync --slug bitcoin
sig-forge admin santiment-sync --json
```

- `.env`：`SANTIMENT_API_KEY`  
- Endpoint：`https://api.santiment.net/graphql`  
- 失败不覆盖 last-good；记录 rate-limit 头（若有）  

### 首版指标

| metric | DataKind | 字段 |
|--------|----------|------|
| `exchange_inflow` | ONCHAIN | `santiment_exchange_inflow` |
| `exchange_outflow` | ONCHAIN | `santiment_exchange_outflow` |
| 派生 net | ONCHAIN | 仅 `lag_days==0` 且 CQ 不可用时可作为 `exchange_netflow_proxy` / `netflow_quality=santiment` |
| `whale_transaction_volume_100k_usd_to_inf` | ONCHAIN | `santiment_whale_volume_usd` |
| `social_volume_total` | SOCIAL | `santiment_social_volume` |

默认 slug：`bitcoin`, `ethereum`, `solana`（HYPE 若 slug 可用可扩展，否则 skip）。  
日频 `interval: "1d"`；约 3×4 = 12 calls/天，适配 Free ~1000/月。

### 缓存

`data/santiment/{slug}/{metric}.json`：

```json
{
  "metric": "exchange_inflow",
  "slug": "bitcoin",
  "value": 1234.5,
  "as_of": "2026-06-13T00:00:00Z",
  "lag_days": 30,
  "restricted": true,
  "synced_at": "2026-07-13T12:00:00Z",
  "source": "santiment"
}
```

### Merge 与降权

1. CryptoQuant 真净流优先于 Santiment  
2. Santiment 净流仅当 CQ 不可用 **且** `lag_days == 0`（`max_lag_days_for_primary`）时可作主净流质量标签  
3. `lag_days > 0`：写入 snapshot 供证据，`status=degraded`，不抢 `netflow_quality`  
4. L4 折扣：`confidence *= max(lag_confidence_floor, 1 - lag_days/60)`，默认 floor `0.25`  
5. CryptoPanic 保持可选；有 Santiment social 时 Fear&Greed + Santiment 为主  

### 配置

```yaml
data_providers:
  santiment:
    enabled: true
    cache_dir: santiment
    slugs: [bitcoin, ethereum, solana]
    metrics:
      - exchange_inflow
      - exchange_outflow
      - whale_transaction_volume_100k_usd_to_inf
      - social_volume_total
    max_lag_days_for_primary: 0
    lag_confidence_floor: 0.25
```

---

## 5. 错误处理

| 场景 | 行为 |
|------|------|
| Farside HTML/HTTP 失败 | sync 失败；保留 last-good |
| 当日行全 `-` | 用上一完整交易日；无则失败 |
| Santiment 无 key / 401 | sync 失败；analyze 跳过 |
| 429 / 月配额尽 | 保留 last-good；degraded |
| ETF 缓存 stale | 可读 + degraded |
| 未知 symbol | 不注入假数 |

---

## 6. 测试与验收

### 测试

- HTML fixture → 正确 `as_of` / Total×1e6；跳过半成品行  
- Santiment 缓存 → CQ 优先；lag>0 不抢 netflow_quality  
- `lag_days` 折扣公式单元测试  
- 可选 `@pytest.mark.network` 真爬/真 GraphQL（默认 CI 跳过）  

### 验收清单

见 §1 成功标准。

---

## 7. 实现顺序

1. Farside 解析 + CLI + `EtfFlowSource` 文件读取 + 配置 + 测试 + 简短 ops 说明  
2. Santiment client + CLI + onchain/social 只读源 + merge/降权 + secrets + 测试  
3. doctor/data_providers 状态行（可选）  

---

## 8. 决策记录

| 项 | 选择 |
|----|------|
| 总体方案 | 双 CLI sync + 只读 Source（方案 1） |
| Farside 喂数 | A：admin CLI → 本地 JSON |
| Farside 资产 | BTC + ETH + SOL + Hyperliquid |
| Santiment 喂数 | A：admin CLI → 本地 JSON |
| Free lag | A：慢变量 + L4 降权；不作日内主信号 |
