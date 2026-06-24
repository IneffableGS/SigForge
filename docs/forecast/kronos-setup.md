# Kronos 可选预测模型

SigForge 通过 `[forecast]` extra 支持 NeoQuasar/Kronos-small **真推理**（非 heuristic 替身）。

## 安装

```bash
pip install sigforge[forecast]
```

依赖包括：`torch`、`transformers`、`einops` 等。

## Kronos 代码仓库

Kronos **没有** PyPI 包，需要本地 checkout。两种方式任选：

### 方式 A：自动克隆（默认）

```yaml
forecast:
  kronos:
    enabled: true
    auto_clone: true   # 默认：克隆到 data/kronos_repo
```

首次 `analyze` 时会 `git clone https://github.com/shiyu-coder/Kronos.git`。

### 方式 B：手动指定路径

```bash
git clone https://github.com/shiyu-coder/Kronos.git D:/Kronos
```

`.env`:

```env
KRONOS_REPO_PATH=D:/Kronos
```

或 `config/sigforge.yaml`:

```yaml
forecast:
  kronos:
    repo_path: D:/Kronos
    auto_clone: false
```

## 配置

```yaml
forecast:
  models:
    - kronos-small
  kronos:
    enabled: true
    model_name: NeoQuasar/Kronos-small
    tokenizer_name: NeoQuasar/Kronos-Tokenizer-base
    device: cpu
    max_context: 512
```

## 行为

- 成功时 `details.engine=kronos`，`model_health: ok`
- 仓库/依赖缺失时 `fallback: true`，且 **不参与 ensemble**（避免与 heuristic 重复加权）
- 已修复 Kronos `DatetimeIndex` 兼容性（时间戳使用 `pd.Series`）

## 验证

```bash
sig-forge admin doctor --model-health-runtime
sig-forge analyze BTC/USDT
```

`forecast_runtime` 中 `kronos-small: ok engine=kronos` 表示真推理已启用。
