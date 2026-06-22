# SigForge L2 预测层加厚设计

**日期**: 2026-06-22  
**状态**: 已实现  
**路径**: 混合 A（结构预测 + 配置 + 评估）+ B（Kronos 健康检查与可选依赖）

## 目标

弥补「预测层偏薄」：从仅 OHLCV heuristic + 虚假 Kronos ensemble，升级为可配置、多特征、可评估的 L2。

## 架构

- `FeatureBuilder`：从 `MarketSnapshot` 提取 OHLCV + 衍生品 + 资金流特征
- `StructuralForecastModel`：多信号加权 → `direction_prob` / quantiles / path
- `ForecastEngine`：fallback 去重、扩展 schema 集成、metrics
- `ForecastStore` + `forecast-eval` CLI：预测命中率闭环
- `ForecastSettings` 接入 `config/sigforge.yaml`

## 非目标

- Chronos/TimesFM 真实实现（仍占位）
- GPU 推理服务外置
- 多标的批量训练
