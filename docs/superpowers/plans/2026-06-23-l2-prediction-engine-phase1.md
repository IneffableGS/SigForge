# L2 Prediction Engine Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan step-by-step. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落地 Phase 1 最小可行训练管线：OHLCV 特征 → walk-forward 训练 → calibration → artifact → `ml-direction` 推理模型 + CLI。

**Architecture:** 新增 `layer2_forecast/training/` 离线训练模块与 `models/ml_direction.py` 在线推理；通过 `ForecastModel` 协议接入现有 `ForecastEngine`；sklearn 为默认后端，lightgbm 可选。

**Tech Stack:** Python 3.11+, pandas (已有), scikit-learn, joblib, 可选 lightgbm

---

### Task 1: OHLCV 特征提取

**Files:**
- Create: `src/sigforge/layer2_forecast/training/ohlcv_features.py`
- Create: `src/sigforge/layer2_forecast/training/__init__.py`
- Test: `tests/test_prediction_training.py`

- [ ] **Step 1: Write failing test** — `test_extract_ohlcv_features_uptrend_has_positive_momentum`
- [ ] **Step 2: Run test — expect FAIL**
- [ ] **Step 3: Implement `extract_ohlcv_features` + `OHLCV_FEATURE_NAMES`**
- [ ] **Step 4: Run test — expect PASS**

### Task 2: 数据集与标签

**Files:**
- Create: `src/sigforge/layer2_forecast/training/labels.py`
- Create: `src/sigforge/layer2_forecast/training/dataset.py`
- Test: `tests/test_prediction_training.py`

- [ ] **Step 1: Write failing tests** — `test_build_training_rows_count`, `test_direction_label_threshold`
- [ ] **Step 2: Run — FAIL**
- [ ] **Step 3: Implement `forward_return`, `direction_label`, `build_training_rows`**
- [ ] **Step 4: Run — PASS**

### Task 3: 校准指标

**Files:**
- Create: `src/sigforge/layer2_forecast/training/calibration.py`
- Test: `tests/test_prediction_training.py`

- [ ] **Step 1: Write failing tests** — `test_brier_score_perfect`, `test_reliability_bins`
- [ ] **Step 2: Run — FAIL**
- [ ] **Step 3: Implement `brier_score`, `reliability_bins`, `CalibrationReport`**
- [ ] **Step 4: Run — PASS**

### Task 4: Artifact 持久化

**Files:**
- Create: `src/sigforge/layer2_forecast/training/artifact.py`
- Test: `tests/test_prediction_training.py`

- [ ] **Step 1: Write failing test** — `test_artifact_roundtrip`
- [ ] **Step 2: Run — FAIL**
- [ ] **Step 3: Implement `save_artifact`, `load_artifact`, `artifact_path_for`**
- [ ] **Step 4: Run — PASS**

### Task 5: Walk-forward 训练器

**Files:**
- Create: `src/sigforge/layer2_forecast/training/trainer.py`
- Modify: `pyproject.toml` — add `prediction` optional deps
- Test: `tests/test_prediction_training.py`

- [ ] **Step 1: Write failing test** — `test_direction_trainer_walkforward` (importorskip sklearn)
- [ ] **Step 2: Run — FAIL**
- [ ] **Step 3: Implement `DirectionTrainer`, `TrainConfig`, `TrainResult`**
- [ ] **Step 4: Run — PASS**

### Task 6: ML 推理模型

**Files:**
- Create: `src/sigforge/layer2_forecast/models/ml_direction.py`
- Test: `tests/test_prediction_training.py`

- [ ] **Step 1: Write failing test** — `test_ml_direction_predict_after_train`
- [ ] **Step 2: Run — FAIL**
- [ ] **Step 3: Implement `MLDirectionForecastModel`**
- [ ] **Step 4: Run — PASS**

### Task 7: 配置 + Registry + CLI

**Files:**
- Modify: `src/sigforge/core/config/settings.py`
- Modify: `src/sigforge/layer2_forecast/registry.py`
- Modify: `src/sigforge/cli.py`
- Modify: `config/sigforge.yaml`

- [ ] **Step 1: Add `PredictionSettings` to ForecastSettings**
- [ ] **Step 2: Register `ml-direction` when artifact exists**
- [ ] **Step 3: Add `forecast-train` CLI command**
- [ ] **Step 4: Run full test suite**
