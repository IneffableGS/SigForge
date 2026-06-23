# Plan A — 预测层渐进增强 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan step-by-step.

**Goal:** 在保留 L1–L7 骨架前提下，强化 L2 预测：新闻进特征、宏观时序腿、Kronos 输出补全、基于历史表现的动态 ensemble 加权。

**Architecture:** 新增 `news_features` 与 `macro` 模型模块；扩展 `ForecastStore` 追踪 per-model 命中率；`ForecastEngine` 接受可选 `model_weights`；registry 注册 `macro-timesfm`。

**Tech Stack:** Python, pytest, SQLite, 可选 Kronos/TimesFM（graceful fallback）

---

### Task 1: 新闻事件特征 → L2

**Files:**
- Create: `src/sigforge/layer2_forecast/news_features.py`
- Modify: `src/sigforge/layer2_forecast/features.py`, `structural.py`
- Test: `tests/test_plan_a_progressive.py`

### Task 2: 宏观预测模型 macro-timesfm

**Files:**
- Create: `src/sigforge/layer2_forecast/models/macro.py`
- Modify: `registry.py`, `config/sigforge.yaml`, `settings.py`

### Task 3: 动态 ensemble 权重

**Files:**
- Modify: `evaluation.py`, `engine.py`, `factory.py`

### Task 4: Kronos 输出补全 + 全量测试

**Files:**
- Modify: `models/kronos.py`
- Test: extend `tests/test_plan_a_progressive.py`
