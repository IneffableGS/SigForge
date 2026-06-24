# SigForge 配置目录

本目录集中存放**可提交**的配置；密钥只放在项目根目录的 `.env`（不要提交 git）。

## 文件一览

| 文件 | 用途 | 含密钥？ |
|------|------|----------|
| [`sigforge.yaml`](sigforge.yaml) | 主配置：交易所、L2 模型、数据源开关、memory、scenario | 否 |
| [`sigforge_risk.yaml`](sigforge_risk.yaml) | L5 硬风控限额 | 否 |
| [`sigforge_regime_weights.yaml`](sigforge_regime_weights.yaml) | 各 regime 下 Agent 权重 | 否 |
| [`sigforge_regime_models.yaml`](sigforge_regime_models.yaml) | Regime → L2 模型路由 | 否 |
| [`integrations.yaml`](integrations.yaml) | **外服注册表**：API 变量名、官网、付费等级、公开数据源 | 否 |
| [`sigforge.example.yaml`](sigforge.example.yaml) | 配置示例 | 否 |

## 我该改哪个文件？

| 想做什么 | 改哪里 |
|----------|--------|
| 填 Binance / OpenAI / CryptoQuant 等 Key | 根目录 `.env`（从 `.env.example` 复制） |
| 查有哪些 Key、是否付费、官网链接 | [`integrations.yaml`](integrations.yaml) 或 `sig-forge admin doctor --secrets` |
| 链上插件栈（BTC/ETH） | `sigforge.yaml` → `data_providers.onchain.providers` |
| ETH 链上 Key | `.env` → `ETHERSCAN_API_KEY` |
| 飞书应用机器人推送报告 | `.env` → `FEISHU_APP_ID` / `FEISHU_APP_SECRET` / `FEISHU_CHAT_ID` |
| 飞书群自定义机器人 Webhook（备用） | `.env` → `LARK_WEBHOOK_URL` |
| 换本地 embedding 模型 | `sigforge.yaml` → `memory.local_embedding_model` |
| Kronos 仓库路径 | `.env` → `KRONOS_REPO_PATH`，或依赖 `forecast.kronos.auto_clone` |
| Chroma 向量库路径 | `sigforge.yaml` → `memory.chroma_path`（相对 `data/`） |
| ml-direction 模型文件目录 | `sigforge.yaml` → `forecast.prediction.artifact_dir` |

## 密钥 vs 配置 vs 注册表

```
.env                 ← 只放 secret（API Key、Webhook URL）
config/sigforge.yaml ← 行为开关、模型名、路径（非敏感）
config/integrations.yaml ← 文档化外服清单（给人和 doctor 用）
```

## 常用命令

```powershell
copy .env.example .env
sig-forge admin doctor --secrets          # 哪些 Key 已填 / 未填
sig-forge admin doctor --model-health     # 模型与数据源注册状态
```

代码入口：`src/sigforge/core/config/settings.py`（`load_sigforge_settings`、`load_env_settings`）。
