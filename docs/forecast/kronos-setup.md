# Kronos 可选预测模型

SigForge 通过 `[forecast]` optional extra 支持 NeoQuasar/Kronos-small。

## 安装

```bash
pip install sigforge[forecast]
```

克隆 Kronos 仓库并设置路径：

```bash
git clone https://github.com/NeoQuasar/Kronos.git
export KRONOS_REPO_PATH=/path/to/Kronos
```

或在 `.env` 中：

```env
KRONOS_REPO_PATH=D:/Kronos
```

## 配置

`config/sigforge.yaml`:

```yaml
forecast:
  models:
    - heuristic
    - structural
    - macro-timesfm
    - kronos-small
  kronos:
    enabled: true
    device: cpu   # 或 cuda
```

## 行为

- Kronos 加载失败时标记 `model_health: fallback`，且 **不参与 ensemble**（避免与 heuristic 重复加权）
- 默认可用模型：`heuristic` + `structural`（无需 GPU）
