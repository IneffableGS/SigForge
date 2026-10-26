# HG-ARKX402-1026 — 接入 Arkham x402 免费端点（SIWX 签名登录）

> **类型：** 治理决定记录（把会话中所有者的决定落成文件）
> **日期（UTC）：** 2026-10-26
> **变更台账：** CHG-2026-10-042
> **状态：** **已批准实施** — 所有者 2026-10-26 原话："https://arkm.com/api/docs#add-ons/x402-agent-payments，参考该网站文档，接入ARKHAM 免费 API 服务"
> **approved_by：** IneffableGS（仓库所有者）。本文由 AI 助手起草，只负责记录决定。合并需所有者另行批准。

## 调研结论（2026-10-26，FACT）

来源：`https://api.arkm.com/x402/llms.txt` 与 `https://api.arkm.com/x402/openapi.json`（92 个端点）。`arkm.com/api/docs` 页面本身返回 403（Cloudflare 拦截），所以依据的是服务自己提供的这两份文档。

- x402 是按请求付费：每个 Arkham credit 0.20 美元，用钱包支付。例如 `/balances/entity` 每次 1.00 美元，`/intelligence/entity` 每次 0.20 美元，`/flow/entity` 每次 0.60 美元。
- 只有 3 个端点免费，但要求 SIWX 签名登录（Base 链上的 EIP-191 签名，或 Solana 上的 ed25519 签名）：
  - `/chains`：支持的链列表；
  - `/networks/status`：每条链的原生币价格、24 小时成交量、市值、区块高度、累计转账数、gas 费；
  - `/arkm/circulating`：Arkham 自家代币 ARKM 的流通量。
- 实测：用临时 ed25519 密钥签名后，`/chains` 和 `/networks/status` 均返回 200。

## 实施

- 只接入 `/networks/status`。`/chains` 的内容已包含在 `/networks/status` 里；ARKM 流通量对研究没有用处。
- 签名身份是每次运行时在内存里新生成的 ed25519 密钥：没有余额，不写入磁盘，代码只会签署 SIWX 登录消息。
- 如果服务端返回的挑战要求付款（`accepts` 非空），或者不提供 ed25519 登录方式，就拒绝（`SignInRefused`），不写入任何数据。
- 由 `SigForge-Research-Sources` 每 6 小时运行一次，存储为 `data/research_sources/arkham_free.db` 中的 `arkham_network_status` 表，同时保存原始 JSON。
- 有研究价值的是每条链自己的字段：区块高度、累计转账数（相邻快照相减就是期间转账量）、gas 费。base、ethereum、robinhood 的原生币都是 ETH，这几条链的价格、成交量、市值重复，只是 ETH 的行情。
- 只采集，不进入决策。
- 新代码直接使用 `cryptography`（此前是 ccxt 带进来的间接依赖），现已在 `pyproject.toml` 中显式声明。
- 带 key 的 Arkham 标准 API（`ARKHAM_API_KEY`，HG-KEYED-1026）保持不变，仍待所有者决定（OI-40）。
- `.env.example` 和本机 `.env` 补上了 `LUNARCRUSH_API_KEY=`、`ARKHAM_API_KEY=` 两个空占位项。
