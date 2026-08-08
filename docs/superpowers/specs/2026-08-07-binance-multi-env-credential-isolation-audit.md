# Binance Multi-Environment Credential Isolation Audit

Date: 2026-08-07
Repo: D:\SigForge
HEAD: `95fe1c4`（master，未 push）
Status: **AUDIT + DESIGN ONLY — implementation NOT started**

## 1. Executive Summary

WP-08F Credential Gate 反复返回 Binance Futures `-2015`。实测证明根因不是
endpoint 选错，也不是 demo key 无效，而是 **Windows 用户级环境变量中的
Mainnet 凭据遮蔽了 `.env` 中的 Demo 凭据**，叠加 **ccxt_factory.py 硬编码
经典 Testnet endpoint（`testnet.binancefuture.com`），与当前官方 Demo
Trading endpoint（`demo-fapi.binance.com`）不一致**。

实测证据（全部只读 GET account/balance）：

| 凭据来源 | 端点 | 结果 |
| --- | --- | --- |
| Windows 用户级 env（`xBwlyjkp…`, SHA16 `feb7613d…`） | `fapi.binance.com` Mainnet | ✅ OK（USDT 120.0） |
| Windows 用户级 env | `demo-fapi.binance.com` | ❌ -2015 |
| Windows 用户级 env | `testnet.binancefuture.com` | ❌ -2015 |
| `.env`（`QNzeTdRN…`, SHA16 `2821acb4…`） | `demo-fapi.binance.com` | ✅ OK（USDT 5221.33） |
| `.env` | `fapi.binance.com` Mainnet | ❌ -2015 |
| `.env` | `testnet.binancefuture.com` | ❌ -2015 |

结论：`.env` 里确实是有效的 Demo Trading key；`load_env_settings()` 因为
pydantic-settings 环境变量优先 + `load_dotenv(override=False)`，实际读到的是
Windows 全局 env 里的 Mainnet key。仓库当前没有“环境一等配置”概念，凭据与
endpoint 靠隐式/偶然行为绑定，Mainnet 凭据存在被 Demo/Testnet 流程意外加载
的路径。

## 2. Current Repository State

- HEAD: `95fe1c4`（`wp08d: add startup heartbeat and reboot drill`）
- Branch: `master`（origin/master ahead 10，未 push）
- Python: `.venv` / 3.11
- Working tree：phase13 既有未提交修改 + `native-soak-incident-log.md` +
  WP-08 spec 文档（未提交）— 均保持原样，本轮未触碰
- Windows 用户级环境变量：`BINANCE_API_KEY` / `BINANCE_API_SECRET`
  （Mainnet）— **未删除、未修改**
- `.env`：`BINANCE_API_KEY` / `BINANCE_API_SECRET`（Demo Trading）、
  `BINANCE_TESTNET=true` — **未修改**

## 3. Current Credential Sources

全部读取路径（rg 全仓库核实）：

| # | 位置 | 读取方式 | 用途 |
| --- | --- | --- | --- |
| 1 | `src/sigforge/core/config/settings.py` `EnvSettings` | pydantic `env_prefix="BINANCE_"`，**环境变量优先于 .env** | api_key / api_secret / testnet / spot_api_base |
| 2 | `src/sigforge/core/config/bootstrap.py` `bootstrap_env()` | `load_dotenv(path, override=False)` | 把 .env 灌入 os.environ，**不覆盖已有环境变量** |
| 3 | `src/sigforge/application/factory.py` `build_dry_run_app` / `build_testnet_app` / `build_live_app` | `env = env or load_env_settings()` → `BinanceExchange(api_key=env.api_key, api_secret=env.api_secret, ...)` | 三种 execution runtime 均从同一 EnvSettings 取 key |
| 4 | `src/sigforge/application/mode_runtime.py` | `check_readiness()` 仅检查 `env.is_configured` | promote 到 testnet/live 的 readines 检查（不校验环境绑定） |
| 5 | `src/sigforge/application/secrets_status.py` | `_resolve_secret_value` → `env.api_key` / `env.api_secret` | `sig-forge admin doctor --secrets` |
| 6 | `src/sigforge/application/connectivity.py` | `probe_testnet_connectivity()` → `load_env_settings()` | testnet 连通性探测 |
| 7 | `scripts/p0_validate_testnet.py` | `load_env_settings()` + `create_binance_futures_testnet_exchange` | 验证 testnet key（硬编码经典 testnet URL） |
| 8 | `scripts/p0_sync_ft_keys.py` | `load_env_settings()` → 写 freqtrade local config | 同步 key 到 gitignored freqtrade 配置 |
| 9 | `config/integrations.yaml` | `resolver: binance.api_key` / `binance.api_secret` | doctor 注册表元数据 |
| 10 | `src/sigforge/layer1_data/sources/registry.py` | `register_ccxt_sources()` → `create_binance_exchange(api_key=env.api_key, ...)` | L1 数据源（testnet 时） |

## 4. Current Endpoint Sources

| # | 位置 | endpoint | 环境 |
| --- | --- | --- | --- |
| 1 | `src/sigforge/core/exchange/ccxt_factory.py` `_BINANCE_TESTNET_FAPI` + URL dict | `https://testnet.binancefuture.com/fapi/{v1,v2,v3}` | 硬编码“经典 Testnet” |
| 2 | `src/sigforge/core/exchange/ccxt_factory.py` `create_binance_exchange(testnet=True)` | `set_sandbox_mode(True)` → ccxt 内置 sandbox：spot `testnet.binance.vision`、fapi `testnet.binancefuture.com` | 隐式 |
| 3 | `src/sigforge/core/exchange/ccxt_factory.py` `create_execution_exchange(testnet=True, market_type=future/swap)` | 转发到 #1 | 执行路径 |
| 4 | `src/sigforge/layer1_data/sources/binance_derivatives.py` / `public_binance.py` | `https://fapi.binance.com` / `data-api.binance.vision` | Mainnet 公共数据 |
| 5 | `config/integrations.yaml` | `endpoints: [fapi.binance.com, api.binance.com]` | 元数据 |
| 6 | `config/sigforge.yaml` / `config/soak_testnet/sigforge.yaml` | `testnet: true` + `data_market_mode: mainnet` | 配置标志 |

Demo Trading endpoint（`demo-fapi.binance.com`）在仓库代码中**不存在**。

## 5. Current Configuration Dataflow

```
Environment selection
  CLI: sig-forge serve-trading --mode testnet|live
  or   build_app(mode) / build_{dry_run,testnet,live}_app
        │
        ▼
Config resolution
  load_sigforge_settings(config_dir)   ← yaml（testnet / profile_role / market_type）
  load_env_settings()                  ← EnvSettings (pydantic)
        │
        ▼
Credential resolution  ⚠️ SHADOWING HERE
  pydantic: process env var > .env
  bootstrap_env(): load_dotenv(override=False) → 不覆盖已存在 env var
  ⇒ Windows 用户级 BINANCE_API_KEY/SECRET（Mainnet）遮蔽 .env（Demo）
        │
        ▼
Endpoint resolution  ⚠️ MISMATCH HERE
  create_execution_exchange(testnet=True, future) → 硬编码 testnet.binancefuture.com
  （demo key 只对 demo-fapi.binance.com 有效 ⇒ -2015）
        │
        ▼
Validation  ⚠️ 几乎缺失
  仅：env.is_configured（key 非空）、profile_role=trading、mode ∈ {testnet,live}
  无 credential ↔ endpoint ↔ environment 一致性校验
        │
        ▼
CCXT / BinanceExchange(api_key, api_secret, testnet)
        │
        ▼
OMS → RiskGuard → SafetyGate → SubmissionLedger → order execution
```

标记：

- **implicit fallback**：`env = env or load_env_settings()`；`create_execution_exchange` 无显式 endpoint 参数
- **environment leakage**：同一 `EnvSettings` 同时服务 dry_run/testnet/live 三种模式
- **credential shadowing**：Windows 用户级 env 遮蔽 .env（已实测）
- **endpoint mismatch**：经典 testnet URL vs demo key（已实测 -2015）
- **Mainnet accidental exposure**：`serve-trading --mode live` 会直接加载 Windows 全局 Mainnet key 并走真实交易，无额外 gate 校验 key 归属

## 6. Risk Register

| # | 风险 | 严重度 | 现状证据 |
| --- | --- | --- | --- |
| R-1 | 凭据遮蔽：Windows env 覆盖 .env | **P0** | `load_env_settings()` 实测返回 Mainnet key；`bootstrap_env()` override=False |
| R-2 | endpoint 错配：经典 testnet vs demo | **P0** | ccxt_factory 硬编码；demo key 在 testnet URL 返回 -2015 |
| R-3 | Mainnet 意外加载：`--mode live` 用同一 EnvSettings | **P0** | build_live_app 无 key 归属校验 |
| R-4 | 无显式 BINANCE_ENV 一等配置 | **P1** | 环境从 CLI mode / yaml testnet / env.testnet 三处隐式推导 |
| R-5 | promote 路径不校验凭据 | **P1** | mode_runtime.check_readiness 仅检查 is_configured |
| R-6 | p0 脚本误导 | **P2** | `p0_validate_testnet.py` 提示创建经典 testnet key，与 demo 平台脱节 |
| R-7 | Classic Testnet 与 Demo 混淆 | **P2** | 文档/脚本/提示混用 testnet.binancefuture.com |
| R-8 | 无日志指纹审计 | **P2** | 现状无 environment/credential-source 日志；secret 本身未泄露（良好） |
| R-9 | freqtrade 桥无环境绑定 | **P2** | `p0_sync_ft_keys.py` 直接写 env key 到本地配置 |

## 7. Mainnet / Demo / Classic Testnet Relationship

### 7.1 官方现状

- **Classic Testnet**：`https://testnet.binancefuture.com`（GitHub/邮箱门户创建
  key）。Binance 公告（2025-08-27）称 Futures Mock Trading 与 Testnet 将升级
  改版，经典 testnet 逐步不可用。
- **Demo Trading（现行官方测试环境）**：`https://demo-fapi.binance.com`（REST）、
  使用主站账号在 `demo.binance.com/en/my/settings/api-management` 创建 demo key。
  Demo key 与 Mainnet key 是独立记录，**只对 demo 端点有效**。
- **Mainnet**：`https://fapi.binance.com`，使用主站 API 管理创建的 key。

### 7.2 仓库现状 vs 官方

| 环境 | 官方 endpoint | 仓库 endpoint | 仓库 key 来源 | 状态 |
| --- | --- | --- | --- | --- |
| Mainnet / LIVE | `fapi.binance.com` | `fapi.binance.com`（ccxt 默认） | Windows env / .env 同名变量 | ⚠️ 无隔离 |
| DEMO | `demo-fapi.binance.com` | **不存在** | `.env`（实际是 demo key） | ❌ endpoint 错配 |
| CLASSIC TESTNET | `testnet.binancefuture.com` | 硬编码默认 | 经典 testnet key | ⚠️ 是否仍需保留待审计 |

### 7.3 Classic Testnet 去留建议

当前仓库所有“testnet”文案/脚本都指向经典 testnet，但 WP-08F 需要的是
Demo Trading。建议：

- 若 WP-08F Soak 使用 Demo Trading → Classic Testnet 仅保留为 legacy
  兼容 profile（可运行但不再作为默认），并在文档标注 deprecated。
- 不擅自删除任何 endpoint 支持；删除/弃用需单独设计批准。

**Outcome（2026-08-08, Retire Classic Testnet Migration S1–S6）：** Classic Testnet 已按本审计 §7.3 方向正式退役——profile 保留为
`DEPRECATED + FAIL-CLOSED`（无任何 credential fallback，`environment=None` 在 exchange factory 层 fail-closed），
`BINANCE_TESTNET_*` 不再被消费，Demo Trading（`demo-fapi.binance.com`）成为唯一正式测试环境。历史证据保留不变。

## 8. Design Options

### Option A — Explicit BINANCE_ENV + per-environment env var names

```text
BINANCE_ENV=mainnet|demo|testnet
BINANCE_MAINNET_API_KEY / BINANCE_MAINNET_API_SECRET
BINANCE_DEMO_API_KEY / BINANCE_DEMO_API_SECRET
BINANCE_TESTNET_API_KEY / BINANCE_TESTNET_API_SECRET
```

- 优点：改动小、直观、与现有 EnvSettings 兼容；CLI 传 `--env` 与 env var 二选一。
- 缺点：仍是“环境变量驱动”的隐式解析；Windows 全局 env 中旧
  `BINANCE_API_KEY` 需要显式兼容规则，否则仍会干扰 mainnet 解析。

### Option B — Environment Profile（yaml/config 驱动）

```yaml
binance:
  mainnet:
    endpoint: https://fapi.binance.com
    api_key_source: BINANCE_MAINNET_API_KEY
    secret_source: BINANCE_MAINNET_API_SECRET
    allow_live: true
    live_safety_gate: required
  demo:
    endpoint: https://demo-fapi.binance.com
    api_key_source: BINANCE_DEMO_API_KEY
    secret_source: BINANCE_DEMO_API_SECRET
    allow_live: false
  testnet:
    endpoint: https://testnet.binancefuture.com
    api_key_source: BINANCE_TESTNET_API_KEY
    secret_source: BINANCE_TESTNET_API_SECRET
    allow_live: false
```

- 优点：endpoint 与 environment 强绑定、可测试、可审计、profile 是数据。
- 缺点：需要把 profile 引入 factory/CLI/mode_runtime；迁移面中等。

### Option C — CredentialProvider（secret provider 抽象）

```python
provider = CredentialProvider()
creds = provider.get("binance", environment="demo")
# provider 内部决定来源：env var / .env / 未来 vault
```

- 优点：最安全、最可扩展（OKX/Bybit 同构）、可测试性强。
- 缺点：架构侵入最大；需要引入 provider 接口并改造所有调用点。

## 9. Recommended Design (B + C 组合)

推荐 **Environment Profile（B）作为配置 schema + CredentialProvider（C）作为
解析实现**，并叠加启动强校验。理由：

- Profile 让 “environment” 成为一等数据（满足核心原则 1/2/6）；
- Provider 把“从哪取 key”集中化，消除对 `load_dotenv override=False`
  偶然行为的依赖（原则 12）；
- 不删除 Windows 全局 Mainnet env，通过分环境变量名 + 显式来源声明实现
  “Demo 不读 Mainnet env”（原则 10）；
- 可测试性：profile 纯数据 + provider 纯函数，测试矩阵易实现。

### 9.1 Target Architecture

```text
CLI: serve-trading --env demo|mainnet|testnet  (+ BINANCE_ENV env fallback)
        │
        ▼
BinanceEnvironmentProfile(env)      ← yaml profile + CLI/env 选择
        │
        ▼
CredentialProvider.resolve(profile) ← 只读该环境的 key source（env var / .env）
        │
        ▼
EndpointResolver(profile)           ← profile.endpoint（demo-fapi / fapi / classic testnet）
        │
        ▼
EnvironmentValidation:
  - profile 明确指定（缺失 → FAIL CLOSED）
  - credential 非空（缺失 → FAIL CLOSED）
  - credential fingerprint 与 profile 记录一致（可选强校验）
  - endpoint 必须等于 profile.endpoint
  - demo/testnet profile 检测到 mainnet key → FAIL CLOSED
  - mainnet profile 需要额外 LIVE Safety Gate（确认 token / 明确 flag）
        │
        ▼
CCXT client(profile) → OMS → RiskGuard → SafetyGate → Ledger → execution
```

### 9.2 Configuration Schema（目标）

新增 `config/binance_env.yaml`（或并入 `integrations.yaml`）：

```yaml
version: 1
default_environment: demo          # 或强制显式，不设默认
environments:
  mainnet:
    label: LIVE
    endpoint: https://fapi.binance.com
    allow_live: true
    live_safety_gate: true         # 启动需显式确认
    api_key_source: BINANCE_MAINNET_API_KEY
    secret_source: BINANCE_MAINNET_API_SECRET
    legacy_api_key_source: BINANCE_API_KEY     # 兼容旧名（仅 mainnet）
    legacy_secret_source: BINANCE_API_SECRET
  demo:
    label: DEMO
    endpoint: https://demo-fapi.binance.com
    allow_live: false
    api_key_source: BINANCE_DEMO_API_KEY
    secret_source: BINANCE_DEMO_API_SECRET
  testnet:
    label: CLASSIC_TESTNET
    endpoint: https://testnet.binancefuture.com
    allow_live: false
    api_key_source: BINANCE_TESTNET_API_KEY
    secret_source: BINANCE_TESTNET_API_SECRET
    deprecated: true               # 保留兼容，标注弃用
```

### 9.3 Credential Resolution Priority（显式，非偶然）

1. CLI 显式 `--env`（最高）
2. `BINANCE_ENV` env var
3. profile 默认值
4. 选定 profile 后，key 只从该 profile 声明的 source 读取：
   `BINANCE_<ENV>_API_KEY` → 显式声明的 legacy source（仅 mainnet）→ FAIL
5. 任何跨环境 fallback 都禁止；`load_dotenv(override=False)` 不再作为
   优先级机制依赖（bootstrap 保留但仅用于非 Binance 键）

### 9.4 Environment Validation Rules

| 场景 | 结果 |
| --- | --- |
| `--env demo` + demo key + demo endpoint | PASS |
| `--env mainnet` + mainnet key + mainnet endpoint + live gate | PASS |
| `--env demo` + mainnet key | FAIL CLOSED |
| `--env mainnet` + demo key | FAIL CLOSED |
| 未指定 env（无默认） | FAIL CLOSED（若安全要求严格） |
| 指定 env 但 key 缺失 | FAIL CLOSED |
| 指定 env 但 endpoint 与 profile 不一致 | FAIL CLOSED |

## 10. Windows User-level Environment Variable Strategy

- **不删除** Windows 用户级 `BINANCE_API_KEY` / `BINANCE_API_SECRET`。
- Mainnet profile 显式声明 legacy source `BINANCE_API_KEY` 为兼容来源，因此
  Mainnet 仍可读取现有 Windows env（向后兼容）。
- Demo/Testnet profile 只读 `BINANCE_DEMO_*` / `BINANCE_TESTNET_*`，**完全不
  读** `BINANCE_API_KEY`，因此 Windows Mainnet env 无法遮蔽 demo。
- 迁移完成后评估：是否把 Mainnet 的 legacy source 改为
  `BINANCE_MAINNET_API_KEY`（需要用户把现有 Windows env 重命名或双写），
  该步骤需单独批准，不在首轮实施内。

## 11. Migration Strategy

1. 新增 profile schema + CredentialProvider + validation（纯新增模块，不改
   现有语义）。
2. ccxt_factory 增加显式 endpoint 参数：`create_execution_exchange(..., env=...)`
   或 `binance_endpoint=...`；保留旧签名兼容（旧调用默认 classic testnet，
   行为不变）。
3. factory 三个 build_*_app 改为通过 provider 解析，先并行保留旧 env 读取
   作为 fallback（仅 mainnet legacy），逐步收敛。
4. CLI `serve-trading` 增加 `--env`；`--mode` 与 `--env` 映射校验（testnet→demo
   或 testnet、live→mainnet）。
5. p0 脚本/connectivity 探测改为 profile 驱动。
6. 全量测试矩阵 + 回归。

## 12. Backward Compatibility Strategy

- `BINANCE_API_KEY` / `BINANCE_API_SECRET` 继续有效（mainnet legacy source），
  且 `.env` 中的值若与 Windows env 冲突，**显式警告**（fingerprint 不一致）
  而不是静默选择。
- `create_execution_exchange` 旧调用保持默认行为（classic testnet），仅新增
  endpoint 参数。
- `build_*_app` 默认 env 解析路径不变，直到新 provider 验证完成。
- `p0_validate_testnet.py` 保持可用，但新增 `--env` 参数支持 demo。

## 13. Test Matrix（目标）

| # | 场景 | 预期 |
| --- | --- | --- |
| T1 | demo creds + demo endpoint | PASS |
| T2 | mainnet creds + mainnet endpoint | PASS（需 live gate） |
| T3 | demo creds + mainnet endpoint | FAIL |
| T4 | mainnet creds + demo endpoint | FAIL |
| T5 | demo environment + mainnet creds | FAIL |
| T6 | mainnet environment + demo creds | FAIL |
| T7 | environment 未指定 | FAIL（安全设计） |
| T8 | credentials 缺失 | FAIL |
| T9 | Windows Mainnet env + .env Demo env 同时存在 → demo 明确用 demo | PASS（不被遮蔽） |
| T10 | Mainnet creds 不被 demo test 意外加载 | PASS（provider 隔离） |
| T11 | 错误信息/日志不泄露 secret | PASS |
| T12 | legacy `BINANCE_API_KEY` 仍可用于 mainnet | PASS |
| T13 | ccxt_factory 旧签名默认行为不变 | PASS |

## 14. Impact on WP-08F

- **解除 Credential Gate 阻塞**：demo profile 正确解析 `.env` demo key +
  `demo-fapi.binance.com` endpoint，`-2015` 消除。
- WP-08F F-1~F-5 前置条件增加：`BINANCE_DEMO_API_KEY` /
  `BINANCE_DEMO_API_SECRET`（或显式 profile 指定 source）。
- WP-08F 的 E2E Soak 使用 demo 环境；Mainnet 凭据完全不参与。
- 若本轮不实施本设计，WP-08F 保持 `BLOCKED BY ENVIRONMENT`。

## 15. Impact on WP-09 / WP-10

- **WP-09（3Commas capability）**：受益于 CredentialProvider 抽象——新增
  交易所凭据统一走 provider，避免重蹈 Binance 遮蔽问题。
- **WP-10 / Strategy Port**：若后续接入策略循环，环境 profile 是唯一
  environment 来源，策略产生的 TradeIntent 必须声明 profile，防止跨环境执行。
- ModeRuntime promote：需要把环境校验接入 `check_readiness`（现仅检查
  is_configured），promote 到 live 前必须验证 mainnet 凭据 + live gate。

## 16. Recommended Implementation Scope

### Phase 1（最小、安全、不破坏兼容）

- 新增 `src/sigforge/core/config/binance_env.py`：
  - `BinanceEnvironment` enum（mainnet / demo / testnet）
  - `BinanceEnvironmentProfile`（endpoint、allow_live、live_safety_gate、sources）
  - `load_binance_environment(env_name=None, cli_env=None)`（显式解析，无隐式 fallback）
- 新增 `src/sigforge/core/secrets/provider.py`：
  - `CredentialProvider.get(exchange="binance", environment=...)`
  - 支持 env var / .env 读取，返回 `Credential`（key+secret+fingerprint）
- 新增 validation：
  - `validate_binance_environment(profile, creds)`（fail-closed 规则）
- 修改 `src/sigforge/core/exchange/ccxt_factory.py`：
  - `create_execution_exchange(..., binance_endpoint=None)` 新增参数
  - demo endpoint 常量 `_BINANCE_DEMO_FAPI`
- 修改 `src/sigforge/application/factory.py`：
  - `build_testnet_app` / `build_dry_run_app` / `build_live_app` 增加
    `environment=` 参数（默认 None → 旧行为）
- 修改 CLI `serve-trading`：增加 `--env`，与 `--mode` 交叉校验
- 更新 `.env.example`：新增 `BINANCE_ENV` + 分环境变量名示例

### Phase 2（收敛与审计）

- p0 脚本 / connectivity 探测改为 profile 驱动
- `mode_runtime.check_readiness` 接入环境校验
- heartbeat / doctor 输出 environment + credential source + fingerprint
  （不含 secret）
- 文档更新（README / integrations.yaml / runbook）

### Phase 3（可选，需单独批准）

- Mainnet legacy source 迁移到 `BINANCE_MAINNET_*`（需要用户重命名 Windows env）
- Classic Testnet 弃用标注 / 移除

### 不实施项（Non-Goals）

- 不删除 Windows 用户级 Mainnet env
- 不修改真实 Mainnet key
- 不实现 Feishu AES
- 不实现 `_fill_seq`
- 不进入 WP-07/WP-09/WP-10

## 17. Test Plan

### Unit

- provider 解析：env var / .env / legacy mainnet
- profile 校验矩阵（§13）
- ccxt_factory endpoint 参数

### Integration

- `build_testnet_app(environment="demo")` 使用 demo endpoint 构造
- `serve-trading --env demo` 启动校验

### Real（需用户提供/确认）

- demo key + demo-fapi 只读 credential gate（已完成 ✅，见 §1）
- mainnet 只读 gate（不执行交易）

### 禁止

- 不执行真实下单
- 不修改 Windows env

## 18. Acceptance Criteria

1. `serve-trading --env demo` 只用 demo key + `demo-fapi.binance.com`，
   不受 Windows Mainnet env 影响
2. `serve-trading --env mainnet` 显式 mainnet key + live safety gate
3. demo env + mainnet key → FAIL CLOSED，错误信息不含 secret
4. mainnet env + demo key → FAIL CLOSED
5. 未指定 env → FAIL CLOSED（可配置默认）
6. 全量测试矩阵 T1~T13 PASS
7. full regression 无 WP-08 回归（除已知 2 个 baseline）
8. Windows 用户级 env 与 `.env` 均未被修改
9. phase13 / incident log 原样

## 19. Open Questions（待用户确认）

1. Classic Testnet 是否仍需保留？还是仅保留 demo + mainnet？
2. `serve-trading` 是否保留 `--mode testnet/live` 还是完全切换 `--env`？
3. Mainnet live safety gate 形式：CLI 二次确认 token / 交互确认 / 配置 flag？
4. `BINANCE_ENV` 是否允许默认值（如 demo）？还是必须显式指定？

---

Status: **AUDIT + DESIGN COMPLETE — implementation NOT started**
