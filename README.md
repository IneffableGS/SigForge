# SigForge

**Crypto Alpha OS** — 面向加密永续合约市场的单用户定量研究、统计验证与受控执行系统（Python `sigforge` + React 19 前端）。

> **Risk notice:** For research and education only. Live trading carries risk of loss.

---

## 1. 核心定位与两条隔离主线

SigForge 严格分离 **研究（Research）** 与 **生产执行（Production）** 两条主线：

- **Research 主线**：`data → replay → run → measurement → evidence → claim → qualification → certification`
  - 当前主线聚焦方向 A“组合孵化”与日内中低频（分钟至小时）/日周频定量研究（Trend/Momentum、StatArb 多配对组合、非冻结 Financial AI / HAR-RV 波动率风险建模），强制执行探索记账（`exploration_ledger.jsonl`）、样本外统计诊断（CPCV / DSR / PBO）与防未来函数因果校验。
- **Production 主线**：`authority → decision → intent → C06/C07/C08 → OMS → venue → truth`
  - **研究结论永远不直接授权下单**。真实下单必须满足持久化 canonical `Decision` + 有效授权（D7）+ C06/C07/C08 + attempt + venue readiness + 人工批准（或处于有效期至 `2027-01-31` 的所有者签字限时实验交易器范围例外 `docs/governance/2026-11-05-experimental-live-unattended-scope.json`）。
  - 浏览器端永远不能发起主网开仓或加仓（`POST /api/binance/order` 恒 `403`）；Classic Testnet 已退役（fail-closed, `rc=3`），模拟盘统一使用 **Binance Demo Trading**（`--env demo`）。

> **Evidence Freeze（`FREEZE-2026-11-05`，有效期至 `2027-01-31`）**：早期单币多 Agent 辩论管线、无资格外部方向预测模型（`kronos`/`chronos2`/`timesfm`/`timegpt`/`ml_direction`）、`bandit` 与 `freqtrade/` 已停止开发、不接入主线，待到期后按所有者决定统一移出。详见 [docs/history/frozen-and-retired-summary.md](docs/history/frozen-and-retired-summary.md)。

---

## 2. 系统架构速览

```text
接口层   cli/ (sf) · api/ (FastAPI + /api bridge) · frontend/ (React 19 + Vite 6 + Tailwind 4) · deploy/rc/
             │
             ▼
组合根   application/  ── factory.py（build_app / build_observer_app）、受控研究运行、预授权与生产门禁
             ▼
领域层   layer0_universe → layer1_data → layer2_{factor,forecast(HAR-RV)} → layer5_execution 🔒 → layer7_evolution
         另：research_data/ · promotion/ · experiments/ · notifications/
             ▼
基础层   contracts/（Pydantic 领域合同） · core/（配置、EventBus、CCXT、Secrets 🔒） · persistence/（SQLite）
治理     governance/（python -m sigforge.governance check，CI 强制门控）
```

详细模块职责、调用链、数据合同与前端设计系统见 [DESIGN.md](DESIGN.md)。

---

## 3. 快速开始

### 3.1 环境安装

需要 Python `>= 3.11`（Windows ARM64 完整测试与服务使用 x64 `.venv`，见 [CLAUDE.md](CLAUDE.md)）和 Node.js `>= 20`。

```powershell
# 后端依赖（与 CI 一致）
pip install -e ".[dev,api,news,prediction]"

# 前端依赖
cd frontend; npm install
```

复制 `.env.example` 为 `.env` 并按需配置环境变量；若后端启用了 `SIGFORGE_API_KEY`，请在 `frontend/.env.local` 中写入相同的 `VITE_SIGFORGE_API_KEY`（`/api/*` 写操作与敏感只读端点均要求鉴权）。

### 3.2 启动服务

```powershell
# 1. API / 观察运行时（:8000；不启动自动交易循环，不自动下单）
sf serve --no-watch

# 2. React 主工作台前端（:3000，/api 代理到 :8000）
cd frontend; npm run dev

# 3. 独立研究分析实例（可选，:8001 + :3001）
python -m sigforge.cli.main serve --port 8001 --no-watch
cd frontend; npm run dev:research

# 4. 受控交易运行时（显式指定环境，无默认环境）
sf serve-trading --env demo
sf serve-trading --env mainnet --confirm-live
```

私有只读观察节点（零模型训练、零冻结认知链、零 DB 写入）部署与离线冷安装/回滚见 [deploy/rc/README.md](deploy/rc/README.md) 与 [docs/ops/offline-recovery.md](docs/ops/offline-recovery.md)。

---

## 4. 验证与质量门禁

```powershell
# 治理检查（Frozen Zone 零 diff、架构边界 SCC <= 3、阈值不变式、死代码报告）
python -m sigforge.governance check --format json

# 特征测试与治理测试（锁定 CLI 命令集、OpenAPI 路由、离线 GET 快照与 docs 引用）
pytest -q tests/characterization tests/governance

# 代码静态检查
ruff check src tests scripts

# 前端类型检查、构建与单测
cd frontend; npm run build; npm test
```

完整 CLI 手册见 [docs/cli-command-manual.md](docs/cli-command-manual.md)，全量并行测试与隔离基线参数见 [CLAUDE.md](CLAUDE.md)。

---

## 5. 权威文档导航（SSOT）

| 文档 | 职责 |
|---|---|
| **[docs/README.md](docs/README.md)** | 全项目文档总索引、目录分级与文档长效治理规范 |
| **[AGENTS.md](AGENTS.md)** | 工程协作规范、Frozen Zone / Evidence Freeze 边界、Human Gate 与 STOP 条件 |
| **[CLAUDE.md](CLAUDE.md)** | CLI 命令、运行环境（`.venv`/ARM64）、API/前端鉴权契约与 V1 RC 运行入口 |
| **[DESIGN.md](DESIGN.md)** | 系统架构、源码路径、调用链、数据/验证合同与前端视觉设计系统 |
| **[PRODUCT.md](PRODUCT.md)** | 产品定位、核心用户工作流与按状态分级的能力清单 |
| **[docs/ROADMAP.md](docs/ROADMAP.md)** | 统一项目演进路线图、里程碑与遗留未决事项 |
| **[docs/governance/CHANGE-LEDGER.md](docs/governance/CHANGE-LEDGER.md)** | 重要变更与 Human Gate 审计台账（只追加） |
| **[CHANGELOG.md](CHANGELOG.md)** | 项目里程碑演进记录 |
