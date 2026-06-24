# L2 Prediction Engine 详细设计

**日期**: 2026-06-23  
**状态**: Phase 1 实现中  
**前置**: `2026-06-22-forecast-layer-design.md`（L2 加厚，规则模型 + 评估闭环）

## 1. 问题陈述

当前 L2 具备 `ForecastEngine` 外壳（ensemble、regime router、metrics、ForecastStore），但**预测内核**仍以规则/heuristic 为主：

- `structural` 使用固定权重线性组合，非数据驱动
- Chronos/TimesFM/TimeGPT 为 placeholder
- `direction_prob` 未经概率校准
- walk-forward 仅评估、无训练管线
- 历史回测缺少 funding/衍生品特征（Phase 1 先 OHLCV，Phase 2 扩展）

**目标**：将 L2 从「Forecast Layer（预测层）」升级为 **Prediction Engine（预测引擎）**——具备可训练、可校准、可版本化、可统计验证的方向预测能力。

## 2. 设计原则

| 原则 | 说明 |
|------|------|
| **渐进增强** | 不推倒 `ForecastEngine`；新模型实现 `ForecastModel` 协议，注册即用 |
| **训练/推理分离** | 离线 `forecast-train` 产出 artifact；在线 `predict()` 只读 artifact |
| **与现有特征对齐** | 训练特征与 `build_forecast_features` 语义一致，逐步扩展 |
| **可验证优先** | 每个阶段必须有 walk-forward 指标 + calibration report |
| **可选依赖** | ML 后端（sklearn/lightgbm）放 `prediction` extra，核心逻辑纯 Python |

## 3. 目标架构

```
┌─────────────────────────────────────────────────────────────────┐
│                     L2 Prediction Engine                         │
├─────────────────────────────────────────────────────────────────┤
│  Feature Layer                                                   │
│    ohlcv_features.py   ← Phase 1: OHLCV 滚动特征                   │
│    features.py         ← 在线: MarketSnapshot 多源特征 (已有)    │
├─────────────────────────────────────────────────────────────────┤
│  Training Pipeline (offline)                                     │
│    dataset.py    → 历史 bar 窗口 → (X, y)                        │
│    labels.py     → forward return / direction label              │
│    trainer.py    → expanding walk-forward fit + OOS predict      │
│    calibration.py→ Brier score + reliability bins              │
│    artifact.py   → 模型序列化 + metadata                         │
├─────────────────────────────────────────────────────────────────┤
│  Inference (online)                                              │
│    models/ml_direction.py → MLDirectionForecastModel           │
│    registry.py            → 按配置注册 ml-direction              │
├─────────────────────────────────────────────────────────────────┤
│  Evaluation (已有 + 扩展)                                        │
│    walkforward.py        → 模型方向准确率                        │
│    evaluation.py         → ForecastStore 线上评估                │
│    forecast-train CLI    → 训练 + 输出 calibration report        │
└─────────────────────────────────────────────────────────────────┘
```

### 数据流

**离线训练** (`sig-forge forecast-train BTC/USDT`):

```
OHLCV bars (L1)
  → build_training_matrix()
  → walk-forward: train[t0..ti] → predict ti+1..ti+k
  → aggregate OOS predictions
  → calibration report (Brier, reliability)
  → save artifact → data/models/{symbol}_{horizon}.joblib
```

**在线推理** (`analyze` / `forecast`):

```
MarketSnapshot.ohlcv
  → extract_ohlcv_features()
  → classifier.predict_proba()
  → RawForecast(direction_prob, trend, forecast_return, quantiles)
  → ForecastEngine ensemble
```

## 4. Phase 划分

### Phase 1 — 最小可行训练管线（本次实现）

| 组件 | 范围 |
|------|------|
| 特征 | 6 维 OHLCV：momentum_5/20, volatility, rsi_14, volume_change, hl_range |
| 标签 | 二分类：horizon 期 forward return > threshold → 1 (up)，否则 0 |
| 模型 | sklearn `HistGradientBoostingClassifier`（默认）；可选 lightgbm |
| 验证 | expanding walk-forward OOS + Brier score + 10-bin reliability |
| 产物 | joblib artifact + JSON metadata |
| 集成 | `ml-direction` 模型 + `forecast-train` CLI |
| 配置 | `forecast.prediction` 块 |

**非目标（Phase 1）**：
- Feature Store / 多源历史特征
- GPU 推理服务
- 自动重训 / drift 检测
- TimesFM/Chronos 真实推理

### Phase 2 — 特征加厚 + 真时序模型（已实现）

| 组件 | 状态 |
|------|------|
| 历史 funding/OI 对齐 | `funding_history.py` + `history_data.align_series_to_bars` |
| 扩展特征 (11维) | `extended_features.py` — OHLCV + funding + OI |
| Isotonic 校准 | `calibrator.py` — OOS 拟合 + artifact 持久化 |
| LightGBM 调参 | `tuning.py` — 3 组网格 + `--tune` CLI |
| TimesFM 推理 | `timesfm_inference.py` + `timesfm_runtime.py` |
| Chronos/TimesFM placeholder 替换 | `placeholders.py` — timesfm 或 heuristic_fallback |
| Regime 分层评估 | `training/regime.py` + `TrainResult.regime_metrics` |
| Regime router | `ml-direction` 加入 `sigforge_regime_models.yaml` |

### Phase 3 — 预测驱动决策（部分已实现）

| 组件 | 状态 |
|------|------|
| event-market 接线 | `prediction_markets.py` — Polymarket Gamma → `metadata.prediction_markets` |
| Analyze  enrich | `event_market_enabled` 时自动拉取预测市场概率 |
| PnL 级回测 | `pnl_backtest.py` — 手续费/滑点/权益曲线/Sharpe/最大回撤 |
| 重训检查 | `prediction_retrain.py` + `admin forecast-retrain-check` |
| Regime router | `event_risk` 加入 `event-market` |

**待完成（Phase 3 余量）**：
- ~~多 horizon term structure~~ ✅
- ~~自动重训触发~~ ✅
- ~~全链路 L3 历史回放~~ ✅

### Phase 3 完整实现清单

| 组件 | 说明 |
|------|------|
| `term_structure.py` | 多 horizon 联合预测 + `term_consistency` 一致性评分 |
| `multi_horizon` 配置 | 默认 horizons `[6, 12, 24]`，`analyze` 自动启用 |
| `run_auto_retrain` | 质量低于阈值时自动训练 ml-direction |
| `forecast-retrain` CLI | 检查 + 自动重训 |
| `forecast-eval --auto-retrain` | 评估后可选触发重训 |
| `full_replay_backtest.py` | L2→L3→L3.5→L4 历史回放 |
| `replay-backtest --full` / `pnl-backtest --full` | 全链路回测开关 |

## 5. 核心接口

### 5.1 训练行

```python
@dataclass
class TrainingRow:
    bar_index: int
    features: dict[str, float]
    label: int          # 1=up, 0=not-up
    forward_return: float
```

### 5.2 训练配置

```python
@dataclass
class TrainConfig:
    horizon: int = 12
    min_bars: int = 40
    min_train_samples: int = 60
    step: int = 6
    direction_threshold: float = 0.001
    backend: Literal["sklearn", "lightgbm"] = "sklearn"
```

### 5.3 训练结果

```python
@dataclass
class TrainResult:
    symbol: str
    horizon: int
    train_samples: int
    oos_samples: int
    direction_accuracy: float | None
    brier_score: float | None
    calibration_bins: list[dict]
    artifact_path: str
    feature_names: list[str]
```

### 5.4 推理模型

```python
class MLDirectionForecastModel:
    model_id = "ml-direction"

    async def predict(snapshot: MarketSnapshot, horizon: int) -> RawForecast
```

`RawForecast` 字段映射：
- `direction_prob` ← `predict_proba[:, 1]`
- `trend` ← prob > 0.55 up, < 0.45 down, else flat
- `forecast_return` ← (prob - 0.5) * 2 * vol_scale
- `confidence` ← `abs(prob - 0.5) * 2`
- `details["engine"]` = `"ml-direction"`, `details["backend"]` = sklearn|lightgbm

## 6. Artifact 格式

路径：`{artifact_dir}/{symbol_slug}_h{horizon}.joblib`

```python
{
    "model": <sklearn/lightgbm classifier>,
    "feature_names": ["momentum_5", ...],
    "metadata": {
        "symbol": "BTC/USDT",
        "horizon": 12,
        "trained_at": "ISO8601",
        "backend": "sklearn",
        "direction_accuracy_oos": 0.54,
        "brier_score": 0.24,
    },
}
```

## 7. 配置扩展

`config/sigforge.yaml`:

```yaml
forecast:
  models:
    - heuristic
    - structural
    - ml-direction    # 需 artifact 存在
  prediction:
    enabled: true
    artifact_dir: data/models
    backend: sklearn
    min_train_samples: 60
    auto_train_on_missing: false   # Phase 2
```

## 8. CLI

```bash
# 训练并保存 artifact
sig-forge forecast-train BTC/USDT --horizon 12 --bars 500

# 输出 JSON calibration report
sig-forge forecast-train BTC/USDT --json

# walk-forward 评估（已有，可含 ml-direction）
sig-forge forecast-walkforward BTC/USDT --models ml-direction
```

## 9. 校准指标

| 指标 | 公式/说明 | 目标 |
|------|-----------|------|
| **Brier score** | mean((p - y)²) | 越低越好；< 0.25 优于随机 |
| **Reliability bins** | 按预测概率分 10 桶，每桶实际上涨率 | 对角线越接近越好 |
| **Direction accuracy** | OOS 方向命中率 | > 基线 momentum |

## 10. 测试策略

| 模块 | 测试 | 依赖 |
|------|------|------|
| `ohlcv_features.py` | 特征值范围、空 bar 处理 | 无 |
| `dataset.py` | 行数、标签与 forward return 一致 | 无 |
| `calibration.py` | Brier、分桶 | 无 |
| `trainer.py` | walk-forward 产出 artifact | sklearn (importorskip) |
| `ml_direction.py` | predict 输出 schema | sklearn |
| `artifact.py` | round-trip save/load | 无 |

## 11. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 过拟合 | walk-forward OOS，不用 in-sample accuracy 报告 |
| 冷启动无 artifact | registry 跳过 ml-direction；CLI 提示先 train |
| sklearn 未安装 | 清晰错误 + `pip install sigforge[prediction]` |
| 特征漂移 | Phase 2: metadata 记录 feature schema version |

## 12. 成功标准（Phase 1）

- [ ] `forecast-train` 在 BTC/USDT 1h 历史上完成训练并保存 artifact
- [ ] 输出 Brier score + reliability bins + OOS direction accuracy
- [ ] `ml-direction` 注册到 ForecastEngine 并产出合法 `RawForecast`
- [ ] `forecast-walkforward --models ml-direction` 可评估
- [ ] 全部新测试通过，无回归
