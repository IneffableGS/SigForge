# Credential Isolation Verification — 2026-08-30

**Module:** `scripts/credential_isolation_verify.py`
**Mode:** read-only audit（无网络、无订单、无状态变更）
**Evidence:** `evidence.json`（同一目录，machine-readable）
**Verdict:** `PASS`（read-only audit scope）

## 1. Purpose

Production Gap Audit（Track 1, Task 7）要求对目标 live profile 的 credential
isolation 做可验证的只读审计：确认 mainnet 凭据只从 mainnet 允许的来源解析，
不跨环境 fallback，且 evidence/log 中绝不出现 secret 值。

## 2. Method

1. 通过既有 `BinanceCredentialProvider`（唯一凭据解析入口）解析
   `BinanceEnvironment.MAINNET` 凭据；
2. 校验 `resolved_source` ∈ mainnet profile 的 `credential_sources`
   （`BINANCE_MAINNET_API_KEY` / legacy `BINANCE_API_KEY`），否则判定
   `cross_env_fallback`；
3. evidence 只包含布尔值、来源名、长度与公开 key fingerprint
   （SHA-256 前 16 hex），并在序列化后做泄漏安全网检查
   （`evidence_contains_secret`），发现泄漏立即 fail-closed。

## 3. Environment snapshot（仅布尔/长度，无值）

| Variable | Process env set | User env set |
| --- | --- | --- |
| `BINANCE_MAINNET_API_KEY` | NO | NO |
| `BINANCE_MAINNET_API_SECRET` | NO | NO |
| `BINANCE_API_KEY` | NO | YES |
| `BINANCE_API_SECRET` | NO | YES |
| `BINANCE_DEMO_API_KEY` | NO | NO |
| `BINANCE_DEMO_API_SECRET` | NO | NO |

`.env` 存在于仓库根（脚本显式以此为 dotenv 合并源）。

## 4. Verification matrix

| Check | Result | Detail |
| --- | --- | --- |
| resolved | PASS | mainnet 凭据成功解析 |
| resolved_source | PASS | `BINANCE_API_KEY`（mainnet legacy source，允许） |
| source_allowed | PASS | source ∈ allowed sources |
| cross_env_fallback | PASS | false（demo/testnet 来源未被读取） |
| evidence_contains_secret | PASS | false（序列化输出不含 key/secret 值） |
| key_fingerprint | n/a | `feb7613d5785bd62`（公开审计标识） |

## 5. Interpretation

- 当前环境通过 legacy `BINANCE_API_KEY`/`BINANCE_API_SECRET` 提供 mainnet
  凭据；该来源是 `BinanceEnvironmentProfile.MAINNET` 的允许来源，不构成
  跨环境 fallback（provider 层已显式禁止 demo/testnet → mainnet 猜测）。
- 所有 evidence 均为布尔/长度/fingerprint；实际 key/secret 值未写入任何
  evidence 文件或输出。
- **边界声明：** 本审计是只读、代码/解析层的 `TEST_VERIFIED` 级验证；
  **不是** live credential drill。真实账户级 credential isolation 演练仍为
  `REQUIRES_SANCTIONED_LIVE_EXECUTION`（需人工授权），本报告不构成交易或
  live 授权。

## 6. Files

- `scripts/credential_isolation_verify.py`（只读 verifier）
- `tests/test_credential_isolation_verify.py`（4 tests，PASS）
- `docs/audits/2026-08-30-credential-isolation-verification/evidence.json`

## 7. Constraints honored

- Frozen Zone diff = 0
- P5 = 0 touch
- USER WIP 原样保留
- 未 push / PR
- 未执行 live 调用或真实交易
